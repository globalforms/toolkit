"""One document, one coordinate contract for both prompting and decoding."""
from base64 import b64encode
import json

from globalforms import PredictFormSpec, prediction_instructions
from globalforms.rasterize import render_pdf

UNITS = {
    "normalized": "units normalized independently to 0–1000 along each axis",
    "pixels": "image pixels at the supplied dimensions",
    "points": "PDF points",
}


def prepare(pdf, deployment):
    settings = deployment.settings
    prompt = prediction_instructions()
    pages = []
    chat = settings.protocol == "chat"
    if settings.input == "pdf":
        content = [{"type": "input_file", "filename": "form.pdf",
                    "file_data": "data:application/pdf;base64," + b64encode(pdf).decode("ascii")}]
    else:
        pages = render_pdf(pdf)
        if not pages:
            raise ValueError("Empty PDF")
        if "top-left PDF points" not in prompt:
            raise ValueError("Review raster coordinate instructions for this contract")
        prompt = prompt.replace("top-left PDF points", "top-left " + UNITS[settings.coordinates])
        content = []
        for page in pages:
            width, height = page.size_pts if settings.coordinates == "points" else page.image_size
            unit = "points" if settings.coordinates == "points" else "pixels"
            label = f"Page {page.page} ({width} x {height} {unit})"
            content.append({"type": "text" if chat else "input_text", "text": label})
            url = page.data_url()
            content.append({"type": "image_url", "image_url": {"url": url}} if chat else
                           {"type": "input_image", "image_url": url})

    schema = {"name": "form_spec", "schema": PredictFormSpec.model_json_schema(), "strict": False}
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
    return request, pages


def normalize(raw, pages, coordinates):
    spec = PredictFormSpec.model_validate(raw).model_dump(mode="json", exclude_unset=True)
    if pages:
        for group in ("regions", "evidence"):
            for anchor in spec[group].values():
                if anchor["page"] > len(pages):
                    raise ValueError("Anchor references an unknown page")
                page = pages[anchor["page"] - 1]
                box = anchor["bbox"]
                if coordinates == "normalized":
                    box = page.normalized_to_points(box)
                elif coordinates == "pixels":
                    box = page.to_pdf_points(box)
                x, y, w, h = box
                if x + w > page.size_pts[0] + 1e-6 or y + h > page.size_pts[1] + 1e-6:
                    raise ValueError(f"Anchor outside page {page.page}, check coordinate settings")
                anchor["bbox"] = box
    return spec
