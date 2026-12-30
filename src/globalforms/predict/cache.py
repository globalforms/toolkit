"""Atomic writes and per-request locking shared by both prediction tracks."""
from contextlib import contextmanager
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from filelock import FileLock

from .documents import VERSION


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


@contextmanager
def locked_result(cache_dir, deployment, request, *, source_hash=None):
    """Keep the lock from cache lookup through publication."""
    contract = deployment.settings.model_dump(mode="json", exclude={"read_timeout_seconds"})
    identity = [VERSION, version("pydantic-ai-slim"), deployment.provider, deployment.model,
                contract, source_hash, request.fingerprint()]
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    path = cache_dir / (key + ".json")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with FileLock(str(path) + ".lock"):
        yield path
