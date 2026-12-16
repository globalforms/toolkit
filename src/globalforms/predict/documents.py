"""One document, one coordinate contract for both prompting and decoding."""
from base64 import b64encode
from dataclasses import dataclass
import json
from typing import get_args

from globalforms import PredictFormSpec, prediction_instructions
from globalforms.rasterize import pdf_page_sizes, render_pdf

(VERSION,) = get_args(PredictFormSpec.model_fields["schemaVersion"].annotation)
UNITS = {
    "normalized": "units normalized independently to 0–1000 along each axis",
    "pixels": "image pixels at the supplied dimensions",
    "points": "PDF points",
}
CORNERS = {"box_2d": "ymin, xmin, ymax, xmax", "bbox_2d": "xmin, ymin, xmax, ymax"}


@dataclass(frozen=True)
class Frame:
    points: tuple[float, float]
    scale: tuple[float, float] | None = None


def model_contract(coordinates):
    """Adapt only the generation schema. The submission contract stays canonical."""
    schema = PredictFormSpec.model_json_schema()
    del schema["properties"]["schemaVersion"]
    schema["required"].remove("schemaVersion")
    anchor = schema["$defs"]["Anchor"]
    original = "Use one-based pages and top-left PDF points [x, y, width, height]."
    version = " and set schemaVersion to the supplied schema's constant"
    prompt = prediction_instructions()
    if original not in prompt or version not in prompt:
        raise ValueError("Review model instructions for the new prediction contract")
    if coordinates in CORNERS:
        description = (f"Use one-based pages and {coordinates} [{CORNERS[coordinates]}] with the "
                       "top-left origin, normalized independently to 0–1000 along each page axis.")
        box = anchor["properties"].pop("bbox")
        box["title"] = coordinates.replace("_", " ").title()
        box["items"].update(minimum=0, maximum=1000)
        anchor["properties"][coordinates] = box
        anchor["required"] = ["page", coordinates]
    else:
        description = original.replace("PDF points", UNITS[coordinates])
    anchor["description"] = description
    return prompt.replace(version, "").replace(original, description), schema


def prepare(pdf, deployment):
    settings = deployment.settings
    prompt, wire_schema = model_contract(settings.coordinates)
    frames = []
    chat = settings.protocol == "chat"
    if settings.input == "pdf":
        if settings.coordinates in CORNERS:
            frames = [Frame(size) for size in pdf_page_sizes(pdf)]
            if not frames:
                raise ValueError("Empty PDF")
        content = [{"type": "input_file", "filename": "form.pdf",
                    "file_data": "data:application/pdf;base64," + b64encode(pdf).decode("ascii")}]
    else:
        pages = render_pdf(pdf)
        if not pages:
            raise ValueError("Empty PDF")
        content = []
        for page in pages:
            frames.append(Frame(page.size_pts, page.scale))
            width, height = page.size_pts if settings.coordinates == "points" else page.image_size
            unit = "points" if settings.coordinates == "points" else "pixels"
            label = f"Page {page.page} ({width} x {height} {unit})"
            content.append({"type": "text" if chat else "input_text", "text": label})
            url = page.data_url()
            content.append({"type": "image_url", "image_url": {"url": url}} if chat else
                           {"type": "input_image", "image_url": url})

    schema = {"name": "form_spec", "schema": wire_schema, "strict": False}
    request = {"model": deployment.model}
    if settings.output == "prompt":
        prompt += "\nReturn only JSON without markdown. Schema:\n" + json.dumps(schema["schema"])
    elif chat:
        request["response_format"] = {"type": "json_schema", "json_schema": schema}
    else:
        request["text"] = {"format": {"type": "json_schema", **schema}}
    message = {"role": "user", "content": content}
    if chat:
        request["messages"] = [{"role": "system", "content": prompt}, message]
    else:
        request.update(instructions=prompt, input=[message], store=False)
    return request, frames


def validate_spec(value):
    return PredictFormSpec.model_validate(value).model_dump(mode="json", exclude_unset=True)


def _decode_corners(anchor, key):
    if not isinstance(anchor, dict) or set(anchor) != {"page", key}:
        raise ValueError(f"Expected page and {key} for each anchor")
    box = anchor[key]
    if (not isinstance(box, list) or len(box) != 4
            or not all(type(v) in (float, int) and 0 <= v <= 1000 for v in box)):
        raise ValueError(f"Expected four {key} coordinates in 0–1000")
    if key == "box_2d":
        y, x, bottom, right = box
    else:
        x, y, right, bottom = box
    return {"page": anchor["page"], "bbox": [x, y, right - x, bottom - y]}


def normalize(raw, frames, coordinates):
    """Decode wire anchors once, validate references and return PDF-point boxes."""
    if not isinstance(raw, dict):
        raise ValueError("Expected a FormSpec object")
    value = dict(raw, schemaVersion=VERSION)
    if coordinates in CORNERS:
        if not frames:
            raise ValueError("Missing page dimensions")
        for group in ("regions", "evidence"):
            if isinstance(raw.get(group), dict):
                value[group] = {k: _decode_corners(v, coordinates) for k, v in raw[group].items()}
    spec = validate_spec(value)
    if not frames:
        return spec
    for group in ("regions", "evidence"):
        for anchor in spec[group].values():
            if anchor["page"] > len(frames):
                raise ValueError("Anchor references an unknown page")
            frame = frames[anchor["page"] - 1]
            width, height = frame.points
            x, y, w, h = anchor["bbox"]
            if coordinates == "pixels":
                if frame.scale is None:
                    raise ValueError("Pixel coordinates require a raster")
                sx, sy = frame.scale
                x, y, w, h = x / sx, y / sy, w / sx, h / sy
            elif coordinates != "points":
                x, y = x / 1000 * width, y / 1000 * height
                w, h = w / 1000 * width, h / 1000 * height
            if x + w > width + 1e-6 or y + h > height + 1e-6:
                raise ValueError(f"Anchor outside page {anchor['page']}, check coordinate settings")
            anchor["bbox"] = [x, y, w, h]
    return spec
