"""One-shot execution. A prediction never retries or switches endpoints."""
from dataclasses import dataclass
from importlib.metadata import version
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from filelock import FileLock

from .documents import VERSION, normalize, prepare, validate_spec
from .providers import resolve
from .paths import cache_root
from .strategies import check
from .sources import read_source
from .transport import dispatch


@dataclass
class Prediction:
    spec: dict
    metrics: dict


def cached_result(cache_dir, deployment, request, generate, validate, metrics, *, source_hash=None,
                  guard_attempt=False):
    """Serialize identical requests and only publish a validated result."""
    contract = deployment.settings.model_dump(mode="json", exclude={"read_timeout_seconds"})
    identity = [VERSION, version("pydantic-ai-slim"), deployment.provider, deployment.model,
                contract, source_hash, request.fingerprint()]
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    path = cache_dir / (key + ".json")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with FileLock(str(path) + ".lock"):
        if path.exists():
            result = validate(json.loads(path.read_bytes()))
            metrics["cache_hit"] = True
            return result
        attempt = path.with_suffix(".attempt")
        if guard_attempt:
            if attempt.exists():
                raise RuntimeError(f"Previous dispatch has no usable result. Inspect {attempt} before retrying.")
            deployment.api_key()
            attempt.touch(mode=0o600, exist_ok=False)
        result = generate()
        handle = NamedTemporaryFile("w", dir=path.parent, delete=False)
        temp = Path(handle.name)
        try:
            with handle:
                json.dump(result, handle, allow_nan=False)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        if guard_attempt:
            attempt.unlink()
        return result


def run(pdf: str | Path | bytes, *, model: str, config=None, strategy="one-shot",
        cache_dir=None, refresh_pdf=False, cache=True, _metrics=None) -> Prediction:
    """Return a validated FormSpec and measurements for this invocation."""
    check(strategy)
    start = perf_counter()
    cache_dir = cache_root(cache_dir)
    deployment = resolve(model, config)
    settings = deployment.settings
    data, pdf_hit = read_source(pdf, cache_dir, refresh_pdf)
    request, frames = prepare(data, deployment)
    metrics = {} if _metrics is None else _metrics
    backend = version("pydantic-ai-slim")
    metrics.update(pydantic_ai_version=backend, pdf_sha256=hashlib.sha256(data).hexdigest(), pdf_cache_hit=pdf_hit,
                   provider=deployment.provider, model=deployment.model, protocol=settings.protocol,
                   input=settings.input, coordinates=settings.coordinates, schema_version=VERSION,
                   cache_hit=False, request_seconds=None, estimated_usd=None)

    def generate():
        return normalize(dispatch(deployment, request, metrics), frames, settings.coordinates)

    if not cache:
        spec = generate()
    else:
        # Include the source PDF because identical rasters may have different physical dimensions.
        spec = cached_result(cache_dir, deployment, request, generate, validate_spec, metrics,
                             source_hash=metrics["pdf_sha256"])
    metrics["total_seconds"] = perf_counter() - start
    return Prediction(spec, metrics)


def predict(pdf: str | Path | bytes, *, model: str, config=None, strategy="one-shot",
            cache_dir=None, refresh_pdf=False, cache=True) -> dict:
    """Return the pilot-2 FormSpec as a JSON-compatible dictionary."""
    return run(pdf, model=model, config=config, strategy=strategy, cache_dir=cache_dir,
               refresh_pdf=refresh_pdf, cache=cache).spec
