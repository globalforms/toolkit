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
