"""Generate and cache one raw DocLang document per PDF page."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from filelock import FileLock

from globalforms.rasterize import pdf_page_sizes, render_pdf
from globalforms.cache import atomic_write
from globalforms.paths import cache_root
from globalforms.sources import read_source
from .viewer import export_viewer

MODEL = "ibm-granite/granite-docling-v2-2b"
DPI = 144
PROMPT = "<doclang>"
MAX_TOKENS = 16384
EXPORTS = ("document.dclg", "document.dclx")


def _load_generator():
    try:
        from mlx_vlm import generate, load
        from mlx_vlm.prompt_utils import apply_chat_template
    except ImportError as exc:
        raise RuntimeError(
            "DocLang generation requires Apple silicon and the doclang extra. "
            "Use uv run --python 3.12 --extra doclang globalforms doclang PDF"
        ) from exc

    model, processor = load(MODEL)
    prompt = apply_chat_template(processor, model.config, PROMPT, num_images=1)

    def convert(image):
        return generate(model, processor, prompt, image=[str(image)], max_tokens=MAX_TOKENS,
                        temperature=0.0, verbose=False).text

    return convert


def _valid(manifest, settings, filenames):
    try:
        info = json.loads(manifest.read_bytes())
        if not isinstance(info, dict) or info.get("settings") != settings:
            return False
        return info.get("pages") == [
            {"file": name, "sha256": sha256((manifest.parent / name).read_bytes()).hexdigest()}
            for name in filenames
        ]
    except (FileNotFoundError, ValueError):
        return False


def _checksum(path):
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generate_doclang(pdf: str | Path | bytes, *, cache_dir=None, refresh_pdf=False) -> Path:
    """Return the manifest path, loading MLX only on a cache miss."""
    root = cache_root(cache_dir)
    data, _ = read_source(pdf, root, refresh_pdf)
    digest = sha256(data).hexdigest()
    settings = dict(pdf_sha256=digest, model=MODEL, backend="mlx-vlm", dpi=DPI,
                    prompt=PROMPT, max_tokens=MAX_TOKENS, temperature=0.0, version=1)
    key = sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()
    folder = root / "doclang" / digest / key
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    manifest = folder / "manifest.json"
    filenames = [f"page-{n:04}.doclang" for n, _ in enumerate(pdf_page_sizes(data), 1)]
    if not filenames:
        raise ValueError("PDF has no pages")
    with FileLock(str(manifest) + ".lock"):
        if _valid(manifest, settings, filenames):
            info = json.loads(manifest.read_bytes())
            exports = info.get("exports")
            if isinstance(exports, dict) and all(
                (folder / name).is_file() and _checksum(folder / name) == exports.get(name)
                for name in EXPORTS
            ):
                return manifest
            pages = info["pages"]
        else:
            pages = _generate_pages(data, folder, filenames, manifest)
        export_viewer(folder, filenames, data, dpi=DPI)
        exports = {name: _checksum(folder / name) for name in EXPORTS}
        info = {"settings": settings, "pages": pages, "exports": exports}
        atomic_write(manifest, (json.dumps(info, indent=2) + "\n").encode())
        return manifest


def _generate_pages(data, folder, filenames, manifest):
    convert = _load_generator()
    manifest.unlink(missing_ok=True)
    pages = []
    with TemporaryDirectory() as temp:
        image = Path(temp) / "page.png"
        for number, name in enumerate(filenames, 1):
            page, = render_pdf(data, dpi=DPI, pages=[number])
            image.write_bytes(page.png)
            text = convert(image)
            if not text.strip().startswith(PROMPT) or not text.strip().endswith("</doclang>"):
                raise ValueError(f"Incomplete DocLang output on page {number}")
            content = text.encode("utf-8")
            atomic_write(folder / name, content)
            pages.append({"file": name, "sha256": sha256(content).hexdigest()})
    return pages
