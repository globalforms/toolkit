"""Generate pilot submissions through the Vercel AI Gateway Responses API."""

import base64
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from dotenv import dotenv_values
from filelock import FileLock
import typer

from contract import completion_contract, prediction_contract, validate_completion, validate_prediction

app = typer.Typer(help=__doc__, add_completion=False)
GATEWAY_URL = "https://ai-gateway.vercel.sh/v1"
REPO_ROOT = Path(__file__).resolve().parents[2]


class MissingCredentialsError(RuntimeError):
    """No usable credential for a live dispatch."""


def resolve_base_url() -> str:
    """The transport endpoint: OPENAI_BASE_URL override, else the Vercel AI Gateway."""
    return os.getenv("OPENAI_BASE_URL") or GATEWAY_URL


def resolve_api_key() -> str:
    """The credential for the live transport, or a redirect to an offline path."""
    api_key = (os.getenv("AI_GATEWAY_API_KEY") or os.getenv("VERCEL_OIDC_TOKEN")
               or os.getenv("OPENAI_API_KEY"))
    if not api_key:
        raise MissingCredentialsError(
            "Live dispatch needs a credential, and none was found.\n\n"
            "  Vercel AI Gateway (the pilot reference transport): set AI_GATEWAY_API_KEY\n"
            "    (bring your own key) or VERCEL_OIDC_TOKEN, then re-run.\n"
            "  Bring your own provider: set OPENAI_BASE_URL and OPENAI_API_KEY to any\n"
            "    OpenAI-compatible endpoint (e.g. OpenAI's own API), then re-run.\n"
            "  No credentials handy? The offline checks work without them:\n"
            "    python contract.py validate < prediction.json\n"
            "    python score.py prediction.json review.json\n"
            "    Cached predictions also replay without credentials.")
    return api_key


def resolve_cache_dir(cache_dir: Path | None) -> Path:
    """Resolve the cache directory: explicit argument, then the standard env override,
    then a repo-local default under gitignored output/."""
    if cache_dir is not None:
        return Path(cache_dir).expanduser()
    override = os.environ.get("GLOBALFORMS_CACHE_DIR") or dotenv_values(REPO_ROOT / ".env").get("GLOBALFORMS_CACHE_DIR")
    if override:
        return Path(override).expanduser()
    return REPO_ROOT / "output" / "gateway" / "cache"


def generate_cached(*, model, name, contract, content, validate, cache_dir, client=None):
    request = {
        "model": model,
        "instructions": contract["prompt"],
        "input": [{"type": "message", "role": "user", "content": content}],
        # The pilot contract permits dynamic keys and sparse objects.
        "text": {"format": {
            "type": "json_schema", "name": name, "schema": contract["schema"], "strict": False,
        }},
        "store": False,
    }
    base_url = resolve_base_url()
    key = hashlib.sha256(json.dumps([base_url, request], sort_keys=True).encode()).hexdigest()
    cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = cache_dir / f"{key}.json"
    # Hold the per-request lock through dispatch and atomic publication.
    with FileLock(cache_dir / f"{key}.lock"):
        try:
            cached = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            pass
        else:
            return validate(json.loads(cached))

        attempt = cache_dir / f"{key}.attempt"
        if attempt.exists():
            raise RuntimeError(f"Previous dispatch has no usable result. Inspect {attempt} before retrying.")

        if client is None:
            from openai import OpenAI

            api_key = resolve_api_key()
            with OpenAI(api_key=api_key, base_url=base_url, max_retries=0) as gateway:
                result = dispatch(gateway, request, validate, attempt)
        else:
            result = dispatch(client, request, validate, attempt)

        handle = NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache_dir, delete=False)
        temp = Path(handle.name)
        try:
            with handle:
                json.dump(result, handle, allow_nan=False)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
        attempt.unlink()
        return result


def dispatch(client, request, validate, attempt):
    """Dispatch once and validate; retain the raw output for review on failure.

    A failed dispatch keeps its attempt marker (retries stay blocked until a
    human inspects it), and the artifact beside the marker records the status,
    error and raw model output so evaluation workflows can analyze invalid
    predictions instead of losing them.
    """
    attempt.touch(mode=0o600, exist_ok=False)
    response = client.responses.create(**request)
    try:
        if response.status != "completed" or not response.output_text:
            raise ValueError(f"Gateway returned no complete JSON output ({response.status})")
        return validate(json.loads(response.output_text))
    except Exception as exc:
        artifact = attempt.with_name(attempt.name + ".json")
        temp = artifact.with_name(artifact.name + ".tmp")
        temp.write_text(json.dumps(
            {"status": response.status, "error": f"{type(exc).__name__}: {exc}",
             "raw_output": response.output_text or ""}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        temp.replace(artifact)
        raise


def predict_form_spec(model, pdf, cache_dir, *, client=None):
    data = base64.b64encode(pdf).decode("ascii")
    return generate_cached(
        model=model, name="form_spec", contract=prediction_contract(),
        content=[{"type": "input_file", "filename": "form.pdf", "file_data": f"data:application/pdf;base64,{data}"}],
        validate=validate_prediction, cache_dir=cache_dir, client=client,
    )


def predict_completion(model, spec, scenario, cache_dir, *, client=None):
    return generate_cached(
        model=model, name="completion", contract=completion_contract(spec),
        content=[{"type": "input_text", "text": json.dumps({"spec": spec, "scenario": scenario})}],
        validate=lambda value: validate_completion(spec["fields"], value),
        cache_dir=cache_dir, client=client,
    )


@app.command()
def predict(model: str, pdf: Path, cache_dir: Path | None = typer.Argument(None)) -> None:
    """Generate a Track A FormSpec from a blank PDF.

    CACHE_DIR defaults to GLOBALFORMS_CACHE_DIR (env or repo .env), else output/gateway/cache.
    """
    try:
        value = predict_form_spec(model, pdf.read_bytes(), resolve_cache_dir(cache_dir))
    except MissingCredentialsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1)
    print(json.dumps(value))


@app.command()
def complete(model: str, spec: Path, scenario: Path, cache_dir: Path | None = typer.Argument(None)) -> None:
    """Generate a Track B submission using an oracle or recovered FormSpec.

    CACHE_DIR defaults to GLOBALFORMS_CACHE_DIR (env or repo .env), else output/gateway/cache.
    """
    try:
        value = predict_completion(model, json.loads(spec.read_text(encoding="utf-8")),
                                   scenario.read_text(encoding="utf-8"), resolve_cache_dir(cache_dir))
    except MissingCredentialsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1)
    print(json.dumps(value))


if __name__ == "__main__":
    app()