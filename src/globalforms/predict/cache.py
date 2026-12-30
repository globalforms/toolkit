"""Per-request locking shared by both prediction tracks."""
from contextlib import contextmanager
import hashlib
from importlib.metadata import version
import json

from filelock import FileLock

# Keep existing pilot scripts working after moving PDF writes to the shared cache.
from ..cache import atomic_write as atomic_write
from .documents import VERSION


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
