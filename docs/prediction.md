# Predict a FormSpec in one request

Start in the repository root with Python 3.11+. The prediction extra adds model
clients and PDF rendering. Offline scoring works without it.

## Try it without a model

```sh
uv sync --locked --extra predict
source .venv/bin/activate
globalforms inspect local --config examples/prediction/models.toml
python -m unittest discover -s examples/prediction -v
```

`inspect` resolves settings and looks up bundled pricing without sending a
document. The tests exercise the [Python example](../examples/prediction/predict.py)
and CLI with simulated responses. Neither step needs credentials or a running server.

## Make your first prediction

Start a local Ollama server with the vision model in
[models.toml](../examples/prediction/models.toml), or change the model ID to one you serve.
The commands below assume the environment above is active.

```sh
mkdir -p output
globalforms predict fixtures/locker/locker.pdf --model local \
  --config examples/prediction/models.toml > output/locker.json
python examples/prediction/score.py output/locker.json fixtures/locker/review.json
```

For hosted inference, export the key for **one** route below and substitute its
model argument for `local`. Hosted requests send the entire document to the
service and may incur charges. Use the public locker fixture first.

## Python API

Use `predict` when you only need a JSON-compatible FormSpec.

```python
from pathlib import Path
from globalforms.predict import predict

pdf = Path("fixtures/locker/locker.pdf")
spec = predict(pdf, model="local", config="examples/prediction/models.toml")
print(spec["schemaVersion"], len(spec["fields"]))
```

Use `run` for the same prediction plus measurements. A second identical call can
reuse the first result, even if you supply bytes instead of a path.

```python
from pathlib import Path
from globalforms.predict import run

result = run(
    Path("fixtures/locker/locker.pdf").read_bytes(),
    model="local",
    config="examples/prediction/models.toml",
)
print(result.metrics["cache_hit"], result.metrics["total_seconds"])
print(result.spec["regions"])
```

Both functions take the same arguments. Only the source is positional.

| Python | CLI | Meaning |
| --- | --- | --- |
| `pdf` | positional argument | Path, HTTP(S) URL string or raw PDF bytes (Python only) |
| `model=` | `--model` | Required provider and model ID or configured alias |
| `config=None` | `--config` | TOML path, defaulting to `~/.config/globalforms/config.toml` if present |
| `strategy=Strategy.ONE_SHOT` | `--strategy one-shot` | One request on a miss. Import `Strategy` from `globalforms.predict` |
| `cache_dir=None` | `--cache-dir` | Override the cache root for downloads and predictions |
| `cache=False` | `--no-cache` | Skip prediction reads and writes for this call. Default is enabled |
| `refresh_pdf=True` | `--refresh-pdf` | Download a URL again. Default is off. Invalid for local inputs |

The [runnable example](../examples/prediction/predict.py) uses `run` on the locker
fixture. It writes the spec to stdout and metrics to stderr. Its optional
`--fresh` switch passes `cache=False`. Python calls do not create CLI run folders.

```sh
python examples/prediction/predict.py local --config examples/prediction/models.toml
```

## Choose a provider

These IDs illustrate routing and defaults. Check model availability and media
support with your provider. The toolkit does not query a model catalog.
Use any model argument below with `predict`, `run`, the script or the CLI.

| Model argument | Credential | Input | Coordinates | Output |
| --- | --- | --- | --- | --- |
| `google:gemini-3.5-flash-lite` | `GOOGLE_API_KEY` | PDF | `box_2d` | schema |
| `openai:gpt-4.1` | `OPENAI_API_KEY` | PDF | `points` | prompt |
| `anthropic:claude-sonnet-4-6` | `ANTHROPIC_API_KEY` | PNG | `pixels` | prompt |
| `vercel:google/gemini-3.5-flash-lite` | `AI_GATEWAY_API_KEY` | PDF | `box_2d` | prompt |
| `vercel:anthropic/claude-sonnet-4-6` | `AI_GATEWAY_API_KEY` | PNG | `pixels` | prompt |
| `ollama:qwen3-vl:8b` | None by default | PNG | `normalized` | prompt |

For example, with `GOOGLE_API_KEY` already exported, choose one of these calls
to compare the original PDF with a PNG configuration. Running both makes two
billable requests on a cold cache.

```sh
python examples/prediction/predict.py google:gemini-3.5-flash-lite
python examples/prediction/predict.py gemini_png --config examples/prediction/models.toml
```

Direct Google requests use native JSON Schema by default. Other routes put the
schema in the prompt because FormSpec has dynamic keys. A bare `creator/model`
or `gateway:creator/model` selects [Vercel Gateway](https://vercel.com/docs/ai-gateway/authentication-and-byok).
Use the explicit `vercel:` prefix for clarity.

## How a request works

1. Resolve the provider and read the PDF. Hash its bytes and check each page's dimensions and rotation.
2. Keep the original PDF or render a labeled PNG for each page. Build the prompt and schema for the selected coordinates.
3. Look up the prediction under a per-request lock when caching is enabled. On a miss, send a single Pydantic AI direct request. There is no client retry or automatic switch to another endpoint.
4. Decode model coordinates into PDF points. Validate the FormSpec, page references and box bounds before caching. Cached results already use points and undergo the same validation without a second conversion.
5. Return the spec and, for `run`, the metrics. The CLI also writes a run record.

## Predict from a URL

Pass an HTTP(S) URL as a string to `predict`, `run` or the CLI. Quote URLs
in the shell. The toolkit downloads the file locally and sends the prepared
document to the chosen model. The model never needs access to the URL.

```sh
uv run --locked --extra predict globalforms predict "$PDF_URL" \
  --model local --config examples/prediction/models.toml
```

Downloads are limited to 100 MiB. The default cache is the checkout’s
gitignored `output/cache/`, even when running from a subdirectory. Override it
with `--cache-dir` or Python’s `cache_dir`, then `GLOBALFORMS_CACHE_DIR` in the
environment or the checkout’s `.env`, in that order. Installed wheels fall back
to the platform’s per-user GlobalForms cache.

Each `pdfs/<content-sha256>/` contains the exact bytes in `source.pdf` and a
`manifest.json` with the hash, size and source names. The filename comes from
Content-Disposition or the URL. Identical files from different locations share
one entry with multiple sources. URLs omit credentials, query strings and
fragments. Paths and filenames may still be sensitive.

A hash of the URL points to the content hash. Subsequent runs verify the bytes
and reuse them without contacting the source. Use `--refresh-pdf` or
`refresh_pdf=True` to check a changed URL. Identical bytes can still reuse a
cached prediction. The downloaded PDF remains cached even if inference fails.

## Local quick start

Start a vision model that accepts multiple images, then use its exact served
ID, including any tag. For example, with oMLX running on port 8000:

```sh
uv run --locked --extra predict globalforms predict fixtures/locker/locker.pdf \
  --model omlx:Qwen4-35B-A3B-oQ8e-mtp
```

| Prefix | Default base URL |
| --- | --- |
| `omlx:` | `http://127.0.0.1:8000/v1` |
| `ollama:` | `http://127.0.0.1:11434/v1` |
| `sglang:` | `http://127.0.0.1:30000/v1` |
| `vllm:` | `http://127.0.0.1:8000/v1` |

Local defaults use Chat Completions, no credentials, and a schema in the
prompt. These are deployment assumptions. Check
that the server and model support the required images, context and output size.
Both oMLX and vLLM default to port 8000, so configure distinct URLs if running both.

## Configure a deployment once

Use `~/.config/globalforms/config.toml` or pass `--config path/to/config.toml`
to either command. Use only a trusted config because it controls where documents
and credentials go. For a password-protected oMLX server, export its key as
`OMLX_API_KEY` and use the following configuration. Omit `api_key_env` for an
unauthenticated server.

```toml
[providers.omlx]
base_url = "http://127.0.0.1:8000/v1"
api_key_env = "OMLX_API_KEY"

[models.omlx_qwen]
provider = "omlx"
model = "Qwen4-35B-A3B-oQ8e-mtp"
profile = "qwen4-vl"

[models.ollama_qwen]
provider = "ollama"
model = "qwen4:35b-a3b"
coordinates = "bbox_2d"
read_timeout_seconds = 900
```

Now use `--model omlx_qwen` or `--model ollama_qwen`. Provider settings can be
overridden per alias. The qwen4-vl profile requests normalized image coordinates
and puts the schema in the prompt. It does not calibrate the model.

- `read_timeout_seconds` controls how long to wait between response reads (default 600). A slow local model can exceed this before sending its first byte. Changing the timeout alone preserves cache hits.
- `protocol` accepts `chat` or `responses`. This setting applies to custom endpoints.
- `input` accepts `image` or `pdf`. Rasterization uses a 1200 px longest edge and requires unrotated pages.
- `output` accepts `schema` or `prompt`. If the endpoint rejects dynamic JSON keys, use prompt mode. Every result passes the same local FormSpec validation.

The sample file also defines a custom Responses endpoint. Check it offline with
`globalforms inspect lab:served-id --config examples/prediction/models.toml`.
Replace `served-id` with the server's model name before prediction.

## Model coordinates and the submission contract

`globalforms inspect` shows the selected `coordinates` setting. Both regions and
evidence use the same format, with one-based pages and a top-left origin.

| Setting | Model output | Input |
| --- | --- | --- |
| `box_2d` | `box_2d: [ymin, xmin, ymax, xmax]` | PDF or images. Default for `google/gemini-*` and `gemini-*` |
| `bbox_2d` | `bbox_2d: [xmin, ymin, xmax, ymax]` | PDF or images. Opt in for Qwen4 |
| `points` | `bbox: [x, y, width, height]` in PDF points | Default for other PDF models. Also available for images |
| `normalized` | `bbox: [x, y, width, height]` on a 0–1000 grid | Default for other image models |
| `pixels` | `bbox: [x, y, width, height]` in supplied image pixels | Images only |

Both corner formats use 0–1000 independently on each axis. The client checks
the page number, coordinate range and corner order. It reads the unrotated
CropBox for each page, so mixed page sizes work. All input modes reject pages with nonzero rotation.

For example, on a 600 × 800 point page, the same rectangle spans x = 150–450
and y = 80–240. The model might report any of these equivalent boxes.

```text
box_2d       [100, 250, 300, 750]   y first, opposite corners
bbox_2d      [250, 100, 750, 300]   x first, opposite corners
normalized   [250, 100, 500, 200]   x, y, width, height
points       [150,  80, 300, 160]   saved in the FormSpec
```

To test Qwen4 corner boxes, add `coordinates = "bbox_2d"` to the
`[models.omlx_qwen]` alias above. To override Gemini’s default, set
`coordinates = "points"` for a PDF alias or `"normalized"` for an image alias.

Python supplies the current pilot version. The model-facing schema omits
`schemaVersion`, and a model-supplied version cannot override it. The saved
and returned FormSpec still requires `schemaVersion` and uses PDF-point
`bbox: [x, y, width, height]` for every anchor. The offline submission
validator and scorer continue to use that public contract.

## CLI artifacts and benchmarking

To measure a fresh request, bypass the prediction cache. This command uses
the sample local alias and writes a new folder under `output/bench/`.

```sh
mkdir -p output
globalforms predict fixtures/locker/locker.pdf --model local \
  --config examples/prediction/models.toml --no-cache --metrics json \
  --output-dir output/bench > output/prediction.json 2> output/metrics.json
```

Check the exit status before parsing stderr. On success stdout contains only
the FormSpec. Stderr defaults to a readable summary. Use `--metrics json` for
a JSON object or `--metrics off` to hide the summary. In JSON mode, Python
warnings appear as category names in the optional `warnings` array. Use readable
mode to see full warning text. Neither option disables files.
Redirection creates an additional copy and can truncate an existing file.

A checkout using the default paths and caching enabled accumulates these files
(lock files omitted). The `pdfs/` subtree is only for URL downloads.

```text
output/
  cache/
    <request-hash>.json
    pdfs/
      urls/<url-hash>
      <pdf-sha256>/
        source.pdf
        manifest.json
  runs/
    <UTC-timestamp>-<model>-<unique-id>/
      prediction.json
      metrics.json
      run.log
```

Every CLI prediction gets a new directory, including cache hits. Installed
wheels use the per-user GlobalForms data directory under `runs/`. The
`run_dir` metric identifies the exact directory. Files are plaintext.

| File | Contents |
| --- | --- |
| `prediction.json` | Validated pilot-2 FormSpec, identical in content to stdout. Absent on failure |
| `metrics.json` | Status, model, input, timings and available usage, or partial metrics and an error category on failure |
| `run.log` | Human-readable summary, such as `Prediction failed (ValueError) after 0.02 s` |

For example, these selected fields describe a successful replay of a local file.

```json
{
  "status": "completed",
  "pdf_cache_hit": null,
  "cache_hit": true,
  "request_seconds": null,
  "estimated_usd": null
}
```

`pdf_cache_hit` is true for a reused download, false for a new download and
null for local inputs. `cache_hit` tracks prediction reuse independently.
The prediction key covers the PDF hash, prepared content, prompt and schema,
provider, model, settings except read timeout, and contract and Pydantic AI versions.
Use a new cache directory when replacing weights behind an unchanged model ID.

For comparisons, record the toolkit revision, model revision, resolved
`inspect` output and `pdf_sha256`. Keep cold starts separate. Compare median
and p95 over repeated uncached calls on the same documents. Each live attempt
can incur charges, including failed generations.

- `request_seconds` measures wall time through receipt of the full response, including network and queue time. `total_seconds` also includes model resolution, document preparation, validation and cache work.
- `estimated_usd` uses reported usage and bundled genai-prices data for direct hosted providers. Missing rates or usage, Vercel and local inference yield null. Verify charges with the provider. Rates, caching and account discounts can affect the bill.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Missing key or unexpected endpoint | Run `globalforms inspect MODEL` with the same config. Export the named key in your shell |
| Could not read PDF or rotated page | Check the file opens and has unrotated pages. For URLs, refresh a stale download |
| Unknown page or box outside page | Verify the coordinate order and units. Try a separate cache directory if an old prediction fails validation |
| Schema rejected | Set `output = "prompt"` for models that reject dynamic object keys |
| Timeout or incomplete generation | Check the logged status, server context and output limits before retrying. Increase the read timeout for slow responses |
| Reserved strategy | Use `one-shot`. Both `per-page` and `multi-step` stop before dispatch |
