from contextlib import contextmanager, nullcontext
import json
import warnings
from enum import Enum
from time import perf_counter
from pathlib import Path
from typing import Optional

import typer

from .paths import new_run_dir

app = typer.Typer(add_completion=False, pretty_exceptions_show_locals=False)


def _prediction_api():
    import sys

    hint = ("Prediction requires Python 3.11+ and the predict extra. "
            "Run 'uv sync --locked --extra predict' or install 'globalforms-metric-pilot[predict]'.")
    if sys.version_info < (3, 11):
        raise typer.BadParameter(hint)
    try:
        from .predict import run
        from .predict.providers import resolve
    except ImportError as exc:
        raise typer.BadParameter(hint) from exc
    return run, resolve


@app.command()
def inspect(model: str, config: Optional[Path] = None):
    """Show the selected contract and published rates without sending a document."""
    _, resolve = _prediction_api()
    try:
        deployment = resolve(model, config)
    except (ValueError, KeyError, OSError) as exc:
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
        ("Coordinates", values["coordinates"]),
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
    if values.get("run_dir"):
        rows.append(("Run folder", values["run_dir"]))
    return "\n".join(f"{key:<13}{value}" for key, value in rows)


@contextmanager
def capture_warnings(metrics):
    """Keep JSON streams parseable without persisting arbitrary SDK warning text."""
    with warnings.catch_warnings(record=True) as caught:
        yield
    if caught:
        metrics["warnings"] = sorted({item.category.__name__ for item in caught})


def save_run(folder, values, spec=None):
    if spec is None:
        summary = f"Prediction failed ({values['error']}) after {values['total_seconds']:.2f} s"
    else:
        summary = format_metrics(values)
        (folder / "prediction.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    (folder / "metrics.json").write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    (folder / "run.log").write_text(summary + "\n", encoding="utf-8")
    return summary


@app.command()
def predict(pdf: str, model: str = typer.Option(..., "--model"), config: Optional[Path] = None,
            strategy: str = "one-shot",
            cache_dir: Optional[Path] = typer.Option(None, help="Cache root (default: toolkit/output/cache)."),
            no_cache: bool = typer.Option(False, "--no-cache", help="Skip prediction cache reads and writes."),
            output_dir: Optional[Path] = typer.Option(None, help="Parent for run folders (default: toolkit/output/runs)."),
            refresh_pdf: bool = typer.Option(False, "--refresh-pdf", help="Download the URL again."),
            metrics: MetricsMode = MetricsMode.readable):
    """Predict from a PDF path or HTTP(S) URL. Print FormSpec JSON to stdout and metrics to stderr."""
    run, _ = _prediction_api()
    start = perf_counter()
    try:
        folder = new_run_dir(model, output_dir)
    except OSError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    values = {"model": model, "strategy": strategy, "run_dir": str(folder)}

    try:
        with capture_warnings(values) if metrics == MetricsMode.json else nullcontext():
            result = run(pdf, model=model, config=config, strategy=strategy, cache_dir=cache_dir,
                         refresh_pdf=refresh_pdf, cache=not no_cache, _metrics=values)
    except Exception as exc:
        # Keep raw inputs, provider responses and signed URLs out of durable error logs.
        values.update(status="failed", error=type(exc).__name__, total_seconds=perf_counter() - start)
        save_run(folder, values)
        known = isinstance(exc, (ValueError, KeyError, OSError, NotImplementedError))
        message = str(exc) if known else f"Prediction failed ({type(exc).__name__})"
        typer.echo(f"{message}\nRun folder   {folder}", err=True)
        raise typer.Exit(1) from exc
    values["status"] = "completed"
    summary = save_run(folder, values, result.spec)
    if metrics != MetricsMode.off:
        typer.echo(json.dumps(values) if metrics == MetricsMode.json else summary, err=True)
    typer.echo(json.dumps(result.spec))


@app.command()
def doclang(pdf: str, cache_dir: Optional[Path] = None,
            refresh_pdf: bool = typer.Option(False, "--refresh-pdf", help="Download the URL again.")):
    """Convert a PDF path or URL to cached DocLang pages and print the manifest path."""
    try:
        from .doclang import generate_doclang
    except ImportError as exc:
        raise typer.BadParameter("Use Python 3.12 with --extra doclang") from exc

    try:
        typer.echo(str(generate_doclang(pdf, cache_dir=cache_dir, refresh_pdf=refresh_pdf)))
    except (ValueError, RuntimeError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc


@app.command()
def translate(source: Path, to: str = typer.Option(..., "--to"),
              model: str = typer.Option(..., "--model"),
              language: str = typer.Option("auto", "--from"),
              config: Optional[Path] = None, output_dir: Optional[Path] = None,
              cache_dir: Optional[Path] = None, no_cache: bool = False):
    """Translate DocLang XML in a .dclx, .dclg or cached manifest. Keep original images."""
    try:
        from .translate import translate_document
    except ImportError as exc:
        raise typer.BadParameter("Use Python 3.11+ with --extra translate") from exc
    try:
        result = translate_document(source, to=to, language=language, model=model,
                                    config=config, output_dir=output_dir,
                                    cache_dir=cache_dir, cache=not no_cache)
    except (ValueError, KeyError, OSError, RuntimeError, NotImplementedError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    typer.echo(str(result))
