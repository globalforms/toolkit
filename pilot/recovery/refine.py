"""Experimental, geometry-only alignment of predicted regions to PDF controls."""

import itertools
from copy import deepcopy
from math import hypot

import cv2
import numpy as np
import pymupdf as pdf


def center(rect):
    return (rect.tl + rect.br) * 0.5


def controls(page):
    """Combine adjacent digit widgets into a single answer envelope."""
    digits = []
    for widget in page.widgets():
        rect = widget.rect
        if rect.is_empty or not page.rect.contains(rect) or widget.field_flags & 1:
            continue
        if widget.field_type_string in ("CheckBox", "RadioButton"):
            yield "choice", rect
        elif widget.field_type_string == "Text":
            if rect.width <= 1.15 * rect.height and rect.width <= 18:
                digits.append(rect)
            else:
                yield "entry", rect
    pending = sorted(digits, key=lambda r: r.x0)
    while pending:
        row = pending.pop(0)
        for other in pending.copy():
            if (
                abs(row.y0 - other.y0) <= 2
                and abs(row.y1 - other.y1) <= 2
                and -1 <= other.x0 - row.x1 <= row.height
            ):
                row = row | other
                pending.remove(other)
        yield "entry", row


def empty_cells(page):
    """Use enclosed blank interiors only. Reject printed content and open lines."""
    pix = page.get_pixmap(matrix=pdf.Matrix(2, 2), colorspace=pdf.csGRAY, annots=False)
    gray = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    for contour in cv2.findContours(
        (gray > 210).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )[0]:
        x, y, w, h = cv2.boundingRect(contour)
        if (
            16 <= h <= 90
            and w >= 2 * h
            and gray[y + 2 : y + h - 2, x + 2 : x + w - 2].min() > 210
        ):
            yield pdf.Rect(x, y, x + w, y + h) * 0.5


def plausible(box, target):
    if box.is_empty or target.is_empty:
        return False
    delta = center(box) - center(target)
    return (
        0.55 <= target.width / box.width <= 1.7
        and 0.45 <= target.height / box.height <= 1.7
        and abs(delta.x) <= min(18, max(5, box.width * 0.3))
        and abs(delta.y) <= min(48, max(20, max(box.height, target.height) * 4))
    )


def ordered_matches(boxes, targets):
    """Only align complete, vertically ordered groups with an unambiguous column."""
    edges = {
        k: {i for i, t in enumerate(targets) if plausible(b, t)}
        for k, b in boxes.items()
    }
    while edges:
        k, ids = edges.popitem()
        keys = [k]
        while True:
            neighbors = [j for j, v in edges.items() if ids & v]
            if not neighbors:
                break
            for j in neighbors:
                ids.update(edges.pop(j))
                keys.append(j)
        if len(keys) != len(ids):
            continue
        keys.sort(key=lambda j: center(boxes[j]).y)
        column = sorted((targets[i] for i in ids), key=lambda t: center(t).y)
        if any(
            center(boxes[a]).y == center(boxes[b]).y
            for a, b in itertools.pairwise(keys)
        ):
            continue
        if any(a.y1 > b.y0 + 1 for a, b in itertools.pairwise(column)):
            continue
        if any(not plausible(boxes[j], t) for j, t in zip(keys, column)):
            continue
        yield from zip(keys, column)


def refine_page(spec, page):
    """Return a copy with only matched boxes changed, plus a private movement log."""
    if page.rotation:
        raise ValueError("Expected unrotated page coordinates")
    result = deepcopy(spec)
    changes = {}
    candidates = list(controls(page))
    for kind in ("choice", "entry"):
        boxes = {}
        for f in spec["fields"].values():
            if (f["type"] == "choice") != (kind == "choice"):
                continue
            for k in f["regions"]:
                r = spec["regions"][k]
                if r["page"] == page.number + 1:
                    x, y, w, h = r["bbox"]
                    boxes[k] = pdf.Rect(x, y, x + w, y + h)
        targets = [r for group, r in candidates if group == kind]
        assignments = dict(ordered_matches(boxes, targets))
        if kind == "entry" and len(assignments) < len(boxes):
            # Never override a widget or choose between adjacent plausible rows.
            cells = [
                c
                for c in empty_cells(page)
                if not any(c.intersects(t) for _, t in candidates)
            ]
            possible = {
                k: [
                    c
                    for c in cells
                    if plausible(b, c)
                    and abs(center(b).y - center(c).y) < b.height
                    and abs(center(b).x - center(c).x) < 4
                    and 0.85 < c.width / b.width < 1.15
                ]
                for k, b in boxes.items()
                if k not in assignments
            }
            for k, options in possible.items():
                if (
                    len(options) == 1
                    and sum(options[0] in v for v in possible.values()) == 1
                ):
                    assignments[k] = options[0]
        for k, t in assignments.items():
            delta = center(t) - center(boxes[k])
            changes[k] = hypot(delta.x, delta.y)
            result["regions"][k]["bbox"] = [t.x0, t.y0, t.width, t.height]
    return result, changes


def main(argv=None):
    import argparse
    import hashlib
    import json
    from pathlib import Path

    from globalforms.spec import PredictFormSpec

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("index", type=int, nargs="?", help="Manifest position for archived batches only")
    parser.add_argument("page", type=int)
    args = parser.parse_args(argv)
    if args.index is None:
        data = args.source.read_bytes()
        key = json.loads((args.run / "metrics.json").read_bytes())["pdf_sha256"]
        prediction = args.run / "prediction.json"
    else:
        rows = (args.source / "documents.jsonl").read_text().splitlines()
        if not 1 <= args.index <= len(rows):
            parser.error("Use a one-based document index")
        row = json.loads(rows[args.index - 1])
        key = row["document_id"]
        data = (args.source / row["pdf"]).read_bytes()
        prediction = args.run / "candidates" / f"{key}.json"
    if hashlib.sha256(data).hexdigest() != key:
        raise ValueError("Source mismatch")
    spec = json.loads(prediction.read_bytes())
    PredictFormSpec.model_validate(spec)
    with pdf.open(stream=data, filetype="pdf") as doc:
        if not 1 <= args.page <= len(doc):
            parser.error("Use a one-based page number")
        result, changes = refine_page(spec, doc[args.page - 1])
    PredictFormSpec.model_validate(result)
    args.dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = args.dest / f"{key}-page-{args.page}.json"
    with path.open("x") as stream:
        json.dump(result, stream, indent=2)
    print(f"Matched {len(changes)} regions")


if __name__ == "__main__":
    main()
