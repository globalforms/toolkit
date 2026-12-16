"""Resolve a PDF without exposing URLs or provider credentials to other endpoints."""
from email.message import Message
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urldefrag, urlsplit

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
    headers = Message()
    headers["Content-Disposition"] = response.headers.get("content-disposition", "")
    filename = headers.get_filename() or unquote(response.url.path.split("/")[-1])
    return bytes(data), filename


def _record_source(path, url, filename, size):
    parts = urlsplit(url)
    clean = parts._replace(netloc=parts.netloc.rsplit("@", 1)[-1], query="", fragment="")
    name = filename or unquote(parts.path.split("/")[-1]) or "source.pdf"
    entry = {"url": clean.geturl(), "original_filename": name.replace("\\", "/").split("/")[-1]}
    manifest = path.with_name("manifest.json")
    with FileLock(str(manifest) + ".lock"):
        info = {"sha256": path.parent.name, "size_bytes": size, "sources": []}
        if manifest.exists():
            info = json.loads(manifest.read_bytes())
        if entry not in info["sources"]:
            info["sources"].append(entry)
            _publish(manifest, (json.dumps(info, indent=2) + "\n").encode())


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
                if not path.with_name("manifest.json").exists():
                    _record_source(path, url, None, len(data))
                return data, True
        data, filename = _download(url)
        digest = sha256(data).hexdigest()
        path = cached_pdf_path(digest, cache_dir)
        if not path.exists() or sha256(path.read_bytes()).hexdigest() != digest:
            _publish(path, data)
        _record_source(path, url, filename, len(data))
        _publish(index, digest.encode("ascii"))
        return data, False
