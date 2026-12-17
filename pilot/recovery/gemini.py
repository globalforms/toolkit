"""Send the verified shortlist to Google for one-shot FormSpec prediction."""

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium

from globalforms.predict import run
from globalforms.predict.api import Prediction
from globalforms.predict.cache import atomic_write
from globalforms.predict.documents import Frame, normalize, prepare, validate_spec
from globalforms.predict.providers import resolve
from globalforms.predict.transport import dispatch
from globalforms.rasterize import pdf_page_sizes

MODEL = "google:gemini-4-hydrogen"


def read_pdf(source, key):
    data = (source / "pdfs" / f"{key}.pdf").read_bytes()
    if hashlib.sha256(data).hexdigest() != key:
        raise ValueError("PDF hash mismatch")
    return data


def shortlist(source):
    rows = [
        json.loads(line)
        for line in (source / "documents.jsonl").read_text().splitlines()
    ]
    keys = [row["document_id"] for row in rows]
    expected = set((source / "shortlist.txt").read_text().splitlines())
    if len(keys) != 200 or len(set(keys)) != 200 or set(keys) != expected:
        raise ValueError("Expected 200 unique shortlisted PDFs")
    for row in rows:
        key = row["document_id"]
        if key != row["sha256"] or row["pdf"] != f"pdfs/{key}.pdf":
            raise ValueError("Unexpected manifest entry")
        read_pdf(source, key)
    return keys


def compact_prediction(data):
    deployment = resolve(MODEL, None)
    request, frames = prepare(data, deployment)
    request.prompt += """
For this pass prioritize capturing every answer area within the output budget.
Use short sequential IDs. Use only text, date or choice as field types.
Represent checkboxes as choice. Each choice must have exactly the same region
IDs in regions and in the values of options, once each. No shared IDs between
fields. Omit optional details. Leave rules and validations as empty arrays,
sections and evidence as empty objects, and all evidenceIds empty.
Return compact JSON without whitespace outside strings."""
    metrics = {
        "provider": deployment.provider,
        "model": deployment.model,
        "pdf_sha256": hashlib.sha256(data).hexdigest(),
        "strategy": "compact-retry",
    }
    raw = dispatch(deployment, request, metrics)
    return Prediction(normalize(raw, frames, deployment.settings.coordinates), metrics)


def predict(source, dest, key, compact=False):
    data = read_pdf(source, key)
    # The toolkit expects anchors relative to the unrotated CropBox.
    with pdfium.PdfDocument(data) as doc:
        rotations = [page.get_rotation() for page in doc]
        if any(rotations):
            for page in doc:
                page.set_rotation(0)
            buffer = BytesIO()
            doc.save(buffer)
            data = buffer.getvalue()
    candidate = dest / "candidates" / f"{key}.json"
    metrics = dest / "metrics" / f"{key}.json"
    if candidate.exists() and metrics.exists():
        info = json.loads(metrics.read_bytes())
        if (
            info.get("source_sha256", info["pdf_sha256"]) == key
            and f"{info['provider']}:{info['model']}" == MODEL
        ):
            frames = [Frame(size) for size in pdf_page_sizes(data)]
            validate_spec(json.loads(candidate.read_bytes()), frames)
            return

    if compact:
        result = compact_prediction(data)
    else:
        result = run(data, model=MODEL, cache_dir=dest / "cache")
    result.metrics.update(source_sha256=key, original_rotations=rotations)
    atomic_write(metrics, json.dumps(result.metrics, indent=2).encode())
    atomic_write(candidate, json.dumps(result.spec, indent=2).encode())


def main(source, dest, compact):
    keys = shortlist(source)
    failed = 0
    # Isolate PDFium in separate processes.
    with ProcessPoolExecutor(max_workers=8) as pool:
        jobs = {
            pool.submit(predict, source, dest, key, compact): i
            for i, key in enumerate(keys, 1)
        }
        for count, job in enumerate(as_completed(jobs), 1):
            try:
                job.result()
            except (ValueError, OSError, RuntimeError) as exc:
                failed += 1
                print(f"Sample {jobs[job]} failed ({type(exc).__name__})", flush=True)
            print(f"{count}/{len(keys)} processed, {failed} failed", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument(
        "--compact-retry",
        action="store_true",
        help="Use a reduced prompt for missing predictions",
    )
    args = parser.parse_args()
    raise SystemExit(main(args.source, args.dest, args.compact_retry))
