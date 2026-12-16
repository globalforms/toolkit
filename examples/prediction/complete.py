"""Generate a Track B submission using an oracle or recovered FormSpec."""
import json
from pathlib import Path

import typer

from globalforms.cache import atomic_write
from globalforms.predict.cache import locked_result
from globalforms.predict.documents import make_request
from globalforms.predict.providers import resolve
from globalforms.predict.transport import dispatch
from contract import completion_contract, validate_completion


def predict_completion(model, spec, scenario, cache_dir):
    deployment = resolve(model)
    contract = completion_contract(spec)
    content = [json.dumps({"spec": spec, "scenario": scenario})]
    request = make_request(contract["prompt"], content, contract["schema"], deployment.settings.output)

    def validate(value):
        return validate_completion(spec["fields"], value)

    with locked_result(cache_dir, deployment, request) as path:
        if path.exists():
            return validate(json.loads(path.read_bytes()))
        attempt = path.with_suffix(".attempt")
        if attempt.exists():
            raise RuntimeError(f"Previous dispatch has no usable result. Inspect {attempt} before retrying.")
        deployment.api_key()
        attempt.touch(mode=0o600, exist_ok=False)
        result = validate(dispatch(deployment, request, {}))
        atomic_write(path, json.dumps(result, allow_nan=False).encode())
        attempt.unlink()
        return result


def complete(model: str, spec: Path, scenario: Path, cache_dir: Path) -> None:
    """Generate a Track B submission using an oracle or recovered FormSpec."""
    value = predict_completion(model, json.loads(spec.read_bytes()), scenario.read_text(encoding="utf-8"), cache_dir)
    print(json.dumps(value))


if __name__ == "__main__":
    typer.run(complete)
