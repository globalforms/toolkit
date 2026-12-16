# Track A and Track B starters with Vercel AI Gateway

From the repository root, run `uv sync --locked --extra gateway`. Run the following
commands from this directory with that Python environment activated. See
`python gateway.py --help` and `python contract.py --help` for the CLI commands. Run the offline Gateway tests with
`python -m unittest -v test_gateway`.

## Candidate checks for Track A (pilot-2)

These checks use public guidance and a practice form. They work without Gateway credentials.

1. Export the versioned schema and public prediction instructions with `python contract.py export`.
   The export includes `schemaVersion` and `promptSha256`. Record both with your run.
2. Run `python contract.py validate < prediction.json`. This checks the schema
   and cross-references, including ownership of answer regions.
3. Compare the output directly to the blank form. Use one field per distinct answer area,
   copy labels and choice captions in the source language, and box the writable area
   in top-left PDF points. Use evidence boxes for printed labels and instructions.
4. To rehearse scoring with a public reference, run
   `python score.py ../../fixtures/locker/predictions/flash-lite.json ../../fixtures/locker/review.json`.
   This archived prediction earns 100% geometry and joint-field F1. N/A denotes zero support.

Contract validation verifies structure and internal consistency. Practice scores use
a labeled fixture, and geometry and field matches on evaluation forms depend on the
reference and evaluator alignment. The validation command works without a reference.

## Generate a Track A submission

Set `AI_GATEWAY_API_KEY` (or `VERCEL_OIDC_TOKEN`) and a qualified `MODEL_ID` for a
Gateway model that supports PDF file inputs and the emitted JSON Schema, including
dynamic keys. The starter uses the OpenAI Responses API via AI Gateway. A cache miss
can incur provider charges.

No Vercel setup? Two alternatives, neither needing Vercel:

- **Bring your own provider.** The starter speaks the OpenAI Responses API, so
  any endpoint that exposes it works: set `OPENAI_BASE_URL` and `OPENAI_API_KEY`
  (e.g. OpenAI's own API) and re-run. The cache key includes the endpoint, so a
  cached result from one provider is never replayed for another.
- **No credentials at all.** The offline checks work without any:
  `python contract.py validate < prediction.json`,
  `python score.py prediction.json review.json` (and the Track B equivalents).
  Cached predictions replay without credentials too.

**Gemini is not covered by this path.** The starter speaks the OpenAI Responses API
(`/v1/responses`) with PDF file input and a dynamic-key JSON Schema. Google's
OpenAI-compatible endpoint exposes chat completions, not the Responses API, so
`OPENAI_BASE_URL` pointing at it will not work — and Gemini also returns its own
box coordinates, which need normalization before producing a FormSpec. The native
Gemini adapter is tracked separately in
[Form2Agent #338](https://github.com/Jordy-VL/form2agent/issues/338) and has its
own provider-specific cache.

**Endpoints that accept images but not PDF file input.** Some OpenAI-compatible
servers do not implement `input_file` PDF parts and may accept them while
silently ignoring the content. `predict --rasterize` renders each page to a
PNG with the shared `globalforms.rasterize` module (longest edge 1200 px,
matching the fixtures pipeline) and sends the pages as `input_image` parts on
the same Responses API request. It needs the `raster` extra:

```sh
uv sync --locked --extra gateway --extra raster
python gateway.py predict "$MODEL_ID" ../../fixtures/locker/locker.pdf \
  --rasterize --image-box-space normalized > "$out/locker-raster.json"
```

`--image-box-space` is required with `--rasterize`, because the box convention
is provider-specific and a wrong guess silently misplaces every box:

| Value | Convention |
| --- | --- |
| `normalized` | 0-1000 per axis (Qwen-VL style grounding) |
| `pixels` | absolute top-left raster pixels |
| `points` | already PDF points in the pilot frame |

Remapped boxes must land on the page (small edge overshoot allowed); a
systematic miss raises instead of shipping a silently misplaced FormSpec. The
cache stores the model's raw output, so replay remaps without double-applying.
Pages with nonzero `/Rotate` are rejected, matching the pilot frame. The
`globalforms.rasterize` module is provider-agnostic: `RenderedPage` exposes
exact pixel-to-point and normalized-to-point transforms plus `data_url()`.

### Ground form fields in the model's native detection format

`ground` asks the model, one page per request, for a flat JSON list of
`{"bbox_2d": [x1, y1, x2, y2], "label": ...}` on the 0-1000 per-axis grid that
Qwen-VL-style grounding heads are trained on, then converts the grid corners to
top-left PDF points. Per-page dispatch keeps each request to a single image and
each page caches independently. The output is a JSON list of `{page, label,
bbox}` entries -- the input to the consolidation step, or an artifact to
inspect by hand. Boxes describe the writable input area only; printed labels
stay out of the geometry and belong in the evidence layer of a FormSpec.

```sh
uv sync --locked --extra gateway --extra raster
python gateway.py ground "$MODEL_ID" "$form.pdf" > "$out/grounding.json"
```

### Consolidate grounded regions into a FormSpec

`consolidate` takes a grounding JSON and asks the model only for the semantic
layer: field grouping, types (`text`/`date`/`choice`), option-to-region maps,
sections and evidence references, keyed by the grounded region ids. The boxes
themselves never round-trip through the model -- regions are assembled
deterministically from the grounding file and validated against the pilot-2
schema, so a misplaced or invented coordinate cannot enter a submission. The
cache stores the model's raw semantics; replay re-assembles without
double-applying.

```sh
python gateway.py consolidate "$MODEL_ID" "$out/grounding.json" > "$out/spec.json"
python contract.py validate < "$out/spec.json"
```

When no usable credential is found, the CLI prints this guidance to stderr and exits 1.

```sh
out=../../output/track-a
mkdir -p "$out"
python gateway.py predict "$MODEL_ID" ../../fixtures/locker/locker.pdf > "$out/locker.json"
python contract.py validate < "$out/locker.json"
python score.py "$out/locker.json" ../../fixtures/locker/review.json
```

The cache key includes the endpoint, model, input, schema and prompt. The optional
`cache_dir` argument defaults to `GLOBALFORMS_CACHE_DIR` (exported env or repo `.env`),
else a gitignored `output/gateway/cache` under the repo root. Use a private cache
directory if you export `GLOBALFORMS_CACHE_DIR`. Cached output is revalidated and replay works without credentials.
Identical requests sharing a cache directory are serialized across processes. The client disables automatic retries. A failed or interrupted dispatch leaves a request-specific `.attempt` marker. Inspect the error and confirm whether another request is appropriate before deleting that marker and retrying. A successful cached result can be replayed even if the process stopped before removing its marker.

The Gateway starter uses the shared `pilot-2` FormSpec and PDF-point boxes. The separate native Gemini prototype normalizes its provider's boxes before producing FormSpec and has a provider-specific cache. Both use a per-request lock and an explicit dispatch marker; their cache records are transport-specific.

## Track B — complete a scenario

Give the participant the scenario text and a FormSpec. In **oracle mode**, supply the reference spec. In **recovered mode**, supply the participant's Track A spec and use its field IDs throughout generation. The expected answers are an evaluator input.

With a Gateway model, try the locker fixture from this directory. The cache includes the spec and scenario in its key. A cache miss can incur a provider charge.

```sh
f=../../fixtures/locker
out=../../output/track-b
mkdir -p "$out"
python gateway.py complete "$MODEL_ID" "$f/reference.json" "$f/scenarios/collection.txt" > "$out/oracle.json"
python score_completion.py "$out/oracle.json" "$f/expected/collection.json" "$f/reference.json"

recovered="$f/predictions/receipt.json"  # or the JSON from your Track A run
python gateway.py complete "$MODEL_ID" "$recovered" "$f/scenarios/collection.txt" > "$out/recovered.json"
python score_completion.py "$out/recovered.json" "$f/expected/collection.json" "$f/reference.json" --recovered "$recovered"
```

Track B contract validation checks field IDs, entry shape, nonblank strings, and finite numbers. The scorer evaluates the submission against scenario expectations. It aligns recovered IDs by their answer regions before comparing values or statuses with the scenario key. To try that alignment offline, substitute `"$f/submissions/collection.json"` for `"$out/recovered.json"` in the last command, using the supplied receipt prediction. Its `slot` matches reference field `locker`, and the saved submission scores 2/2.

### Same omission, two outcomes (offline)

From this directory, score the **same submission** twice. Only the expected scenario answers change.

```sh
f=../../fixtures/incident
for case in reviewer-unnamed incident-yes; do
  cat "$f/scenarios/$case.txt"
  python score_completion.py "$f/submissions/reviewer-omitted.json" "$f/expected/$case.json" "$f/reference.json"
done
```

| Scenario | Reviewer key | Value score | Explicit coverage | Complete |
| --- | --- | --- | --- | --- |
| Reviewer unnamed | `{"status":"missing"}` | 5/5 | 4/5 | Pass |
| Reviewer named Sam | `{"value":"Sam"}` | 4/5 | 4/5 | Fail |

The submission contains four explicit entries both times. The evaluator accepts an omitted applicable field when its expected status is missing. When the scenario supplies Sam, leaving that same box blank loses the point. The scorer reports numerator/denominator pairs, plus counts for omitted and unmatched entries.
