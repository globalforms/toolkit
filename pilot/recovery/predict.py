"""Offline baseline. All source-derived files belong in restricted storage."""

import hashlib
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pymupdf as pdf
from rapidocr_onnxruntime import RapidOCR

from globalforms.spec import PredictFormSpec

CFG = json.loads(Path(__file__).with_name("config.json").read_text())
S = CFG["raster_scale"]


@lru_cache
def engine():
    return RapidOCR(**CFG["ocr"])


def lines(page, gray):
    native = []
    for block in page.get_text("dict", flags=0)["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            if text:
                native.append((pdf.Rect(line["bbox"]) * page.rotation_matrix, text))
    if sum(len(t) for _, t in native) >= CFG["ocr_below_characters"]:
        return native, "native"
    result, _ = engine()(gray)
    return [
        (pdf.Rect(*np.min(b, axis=0), *np.max(b, axis=0)) / S, t) for b, t, _ in result
    ] or native, "ocr"


def targets(page, gray, printed):
    widgets = [
        w
        for w in page.widgets()
        if w.field_type_string
        in ("Text", "CheckBox", "RadioButton", "Signature", "ComboBox", "ListBox")
    ]
    if widgets:
        for w in widgets:
            yield (
                w.rect * page.rotation_matrix,
                w.field_type_string in ("CheckBox", "RadioButton"),
                w.field_label or w.field_name,
            )
        return
    ink = cv2.threshold(gray, CFG["ink_threshold"], 255, cv2.THRESH_BINARY_INV)[1]
    boxes = []
    marks = []
    for contour in cv2.findContours(ink, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv2.boundingRect(contour)
        mark = 6 * S <= w <= 17 * S and 0.8 * w <= h <= 1.2 * w
        if not mark and not (26 * S <= w <= 350 * S and 10 * S <= h <= 48 * S):
            continue
        if (
            cv2.contourArea(contour) < 0.78 * w * h
            or ink[y + 3 : y + h - 3, x + 3 : x + w - 3].mean() > 19
        ):
            continue
        box = pdf.Rect(x, y, x + w, y + h) / S
        if not any((box & b).get_area() > 0.65 * box.get_area() for b in boxes):
            boxes.append(box)
            if mark:
                marks.append(box)
            else:
                yield box, False, None
    # Touching cells have no space for individual option captions.
    while marks:
        left = min(marks, key=lambda b: (b.x0, b.y0))
        marks.remove(left)
        run = [left]
        for b in sorted(marks, key=lambda b: b.x0):
            if (
                abs(b.y0 - left.y0) <= 1.5
                and abs(b.height - left.height) <= 2
                and abs(b.width - left.width) <= 2
                and -0.5 <= b.x0 - run[-1].x1 <= 3
            ):
                run.append(b)
                marks.remove(b)
        if len(run) >= 3:
            yield left | run[-1], False, None
        else:
            for cell in run:
                yield cell, True, None
    kernel = np.ones((1, S * CFG["min_line_pt"]), np.uint8)
    # Join dots before testing line length. Still test whitespace on the original.
    joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((1, 4 * S + 1), np.uint8))
    strokes = cv2.morphologyEx(joined, cv2.MORPH_OPEN, kernel)
    for c in cv2.findContours(strokes, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        x, y, w, h = cv2.boundingRect(c)
        if h > 3 * S or w > 0.78 * gray.shape[1] or y < 12 * S:
            continue
        # Reject strokes synthesized by joining ordinary text.
        if (
            ink[y : y + h, x : x + w].mean() < 150
            and ink[y - 8 * S : y - 3, x : x + w].mean() > 5
        ):
            continue
        box = pdf.Rect(x, y - 12 * S, x + w, y) / S
        if ink[y - 10 * S : y - 2, x : x + w].mean() < 15 and not any(
            (box & b).get_area() > 0.5 * box.get_area() for b in boxes
        ):
            boxes.append(box)
            yield box, False, None
    if not boxes:
        # Whitespace after a short prompt, bounded by the next printed run.
        for r, text in printed:
            if len(text) > 75 or not text.endswith((":", "：")):
                continue
            right = min(
                [page.rect.width - 24]
                + [
                    q.x0
                    for q, _ in printed
                    if q.x0 > r.x1 and q.y0 < r.y1 and q.y1 > r.y0
                ]
            )
            if right - r.x1 > 40:
                yield pdf.Rect(r.x1 + 2, r.y0, right, r.y1), False, text


def nearest(box, mark, labels):
    def cost(item):
        r, _ = item
        dy = abs(r.y0 + r.y1 - box.y0 - box.y1) / 2
        beside = abs(r.x0 - box.x1) if mark else abs(r.x1 - box.x0)
        above = abs(r.x0 - box.x0) + 2 * abs(box.y0 - r.y1) + 10
        return min(beside + 3 * dy, above)

    best = min(labels, key=cost, default=None)
    return best if best and cost(best) < 120 else None


def predict(doc):
    spec = PredictFormSpec(
        schemaVersion=CFG["schemaVersion"],
        fields={},
        regions={},
        evidence={},
        sections={},
        rules=[],
        validations=[],
    ).model_dump()
    audit = []
    for page in doc:

        def anchor(r, page=page):
            return {"page": page.number + 1, "bbox": [r.x0, r.y0, r.width, r.height]}

        pix = page.get_pixmap(
            matrix=pdf.Matrix(S, S), colorspace=pdf.csGRAY, annots=False
        )
        gray = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
        printed, source = lines(page, gray)
        labels = [
            (r & page.rect, t.strip(" _.:"))
            for r, t in printed
            if t.strip(" _.:") and not (r & page.rect).is_empty
        ]
        start = len(spec["fields"])
        for rect, mark, fallback in sorted(
            targets(page, gray, printed), key=lambda a: (a[0].y0, a[0].x0)
        ):
            rect = rect & page.rect
            match = nearest(rect, mark, labels)
            if rect.is_empty or not (match or fallback):
                continue
            key = f"f{len(spec['fields']) + 1}"
            label = match[1] if match else fallback
            if match:
                spec["evidence"][key] = anchor(match[0])
            mask = re.search("YYYY-MM-DD|DD/MM/YYYY|MM/DD/YYYY", label.upper())
            date = mask or re.search(
                r"\b(date|datum|fecha|data di)\b", label, re.IGNORECASE
            )
            kind = "choice" if mark else "date" if date else "text"
            spec["regions"][key] = anchor(rect)
            spec["fields"][key] = {
                "type": kind,
                "label": label,
                "section": None,
                "regions": [key],
                "evidenceIds": [key] if match else [],
                "options": {label: key} if mark else {},
            }
            if mask and match and not mark:
                spec["validations"].append(
                    {
                        "kind": "date_format",
                        "format": mask[0],
                        "fields": [key],
                        "evidenceIds": [key],
                    }
                )
        audit.append(
            {
                "source": source,
                "widgets": bool(list(page.widgets())),
                "fields": len(spec["fields"]) - start,
                "text": [t for _, t in printed],
            }
        )
    return PredictFormSpec.model_validate(spec), audit


def records(path):
    for line in path.read_text().splitlines():
        row = json.loads(line)
        file = path.parent / row.get("pdf", row.get("image"))
        if hashlib.sha256(file.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(file)
        yield row, file


if __name__ == "__main__":
    root, dest = map(Path, sys.argv[1:])
    for folder in ("candidates", "audit"):
        (dest / folder).mkdir(parents=True, exist_ok=True)
    for i, (row, file) in enumerate(records(root / "documents.jsonl"), 1):
        name = row["document_id"] + ".json"
        with pdf.open(file) as doc:
            assert len(doc) == row["page_count"]
            candidate, audit = predict(doc)
        (dest / "candidates" / name).write_text(
            candidate.model_dump_json(indent=2, exclude_none=False)
        )
        (dest / "audit" / name).write_text(json.dumps(audit, ensure_ascii=False))
        print(i, len(candidate.fields), flush=True)
    print("verified images", sum(1 for _ in records(root / "pages.jsonl")))
