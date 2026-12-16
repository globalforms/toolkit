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
Files API upload or add widget hints. The model must return PDF-point boxes.

## Predict from a URL

Pass an HTTP(S) URL as a string to `predict`, `run` or the CLI. Quote URLs
in the shell. The toolkit downloads the file locally and sends the prepared
document to the chosen model. The model never needs access to the URL.

```sh
uv run --locked --extra predict globalforms predict "$PDF_URL" \
  --model local --cache-dir output/predict-cache > output/spec.json
```

Downloads are limited to 100 MiB and stored in plaintext under
`pdfs/<content-sha256>/source.pdf`. The cache root defaults to the platform's
GlobalForms cache. Set `GLOBALFORMS_CACHE_DIR` or pass `--cache-dir` to override
it. Explicit cache directories also enable prediction caching.

A hash of the URL points to the content hash. Subsequent runs verify the bytes
and reuse them without contacting the source. Use `--refresh-pdf` or
`refresh_pdf=True` to check a changed URL. Identical bytes can still reuse a
cached prediction. The downloaded PDF remains cached even if inference fails.

## Local quick start

Start a vision model that accepts multiple images, then use its exact served
ID, including any tag. For example, with oMLX running on port 8000:

```sh
uv run --locked --extra predict globalforms predict fixtures/locker/locker.pdf \
  --model omlx:Qwen4-35B-A3B-oQ8e-mtp > locker.json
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

[providers.lab]
base_url = "http://127.0.0.1:9000/v1"
protocol = "responses"
input = "pdf"
output = "schema"
```

Now use `--model local` or `--model lab:served-id`. Provider settings can be
overridden per alias. The qwen4-vl profile requests normalized image coordinates
and puts the schema in the prompt. It does not calibrate the model.

- `protocol` accepts `chat` or `responses`. This client sends PDFs only with Responses.
- `input` accepts `image` or `pdf`. Rasterization uses a 1200 px longest edge and requires unrotated pages.
- `coordinates` accepts `normalized` (0–1000 on each axis), `pixels` or `points` for images. PDF requests always ask for points. All use top-left x, y, width, height. Both answer and evidence boxes are returned in PDF points.
- `output` accepts `schema` or `prompt`. Gateway selects schema mode when advertised. If the endpoint rejects dynamic JSON keys, use prompt mode. Every result passes the same local FormSpec validation.

## Python, timing and cost

```python
from globalforms.predict import predict, run

# Choose one of these calls. Each generates a prediction.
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
- Prediction caching is opt-in with `--cache-dir output/predict-cache` or `cache_dir=...`. Successful specs are stored in plaintext. Cache hits skip generation and have null request time and cost. Gateway still checks its public catalog. Use a new directory when replacing weights behind the same model ID.
- No automatic retries or provider fallback. A failed generation can still incur charges. Check the log before rerunning. The default strategy is `one-shot`. The reserved `per-page` and `multi-step` names stop before any request.
