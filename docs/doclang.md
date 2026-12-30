# Generate DocLang locally

On Apple silicon, run [Granite Docling v2](https://huggingface.co/ibm-granite/granite-docling-v2-2b#🍎-mlx)
independently of FormSpec prediction. The first run downloads the model from
Hugging Face. MLX-VLM processes each page locally at 144 DPI.

```sh
uv run --locked --python 3.12 --extra doclang globalforms doclang fixtures/locker/locker.pdf
```

The command prints the path to `manifest.json`. Open either sibling file in
[DocLang Viewer](https://doclang.ai/viewer/).

- `document.dclx` includes the markup and numbered PNGs for page overlays.
  It contains visible page content and omits the original PDF.
- `document.dclg` contains the same XML with page breaks, without images.

Rerun the same command to rebuild missing exports from cached pages without
model inference. Existing caches also work with just the `pdf` extra on Python 3.11+.

In Python,
`globalforms.doclang.generate_doclang(pdf)` returns that path.
HTTP(S) URLs reuse the [shared PDF cache](prediction.md#predict-from-a-url). Use `--refresh-pdf` to recheck a URL.
Identical bytes from a path or URL share the same result.

Under `output/cache/doclang/<pdf-sha256>/<settings-hash>/`, the manifest
records the model, generation settings and an ordered list of page files
(`page-0001.doclang`, etc.) with SHA-256 checksums. Keep this directory private.
Use `--cache-dir` to override the cache root. A complete hit skips model loading.
Delete the result directory to regenerate after a model update under the same ID.

## Translate a blank form

Use Python 3.11+ and the optional `translate` extra. This installs the prediction
clients. Translation from an existing export works without MLX or the original
PDF. For example, with Gemma running locally in Ollama, save this as `local.toml`.

```toml
[models.local]
provider = "ollama"
model = "gemma4:12b"
output = "schema"
```

```sh
uv run --locked --extra translate globalforms translate document.dclx \
  --from es --to en --model local --config local.toml
```

Omit `--from` for model detection. Use the same [provider settings](prediction.md)
as prediction. Prefer schema output on endpoints that support it. Hosted models
receive extracted text, including any personal data present, and may incur costs.
Use blank forms and keep caches and outputs private.

Pass a DocLang cache directory or its `manifest.json` to use the checksummed
`document.dclx` export. The command prints the translated package path in a
new run folder under `output/runs` (change the parent with `--output-dir`).
Open the package in [DocLang Viewer](https://doclang.ai/viewer/) to compare
translated content against the original page images. All coordinates and image
content stay unchanged. No translated PDF is generated. A sibling `.dclg` holds
the translated XML. Standalone `.dclg` input produces XML only, since there
are no page images to package.

Review the original and translated segments in `translations.json`, especially
for extraction errors, mixed languages and text split across inline markup.
Each page is processed in batches. The model must return exactly one nonempty
translation per requested ID. Pure numbers, standalone URLs and email addresses,
picture subtrees, markers and attributes are left alone. Review names and codes
in running text manually. Valid responses are cached by request and deployment
under `translate/` in the shared cache. Rerun after interruption to reuse them.
Use `--cache-dir` to change the cache root or `--no-cache` to bypass reads and writes.
