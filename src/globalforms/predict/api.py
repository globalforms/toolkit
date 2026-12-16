"""One-shot execution. A prediction never retries or switches endpoints."""
from dataclasses import dataclass
from importlib.metadata import version
import hashlib
import json
from pathlib import Path
from time import perf_counter

from pypdfium2 import PdfiumError

from globalforms.cache import atomic_write
from globalforms.paths import cache_root
from globalforms.sources import read_source
from .cache import locked_result
from .documents import VERSION, normalize, prepare, validate_spec
from .options import Strategy
from .providers import resolve
from .transport import dispatch


@dataclass
class Prediction:
    spec: dict
    metrics: dict


def run(pdf: str | Path | bytes, *, model: str, config=None, strategy: Strategy = Strategy.ONE_SHOT,
        cache_dir=None, refresh_pdf=False, cache=True, _metrics=None) -> Prediction:
    """Return a validated FormSpec and measurements for this invocation."""
    strategy = Strategy(strategy)
    if strategy != Strategy.ONE_SHOT:
        raise NotImplementedError(f"{strategy} prediction is reserved for future work")
    start = perf_counter()
    cache_dir = cache_root(cache_dir)
    deployment = resolve(model, config)
    settings = deployment.settings
    data, pdf_hit = read_source(pdf, cache_dir, refresh_pdf)
    try:
        request, frames = prepare(data, deployment)
    except PdfiumError as exc:
        raise ValueError("Could not read PDF") from exc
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
        with locked_result(cache_dir, deployment, request, source_hash=metrics["pdf_sha256"]) as path:
            if path.exists():
                # Cached boxes are already canonical, regardless of the model's wire format.
                spec = validate_spec(json.loads(path.read_bytes()), frames)
                metrics["cache_hit"] = True
            else:
                spec = generate()
                atomic_write(path, json.dumps(spec, allow_nan=False).encode())
    metrics["total_seconds"] = perf_counter() - start
    return Prediction(spec, metrics)


def predict(pdf: str | Path | bytes, *, model: str, config=None, strategy: Strategy = Strategy.ONE_SHOT,
            cache_dir=None, refresh_pdf=False, cache=True) -> dict:
    """Return the pilot-2 FormSpec as a JSON-compatible dictionary."""
    return run(pdf, model=model, config=config, strategy=strategy, cache_dir=cache_dir,
               refresh_pdf=refresh_pdf, cache=cache).spec
