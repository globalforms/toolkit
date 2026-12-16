# Predict a FormSpec in one request

Install from the repository root with `uv sync --locked --extra predict`. The
evaluation package works without this extra. Each live run sends the whole
document to one endpoint. Use a public fixture first.

## Hosted quick start

1. Open [Vercel AI Gateway API Keys](https://vercel.com/docs/ai-gateway/authentication-and-byok), choose your team and create a key.
2. Export it as `AI_GATEWAY_API_KEY` in the shell running the toolkit. Keep the key out of your repository. No provider keys or Vercel CLI are required.
3. Pick a [model](https://vercel.com/ai-gateway/models) and inspect its capabilities and pricing. A hosted run sends the document to Gateway and may incur charges.

```sh
export AI_GATEWAY_API_KEY='replace-with-your-key'
uv run --locked --extra predict globalforms inspect google/gemini-4-neon
mkdir -p output
uv run --locked --extra predict globalforms predict fixtures/locker/locker.pdf \
  --model google/gemini-4-neon > output/spec.json
uv run --locked python examples/vercel-gateway/score.py output/spec.json fixtures/locker/review.json
```

A bare `creator/model` selects Gateway, as does `gateway:creator/model`.
The [public catalog](https://ai-gateway.vercel.sh/v1/models) determines which
input to send. Models advertising PDF support receive the original bytes as a
base64 PDF through Responses. Image-only vision models receive one PNG per page.
Text-only models are rejected. The catalog describes advertised capabilities.
Check output against the document, especially when switching providers.

Another PDF-capable option is `google/gemini-3.8-flash`. When the
selected input is `pdf`, the toolkit sends the original PDF inline as a
base64 `input_file` through Gateway. It does not create a reusable Google
Files API upload or add widget hints. For Gemini, the toolkit reads each
page’s dimensions locally and sends the original file without rendering it.
It converts normalized coordinates to PDF points after generation.

## Predict from a URL

Pass an HTTP(S) URL as a string to `predict`, `run` or the CLI. Quote URLs
in the shell. The toolkit downloads the file locally and sends the prepared
document to the chosen model. The model never needs access to the URL.

```sh
uv run --locked --extra predict globalforms predict "$PDF_URL" \
  --model local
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
prompt. They skip Gateway entirely. These are deployment assumptions. Check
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

[models.local]
provider = "omlx"
model = "Qwen4-35B-A3B-oQ8e-mtp"
profile = "qwen4-vl"

[models.ollama_qwen]
provider = "ollama"
model = "qwen4:35b-a3b"
coordinates = "bbox_2d"
read_timeout_seconds = 900

[providers.lab]
base_url = "http://127.0.0.1:9000/v1"
protocol = "responses"
input = "pdf"
output = "schema"
```

Now use `--model local` or `--model lab:served-id`. Provider settings can be
overridden per alias. The qwen4-vl profile requests normalized image coordinates
and puts the schema in the prompt. It does not calibrate the model.

- `read_timeout_seconds` controls how long to wait between response reads (default 600). A slow local model can exceed this before sending its first byte. Changing the timeout alone preserves cache hits.
- `protocol` accepts `chat` or `responses`. This client sends PDFs only with Responses.
- `input` accepts `image` or `pdf`. Rasterization uses a 1200 px longest edge and requires unrotated pages.
- `output` accepts `schema` or `prompt`. Gateway selects schema mode when advertised. If the endpoint rejects dynamic JSON keys, use prompt mode. Every result passes the same local FormSpec validation.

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
CropBox for each page, so mixed page sizes work. Rotated PDFs are rejected
for corner conversion and image input.

To test Qwen4 corner boxes, add `coordinates = "bbox_2d"` to the
`[models.local]` alias above. To override Gemini’s default, set
`coordinates = "points"` for a PDF alias or `"normalized"` for an image alias.

Python supplies the current pilot version. The model-facing schema omits
`schemaVersion`, and a model-supplied version cannot override it. The saved
and returned FormSpec still requires `schemaVersion` and uses PDF-point
`bbox: [x, y, width, height]` for every anchor. The offline submission
validator and scorer continue to use that public contract.

## CLI run records

Each `globalforms predict` invocation creates a separate directory, including
cache hits. For example:

```text
output/runs/20261216T122851Z-google-gemini-4-neon-gh_xiev4/
  prediction.json
  metrics.json
  run.log
```

The readable summary includes the folder path. Use `--output-dir` to change the
parent directory. Installed wheels default to the per-user GlobalForms data
directory under `runs/`. Files are plaintext. A failed prediction records
available metrics and an error category without saving an invalid prediction.
Shell redirection still works. Python callers receive the result directly and
do not create run directories.

## Python, timing and cost

```python
from globalforms.predict import predict, run

# Choose one of these calls. Identical requests can reuse cached results.
spec = predict("form.pdf", model="local")
result = run("form.pdf", model="google/gemini-4-neon")
print(result.metrics)
spec = result.spec
```

The CLI writes only the FormSpec to stdout. On success it automatically shows
a readable summary on stderr, including the PDF hash, request time, tokens
and estimated cost when available. Choose `--metrics json` for scripts or
`--metrics off` to hide the summary. In JSON, `pdf_cache_hit` describes the
download (null for local inputs) and `cache_hit` describes prediction replay.
`inspect` shows settings and published pricing without generating a prediction.
For local models it reads configuration only.

- `request_seconds` measures wall time through receipt of the full response, including network and queue time. `total_seconds` also includes model resolution, document preparation, validation and cache work. For a latency comparison use the same documents, separate cold starts and report median and p95 over repeated uncached runs.
- `estimated_usd` multiplies reported token counts by the catalog's base input and output rates per token. Missing rates or usage produce null. Tiers, caching, routing and additional fees can change the charge. Check [Gateway usage and request logs](https://vercel.com/academy/ai-gateway/see-your-spend) for billed cost and server latency. Self-hosted hardware costs are outside this estimate.
- Prediction caching is enabled by default. Use `--no-cache` or `cache=False` to bypass prediction reads and writes while reusing downloaded PDFs. Successful specs are stored in plaintext. Cache hits skip generation and have null request time and cost. Gateway still checks its public catalog. Use a new directory when replacing weights behind the same model ID.
- No automatic retries or provider fallback. A failed generation can still incur charges. Check the log before rerunning. The default strategy is `one-shot`. The reserved `per-page` and `multi-step` names stop before any request.
