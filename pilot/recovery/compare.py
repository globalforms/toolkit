"""Render one private side-by-side comparison from a one-based manifest index."""

import json
import sys
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont


def compare(source, run, index, offline):
    rows = (source / "documents.jsonl").read_text().splitlines()
    if not 1 <= index <= len(rows):
        raise ValueError("Invalid manifest index")
    row = json.loads(rows[index - 1])
    key = row["document_id"]
    target = run / "overlays"
    target.mkdir(exist_ok=True)
    models = [
        ("Gemini 4 Hydrogen", run, "#0061df"),
        ("Offline baseline", offline, "#c43800"),
    ]
    with pymupdf.open(source / row["pdf"]) as doc:
        for n, page in enumerate(doc, 1):
            if page.rotation:
                raise ValueError("This comparison requires unrotated pages")
            pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
            base = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            w, h = base.size
            result = Image.new("RGB", (2 * w + 12, h + 78), "#dee4ed")
            for i, (name, root, color) in enumerate(models):
                spec = json.loads((root / "candidates" / f"{key}.json").read_bytes())
                boxes = [r["bbox"] for r in spec["regions"].values() if r["page"] == n]
                panel = base.copy()
                draw = ImageDraw.Draw(panel, "RGBA")
                for x, y, width, height in boxes:
                    draw.rectangle(
                        (2 * x, 2 * y, 2 * (x + width), 2 * (y + height)),
                        outline=color,
                        fill=color + "24",
                        width=3,
                    )
                offset = i * (w + 12)
                result.paste(panel, (offset, 78))
                header = ImageDraw.Draw(result)
                header.rectangle((offset, 0, offset + w - 1, 77), fill=color)
                header.text(
                    (offset + 24, 18),
                    f"{name}    /    {len(boxes)} regions",
                    font=ImageFont.load_default(size=36),
                    fill="white",
                )
            result.save(target / f"{key}-{n}.png")


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4]))
