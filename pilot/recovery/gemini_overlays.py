"""Render private answer-region overlays and select a reproducible visual audit."""

import hashlib
import json
import random
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

COLORS = {"text": "#0066f5", "date": "#a100d0", "choice": "#008350"}


def render(page, spec, path, number):
    # Gemini consumed the unrotated CropBox. Restore the viewer orientation last.
    rotation = page.rotation
    page.set_rotation(0)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csRGB)
    image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    draw = ImageDraw.Draw(image, "RGBA")
    boxes = []
    risk = 0
    for field in spec["fields"].values():
        color = COLORS[field["type"]]
        for key in field["regions"]:
            region = spec["regions"][key]
            if region["page"] != number:
                continue
            x, y, w, h = region["bbox"]
            rect = pymupdf.Rect(x, y, x + w, y + h)
            if rect.get_area() > 0.05 * page.rect.get_area() or any(
                (rect & other).get_area() > 0.5 * min(rect.get_area(), other.get_area())
                for other in boxes
            ):
                risk += 1
            boxes.append(rect)
            draw.rectangle(
                (2 * x, 2 * y, 2 * (x + w), 2 * (y + h)),
                fill=color + "29",
                outline=color,
                width=3,
            )
    image = image.rotate(-rotation, expand=True)
    sheet = Image.new("RGB", (image.width, image.height + 48), "white")
    sheet.paste(image, (0, 48))
    header = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=min(26, image.width // 30))
    header.text(
        (12, 8), f"Page {number}   /   {len(boxes)} regions", font=font, fill="#183049"
    )
    for i, (name, color) in enumerate(COLORS.items()):
        header.text((image.width * (0.56 + 0.145 * i), 8), name, font=font, fill=color)
    sheet.save(path, quality=91, subsampling=0)
    return len(boxes), risk


def main(source, run, dest):
    folder = dest / "pages"
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for i, line in enumerate((source / "documents.jsonl").read_text().splitlines(), 1):
        row = json.loads(line)
        key = row["document_id"]
        data = (source / row["pdf"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != key:
            raise ValueError("Source mismatch")
        spec = json.loads((run / "candidates" / f"{key}.json").read_bytes())
        metrics = json.loads((run / "metrics" / f"{key}.json").read_bytes())
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            counts = [
                render(page, spec, folder / f"{key}-{n}.jpg", n)
                for n, page in enumerate(doc, 1)
            ]
        if len(counts) != row["page_count"] or sum(c for c, _ in counts) != len(
            spec["regions"]
        ):
            raise ValueError("Incomplete coverage")
        records.append(
            {
                "index": i,
                "document_id": key,
                "regions": [c for c, _ in counts],
                "flags": sum(r for _, r in counts),
                "fields": len(spec["fields"]),
                "strategy": metrics.get("strategy", "one-shot"),
            }
        )
    if len(records) != 200 or sum(len(r["regions"]) for r in records) != 458:
        raise ValueError("Unexpected snapshot")
    rng = random.Random(23)
    standard = [r for r in records if r["strategy"] == "one-shot"]
    compact = [r for r in records if r["strategy"] == "compact-retry"]

    def select(group, rows):
        for r in rows:
            r["sample"] = group

    select("random", rng.sample(standard, 10))
    select("compact", rng.sample(compact, 5))
    remaining = [r for r in standard if "sample" not in r]
    select("dense", sorted(remaining, key=lambda r: -max(r["regions"]))[:5])
    remaining = [r for r in remaining if "sample" not in r]
    select("geometry", sorted(remaining, key=lambda r: -r["flags"])[:10])
    (dest / "index.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
