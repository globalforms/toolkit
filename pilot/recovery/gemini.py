"""Send the verified shortlist to Google for one-shot FormSpec prediction."""

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from globalforms.predict import run
from globalforms.predict.cache import atomic_write

MODEL = "google:gemini-4-hydrogen"


def read_pdf(source, key):
    data = (source / "pdfs" / f"{key}.pdf").read_bytes()
    if hashlib.sha256(data).hexdigest() != key:
        raise ValueError("PDF hash mismatch")
    return data


def shortlist(source):
    rows = [json.loads(line) for line in (source / "documents.jsonl").read_text().splitlines()]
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


def predict(source, dest, key):
    result = run(read_pdf(source, key), model=MODEL, cache_dir=dest / "cache")
    for folder, value in (("metrics", result.metrics), ("candidates", result.spec)):
        atomic_write(dest / folder / f"{key}.json", json.dumps(value, indent=2).encode())


def main(source, dest):
    keys = shortlist(source)
    failed = 0
    # Isolate PDFium in separate processes.
    with ProcessPoolExecutor(max_workers=8) as pool:
        jobs = {pool.submit(predict, source, dest, key): i for i, key in enumerate(keys, 1)}
        for count, job in enumerate(as_completed(jobs), 1):
            try:
                job.result()
            except Exception as exc:
                failed += 1
                print(f"Sample {jobs[job]} failed ({type(exc).__name__})", flush=True)
            print(f"{count}/{len(keys)} processed, {failed} failed", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    root, output = map(Path, sys.argv[1:])
    sys.exit(main(root, output))
