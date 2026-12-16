import json
from pathlib import Path
from typing import Optional

import httpx
import typer

from .api import run
from .providers import resolve

app = typer.Typer(add_completion=False, pretty_exceptions_show_locals=False)


@app.command()
def inspect(model: str, config: Optional[Path] = None):
    """Show the selected contract and published rates without sending a document."""
    try:
        deployment = resolve(model, config)
    except (ValueError, KeyError, OSError, httpx.HTTPError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(json.dumps(dict(provider=deployment.provider, model=deployment.model,
                               settings=deployment.settings.model_dump(mode="json"),
                               pricing=deployment.pricing), indent=2))


@app.command()
def predict(pdf: Path, model: str = typer.Option(..., "--model"), config: Optional[Path] = None,
            strategy: str = "one-shot", cache_dir: Optional[Path] = None):
    """Write the FormSpec to stdout and run metrics to stderr."""
    try:
        result = run(pdf, model=model, config=config, strategy=strategy, cache_dir=cache_dir)
    except (ValueError, KeyError, OSError, httpx.HTTPError, NotImplementedError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(json.dumps(result.metrics), err=True)
    typer.echo(json.dumps(result.spec))
