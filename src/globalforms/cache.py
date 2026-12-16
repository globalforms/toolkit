"""Publish cache entries atomically on the destination filesystem."""
from pathlib import Path
from tempfile import NamedTemporaryFile


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = NamedTemporaryFile(dir=path.parent, delete=False)
    pending = Path(handle.name)
    try:
        with handle:
            handle.write(data)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
