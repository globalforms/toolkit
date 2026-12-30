"""Revalidate a local cache and emit aggregate counts only."""

import json
import re
import sys
from collections import Counter
from pathlib import Path

from predict import pdf, records

from globalforms.spec import PredictFormSpec

# Search hits are review leads. Never treat word matches as reference labels.
CUES = {
    "date_mask": r"(?<![a-z])(?:dd/mm/yyyy|mm/dd/yyyy|yyyy-mm-dd)(?![a-z])",
    "localized_mask": r"dd/mm/jjjj|gg/mm/aaaa|jj/mm/aaaa|tt\.mm\.jjjj",
    "one": r"\b(?:check|select|tick) one\b(?! or more)",
    "many": r"\b(?:(?:check|select|tick) all|tick one or more|check as many|multiple selections)\b",
    "obligation": r"mandatory|required field|obligatoire|verplicht|pflichtfeld|obbligatori",
}


def summarize(root, dest):
    counts = Counter()
    ids = set(root.joinpath("shortlist.txt").read_text().splitlines())
    assert ids == {f.stem for f in (dest / "candidates").glob("*.json")}
    expected = set()
    for row, file in records(root / "documents.jsonl"):
        key = row["document_id"]
        assert key == row["sha256"]
        ids.remove(key)
        spec = PredictFormSpec.model_validate_json(
            (dest / "candidates" / (key + ".json")).read_bytes()
        )
        pages = json.loads((dest / "audit" / (key + ".json")).read_text())
        with pdf.open(file) as doc:
            assert len(doc) == len(pages) == row["page_count"]
            bounds = [p.rect for p in doc]
        for anchor in [*spec.regions.values(), *spec.evidence.values()]:
            x, y, w, h = anchor.bbox
            b = bounds[anchor.page - 1]
            assert x + w <= b.width + 0.001 and y + h <= b.height + 0.001
        assert sum(p["fields"] for p in pages) == len(spec.fields)
        counts["documents"] += 1
        counts["nonempty_documents"] += bool(spec.fields)
        counts["pages"] += len(pages)
        counts["pages_with_widgets"] += sum(p["widgets"] for p in pages)
        counts["ocr_pages"] += sum(p["source"] == "ocr" for p in pages)
        counts["empty_pages"] += sum(not p["fields"] for p in pages)
        counts.update(f.type for f in spec.fields.values())
        counts["date_constraints"] += len(spec.validations)
        counts["documents_with_date_constraints"] += bool(spec.validations)
        counts["documents_with_repeated_labels"] += len(
            {f.label.casefold() for f in spec.fields.values()}
        ) < len(spec.fields)
        for name, pattern in CUES.items():
            counts["cue_documents_" + name] += any(
                re.search(pattern, " ".join(p["text"]), re.IGNORECASE) for p in pages
            )
        expected.update((key, i + 1) for i in range(len(pages)))
    for row, _ in records(root / "pages.jsonl"):
        expected.remove((row["document_id"], row["page"]))
    assert not expected and not ids
    return counts


if __name__ == "__main__":
    print(json.dumps(summarize(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))
