"""Run Track A on the bundled locker PDF. A cache miss sends one model request."""
import json
from pathlib import Path
import sys

import typer

from globalforms.predict import run

LOCKER = Path(__file__).resolve().parents[2] / "fixtures/locker/locker.pdf"


def main(model: str, config: Path | None = None, fresh: bool = False):
    """Print a FormSpec to stdout and its metrics to stderr."""
    result = run(LOCKER, model=model, config=config, cache=not fresh)
    print(json.dumps(result.spec, indent=2))
    print(json.dumps(result.metrics), file=sys.stderr)


if __name__ == "__main__":
    typer.run(main)
