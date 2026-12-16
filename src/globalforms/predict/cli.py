import json
from enum import Enum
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


class MetricsMode(str, Enum):
    readable = "readable"
    json = "json"
    off = "off"


def format_metrics(values):
    def tokens(key):
        value = values.get(key)
        return f"{value:,}" if value is not None else "unknown"

    cost = values["estimated_usd"]
    request = values["request_seconds"]
    source = {None: "local", True: "cached download", False: "downloaded"}[values["pdf_cache_hit"]]
    rows = [
        ("Model", f"{values['provider']}:{values['model']}"),
        ("Document", source),
        ("SHA-256", values["pdf_sha256"]),
        ("Input", f"{values['input']} · {values['protocol']}"),
        ("Prediction", "cache hit" if values["cache_hit"] else "live"),
    ]
    if request is not None:
        rows.extend([
            ("Request", f"{request:.2f} s"),
            ("Tokens", f"{tokens('input_tokens')} in / {tokens('output_tokens')} out"),
            ("Est. cost", f"${cost} USD" if cost is not None else "unavailable"),
        ])
    rows.append(("Total", f"{values['total_seconds']:.2f} s"))
    if values.get("response_id"):
        rows.append(("Response ID", values["response_id"]))
    return "\n".join(f"{key:<13}{value}" for key, value in rows)


@app.command()
def predict(pdf: str, model: str = typer.Option(..., "--model"), config: Optional[Path] = None,
            strategy: str = "one-shot", cache_dir: Optional[Path] = None,
            refresh_pdf: bool = typer.Option(False, "--refresh-pdf", help="Download the URL again."),
            metrics: MetricsMode = MetricsMode.readable):
    """Predict from a PDF path or HTTP(S) URL. Print FormSpec JSON to stdout and metrics to stderr."""
    try:
        result = run(pdf, model=model, config=config, strategy=strategy, cache_dir=cache_dir,
                     refresh_pdf=refresh_pdf)
    except (ValueError, KeyError, OSError, httpx.HTTPError, NotImplementedError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    if metrics != MetricsMode.off:
        summary = json.dumps(result.metrics) if metrics == MetricsMode.json else format_metrics(result.metrics)
        typer.echo(summary, err=True)
    typer.echo(json.dumps(result.spec))
