"""Resolve a PDF without exposing URLs or provider credentials to other endpoints."""
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urldefrag

from filelock import FileLock
import httpx

from globalforms.source_pdf import cached_pdf_path, pdf_cache_root

MAX_DOWNLOAD = 100 * 1024 * 1024


def _publish(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = NamedTemporaryFile(dir=path.parent, delete=False)
    pending = Path(handle.name)
    try:
        with handle:
            handle.write(data)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def _download(url):
    data = bytearray()
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=30) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                if len(data) + len(chunk) > MAX_DOWNLOAD:
                    raise ValueError("PDF download exceeds 100 MiB")
                data.extend(chunk)
    except httpx.HTTPStatusError as exc:
        raise ValueError(f"PDF download failed (HTTP {exc.response.status_code})") from None
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise ValueError(f"PDF download failed ({type(exc).__name__})") from None
    if b"%PDF-" not in data[:1024]:
        raise ValueError("Downloaded file has no PDF header")
    return bytes(data)


def read_source(source, cache_dir, refresh):
    if not isinstance(source, str) or not source.lower().startswith(("http://", "https://")):
        if refresh:
            raise ValueError("Refreshing requires an HTTP(S) URL")
        return (source if isinstance(source, bytes) else Path(source).read_bytes()), None

    url = urldefrag(source).url
    index = pdf_cache_root(cache_dir) / "urls" / sha256(url.encode()).hexdigest()
    index.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with FileLock(str(index) + ".lock"):
        if index.exists() and not refresh:
            digest = index.read_text(encoding="ascii")
            path = cached_pdf_path(digest, cache_dir)
            if path.exists():
                data = path.read_bytes()
                if sha256(data).hexdigest() != digest:
                    raise ValueError("PDF cache hash mismatch. Use --refresh-pdf to download again.")
                return data, True
        data = _download(url)
        digest = sha256(data).hexdigest()
        path = cached_pdf_path(digest, cache_dir)
        if not path.exists() or sha256(path.read_bytes()).hexdigest() != digest:
            _publish(path, data)
        _publish(index, digest.encode("ascii"))
        return data, False
