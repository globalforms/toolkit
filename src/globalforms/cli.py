"""Keep the console entry point importable without the prediction extra."""
import sys


def main():
    hint = ("Prediction requires Python 3.11+ and the predict extra. "
            "Run 'uv sync --locked --extra predict' in the checkout or "
            "install 'globalforms-metric-pilot[predict]' with pip.")
    if sys.version_info < (3, 11):
        raise SystemExit(hint)
    try:
        from .predict.cli import app
    except ModuleNotFoundError as exc:
        raise SystemExit(f"Missing dependency {exc.name}. {hint}") from None
    app()
