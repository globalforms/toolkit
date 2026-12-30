# Track A and Track B prediction examples

From the repository root, run `uv sync --locked --extra predict` with Python 3.11+
and activate the environment. Run these examples from `examples/prediction`.
See the [prediction guide](../../docs/prediction.md) for model identifiers and credentials.
Run the offline tests for both tracks with `python -m unittest discover -v`.
They use bundled fixtures and simulated responses.

## Use the Python prediction API

[The script](predict.py) calls `run` on the locker PDF. Inspect the
[example aliases](models.toml) offline first. For the second command, start
Ollama and set the served model ID in `models.toml`.

```sh
globalforms inspect local --config models.toml
python predict.py local --config models.toml
```

The script prints metrics to stderr. Pass `--fresh` to skip prediction caching.
Use the [CLI](../../docs/prediction.md#cli-artifacts-and-benchmarking) for persistent run folders.

## Candidate checks for Track A (pilot-2)

These checks use public guidance and a practice form. They work without API credentials.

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

Set `MODEL_ID` to a configured model, for example `google:gemini-4-neon` with
`GOOGLE_API_KEY` exported. Hosted requests may incur charges.

```sh
out=../../output/track-a
mkdir -p "$out"
globalforms predict ../../fixtures/locker/locker.pdf --model "$MODEL_ID" --cache-dir "$out/cache" > "$out/locker.json"
python contract.py validate < "$out/locker.json"
python score.py "$out/locker.json" ../../fixtures/locker/review.json
```

## Track B — complete a scenario

Give the participant the scenario text and a FormSpec. In **oracle mode**, supply the reference spec. In **recovered mode**, supply the participant's Track A spec and use its field IDs throughout generation. The expected answers are an evaluator input.

With the same MODEL_ID, try the locker fixture from this directory. The cache includes the spec and scenario in its key. A cache miss can incur a provider charge.

```sh
f=../../fixtures/locker
out=../../output/track-b
mkdir -p "$out"
python complete.py "$MODEL_ID" "$f/reference.json" "$f/scenarios/collection.txt" "$out/cache" > "$out/oracle.json"
python score_completion.py "$out/oracle.json" "$f/expected/collection.json" "$f/reference.json"

recovered="$f/predictions/receipt.json"  # or the JSON from your Track A run
python complete.py "$MODEL_ID" "$recovered" "$f/scenarios/collection.txt" "$out/cache" > "$out/recovered.json"
python score_completion.py "$out/recovered.json" "$f/expected/collection.json" "$f/reference.json" --recovered "$recovered"
```

A failed or interrupted Track B dispatch leaves a request-specific `.attempt` marker. Check the provider logs before deleting that marker and retrying. Keep caches private.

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
