"""Generate a Track B submission using an oracle or recovered FormSpec."""
import json
from pathlib import Path

import typer

from globalforms.predict.api import cached_result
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

    def generate():
        return validate(dispatch(deployment, request, {}))

    return cached_result(cache_dir, deployment, request, generate, validate, {}, guard_attempt=True)


def complete(model: str, spec: Path, scenario: Path, cache_dir: Path) -> None:
    """Generate a Track B submission using an oracle or recovered FormSpec."""
    value = predict_completion(model, json.loads(spec.read_bytes()), scenario.read_text(encoding="utf-8"), cache_dir)
    print(json.dumps(value))


if __name__ == "__main__":
    typer.run(complete)
