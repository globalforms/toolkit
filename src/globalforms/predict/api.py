"""One-shot execution. A prediction never retries or switches endpoints."""
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from filelock import FileLock
import httpx

from .documents import VERSION, normalize, prepare, validate_spec
from .providers import resolve
from .paths import cache_root
from .strategies import check
from .sources import read_source


@dataclass
class Prediction:
    spec: dict
    metrics: dict


def estimate(pricing, inputs, outputs):
    if any(v is None for v in (pricing.get("input"), pricing.get("output"), inputs, outputs)):
        return None
    return str(Decimal(str(pricing["input"])) * inputs + Decimal(str(pricing["output"])) * outputs)


def dispatch(deployment, request, metrics):
    settings = deployment.settings
    chat = settings.protocol == "chat"
    route = "/chat/completions" if chat else "/responses"
    url = str(settings.base_url).rstrip("/") + route
    headers = deployment.headers()
    start = perf_counter()
    timeout = httpx.Timeout(600, read=settings.read_timeout_seconds)
    try:
        response = httpx.post(url, headers=headers, json=request, timeout=timeout, trust_env=False)
    finally:
        metrics["request_seconds"] = perf_counter() - start
    response.raise_for_status()
    result = response.json()
    usage = result.get("usage") or {}
    inputs = usage.get("prompt_tokens" if chat else "input_tokens")
    outputs = usage.get("completion_tokens" if chat else "output_tokens")
    metrics.update(response_id=result.get("id"), input_tokens=inputs, output_tokens=outputs,
                   estimated_usd=estimate(deployment.pricing, inputs, outputs))
    if chat:
        if not result.get("choices"):
            raise ValueError("No chat completion returned")
        choice = result["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ValueError(f"Incomplete generation ({choice.get('finish_reason')})")
        text = choice["message"]["content"]
    else:
        if result.get("status") != "completed":
            raise ValueError(f"Incomplete generation ({result.get('status')})")
        text = "".join(part["text"] for item in result["output"] if item["type"] == "message"
                       for part in item["content"] if part["type"] == "output_text")
    if not isinstance(text, str) or not text:
        raise ValueError("No JSON output returned")
    return json.loads(text)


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
    metrics.update(pdf_sha256=hashlib.sha256(data).hexdigest(), pdf_cache_hit=pdf_hit,
                   provider=deployment.provider, model=deployment.model, protocol=settings.protocol,
                   input=settings.input, coordinates=settings.coordinates, schema_version=VERSION,
                   cache_hit=False, request_seconds=None, estimated_usd=None)

    def generate():
        return normalize(dispatch(deployment, request, metrics), frames, settings.coordinates)

    if not cache:
        spec = generate()
    else:
        # Include the source PDF because identical rasters may have different physical dimensions.
        key = hashlib.sha256(data)
        contract = settings.model_dump(mode="json", exclude={"read_timeout_seconds"})
        key.update(json.dumps([VERSION, deployment.provider, contract, request], sort_keys=True).encode())
        path = cache_dir / (key.hexdigest() + ".json")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with FileLock(str(path) + ".lock"):
            if path.exists():
                spec = validate_spec(json.loads(path.read_bytes()))
                metrics["cache_hit"] = True
            else:
                spec = generate()
                with NamedTemporaryFile("w", dir=path.parent, delete=False) as tmp:
                    json.dump(spec, tmp, allow_nan=False)
                Path(tmp.name).replace(path)
    metrics["total_seconds"] = perf_counter() - start
    return Prediction(spec, metrics)


def predict(pdf: str | Path | bytes, *, model: str, config=None, strategy="one-shot",
            cache_dir=None, refresh_pdf=False, cache=True) -> dict:
    """Return the pilot-2 FormSpec as a JSON-compatible dictionary."""
    return run(pdf, model=model, config=config, strategy=strategy, cache_dir=cache_dir,
               refresh_pdf=refresh_pdf, cache=cache).spec
