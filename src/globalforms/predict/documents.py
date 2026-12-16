"""One document, one coordinate contract for both prompting and decoding."""
from dataclasses import dataclass
import hashlib
import json
from typing import get_args

from globalforms import PredictFormSpec, prediction_instructions
from globalforms.rasterize import pdf_page_sizes, render_pdf

from .options import Coordinates, InputMode, OutputMode

(VERSION,) = get_args(PredictFormSpec.model_fields["schemaVersion"].annotation)
UNITS = {
    Coordinates.NORMALIZED: "units normalized independently to 0–1000 along each axis",
    Coordinates.PIXELS: "image pixels at the supplied dimensions",
    Coordinates.POINTS: "PDF points",
}
CORNERS = {Coordinates.BOX_2D: "ymin, xmin, ymax, xmax", Coordinates.BBOX_2D: "xmin, ymin, xmax, ymax"}


@dataclass(frozen=True)
class Frame:
    points: tuple[float, float]
    scale: tuple[float, float] | None = None


def model_contract(coordinates: Coordinates):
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


@dataclass(frozen=True)
class Attachment:
    data: bytes
    media_type: str


@dataclass
class Request:
    prompt: str
    content: list[str | Attachment]
    schema: dict | None

    def fingerprint(self):
        parts = [part if isinstance(part, str) else
                 (part.media_type, hashlib.sha256(part.data).hexdigest()) for part in self.content]
        return [self.prompt, parts, self.schema]


def make_request(prompt, content, schema, output: OutputMode):
    if output == OutputMode.PROMPT:
        prompt += "\nReturn only JSON without markdown. Schema:\n" + json.dumps(schema)
        schema = None
    return Request(prompt, content, schema)


def prepare(pdf, deployment):
    settings = deployment.settings
    prompt, wire_schema = model_contract(settings.coordinates)
    frames = []
    if settings.input == InputMode.PDF:
        frames = [Frame(size) for size in pdf_page_sizes(pdf)]
        content = [Attachment(data=pdf, media_type="application/pdf")]
    else:
        pages = render_pdf(pdf)
        content = []
        for page in pages:
            frames.append(Frame(page.size_pts, page.scale))
            width, height = page.size_pts if settings.coordinates == Coordinates.POINTS else page.image_size
            unit = Coordinates.POINTS if settings.coordinates == Coordinates.POINTS else Coordinates.PIXELS
            label = f"Page {page.page} ({width} x {height} {unit})"
            content.extend([label, Attachment(data=page.png, media_type="image/png")])

    if not frames:
        raise ValueError("Empty PDF")
    return make_request(prompt, content, wire_schema, settings.output), frames


def _decode_corners(anchor, key):
    if not isinstance(anchor, dict) or set(anchor) != {"page", key}:
        raise ValueError(f"Expected page and {key} for each anchor")
    box = anchor[key]
    if (not isinstance(box, list) or len(box) != 4
            or not all(type(v) in (float, int) and 0 <= v <= 1000 for v in box)):
        raise ValueError(f"Expected four {key} coordinates in 0–1000")
    if key == Coordinates.BOX_2D:
        y, x, bottom, right = box
    else:
        x, y, right, bottom = box
    return {"page": anchor["page"], "bbox": [x, y, right - x, bottom - y]}


def normalize(raw, frames, coordinates: Coordinates):
    """Decode wire anchors once, validate references and return PDF-point boxes."""
    if not isinstance(raw, dict):
        raise ValueError("Expected a FormSpec object")
    value = dict(raw, schemaVersion=VERSION)
    if coordinates in CORNERS:
        for group in ("regions", "evidence"):
            if isinstance(raw.get(group), dict):
                value[group] = {k: _decode_corners(v, coordinates) for k, v in raw[group].items()}
    return validate_spec(value, frames, coordinates)


def validate_spec(value, frames, coordinates: Coordinates = Coordinates.POINTS):
    """Validate both cached PDF-point specs and freshly decoded model output."""
    spec = PredictFormSpec.model_validate(value).model_dump(mode="json", exclude_unset=True)
    for group in ("regions", "evidence"):
        for anchor in spec[group].values():
            if anchor["page"] > len(frames):
                raise ValueError("Anchor references an unknown page")
            frame = frames[anchor["page"] - 1]
            width, height = frame.points
            x, y, w, h = anchor["bbox"]
            if coordinates == Coordinates.PIXELS:
                if frame.scale is None:
                    raise ValueError("Pixel coordinates require a raster")
                sx, sy = frame.scale
                x, y, w, h = x / sx, y / sy, w / sx, h / sy
            elif coordinates != Coordinates.POINTS:
                x, y = x / 1000 * width, y / 1000 * height
                w, h = w / 1000 * width, h / 1000 * height
            if x + w > width + 1e-6 or y + h > height + 1e-6:
                raise ValueError(f"Anchor outside page {anchor['page']}, check coordinate settings")
            anchor["bbox"] = [x, y, w, h]
    return spec
