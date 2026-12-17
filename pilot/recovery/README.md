# Offline recovery pilot

This is an unreviewed baseline for [the discussion](../discussion/recovery-audit.md). It makes no external inference calls. Keep the snapshot, extracted text and candidate JSON in restricted storage. Only aggregate counts and synthetic probes belong in this public checkout.

Use Python 3.12 (tested on macOS arm64 with 3.12.16). Set SOURCE to the authorized snapshot root containing documents.jsonl, pages.jsonl, shortlist.txt and their files. Check the revision against [config.json](config.json). Use a fresh destination for each run. From the repository root run

```sh
uv venv --python 3.12 output/recovery-env
PY=output/recovery-env/bin/python
uv pip install --python "$PY" -r pilot/recovery/requirements.txt
DEST=output/recovery
PYTHONPATH=src "$PY" pilot/recovery/predict.py "$SOURCE" "$DEST"
PYTHONPATH=src "$PY" pilot/recovery/audit.py "$SOURCE" "$DEST"
uv run --locked python pilot/recovery/probes.py
uv run --locked python -m unittest discover -s pilot/recovery
```

Each candidates file is a PredictFormSpec keyed by source SHA-256 in the filename. The matching audit file stores private page text, label source, widget presence and field counts. The audit checks source hashes, shortlist membership, page joins, JSON validity and anchor bounds. Compare its output with [summary.json](summary.json). Run with assertions enabled.

The predictor renders the PDFs at 144 dpi, independent of the supplied 300 dpi PNGs. PyMuPDF supplies text and widget rectangles. Sparse pages use RapidOCR's bundled ONNX detection, orientation and recognition models with package defaults except the thread settings in config. No LLM, prompts or sampling. Pages with supported widgets skip the raster detector. Otherwise OpenCV finds empty rectangles and horizontal strokes, joins dotted runs, and groups three or more adjacent similar small cells. Short colon prompts provide a fallback. See [predict.py](predict.py) for exact geometry thresholds and nearest-label costs. Coordinates use one-based pages and top-left PDF points.

Every mark becomes a singleton choice. Entry types use a small date vocabulary and three mask patterns. The baseline leaves roles, sections, choice rules and most validations unresolved. Empty collections are abstentions. Native text can be garbled and OCR has limited script coverage. Never use these candidates as references.

## Hosted comparison with Gemini

Only run this on a snapshot authorized for Google processing. Each cache miss sends
the entire PDF to Google and may incur charges. Export GOOGLE_API_KEY and set
SOURCE as above. Keep the destination private and separate from the offline run.

```sh
uv run --locked --extra predict python pilot/recovery/gemini.py "$SOURCE" output/hydrogen
```

The script verifies all 200 PDFs before inference, then runs up to eight one-shot
requests concurrently with google:gemini-4-hydrogen. Candidates and metrics use
the document SHA-256 as filename. There is no offline OCR audit. A failed sample
prints its one-based manifest position and causes a nonzero exit after the batch.
Repeat the command with the same destination to reuse cached successes.

The toolkit rejects PDF display rotations. For rotated inputs the script clears
the rotation metadata in memory, retaining the unrotated CropBox coordinate
system. Metrics record the original rotations and the source and request hashes.
Existing candidates are revalidated on resume. Use a fresh destination for a
new experiment.

For documents that still fail, an optional second pass trades coverage for
shorter responses. Run it only after the standard batch finishes.

```sh
uv run --locked --extra predict python pilot/recovery/gemini.py "$SOURCE" output/hydrogen --compact-retry
```

This sends only missing predictions to the same Gemini model with additional
instructions to focus on answer areas and leave rules, validations, sections
and evidence empty. It uses the same PDF preparation, schema, coordinate
conversion and validation. Report these results separately using the
`compact-retry` strategy in metrics. Neither pass repairs invalid model output.

## Comparing the 200 predictions

| Predictor | Answer regions | Logical fields | Text | Choice | Date | Rules | Validations |
|---|---:|---:|---:|---:|---:|---:|---:|
| Offline | 13,170 | 13,170 | 9,687 | 3,224 | 259 | 0 | 11 |
| Gemini 4 Hydrogen | 13,277 | 10,463 | 8,126 | 1,403 | 934 | 535 | 663 |

The systems differ by just 107 regions but 2,707 logical fields. Offline assigns
one region to each field. Gemini can group multiple regions into a single
choice field. Similar counts say little about whether boxes cover the same
places. These totals describe predictions and cannot establish accuracy.

175 documents passed on the first attempt. Ten more passed with the standard
prompt after retries or rotation handling. The 15 compact retries account for
1,692 fields and explicitly omit semantic details. Cache-hit timings measure
replay. See #36, #37 and #38 for proposed scoring checks.

### Private visual check

Using the offline environment above with Pillow installed, select a one-based
manifest position for an unrotated document. SOURCE must include the original
offline candidates under recovery/candidates. Run from the repository root.

```sh
uv pip install --python "$PY" pillow==13.0.0
"$PY" pilot/recovery/compare.py "$SOURCE" output/hydrogen "$INDEX"
```

The PNGs under output/hydrogen/overlays show Gemini on the left in blue and
offline on the right in orange. Keep them private. On one single-page form at
the median Gemini region count among standard single-page predictions, Gemini
covered both lower signer blocks. Offline missed both and marked several labels.
Some Gemini boxes crossed cell borders. This single visual check motivates
reviewing disagreements before treating either system as a reference.
