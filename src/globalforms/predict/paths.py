"""Stable paths for editable checkouts and installed wheels."""
from pathlib import Path
import re
from datetime import datetime, timezone
from tempfile import mkdtemp

from platformdirs import user_data_path

from globalforms.source_pdf import cache_root as resolve_cache_root

ROOT = Path(__file__).resolve().parents[3]
CHECKOUT = ROOT if (ROOT / "pyproject.toml").is_file() and (ROOT / "src/globalforms").is_dir() else None


def cache_root(cache_dir=None):
    return resolve_cache_root(cache_dir, checkout=CHECKOUT)


def new_run_dir(model, output_dir=None):
    if output_dir is not None:
        parent = Path(output_dir).expanduser()
    elif CHECKOUT:
        parent = CHECKOUT / "output/runs"
    else:
        parent = user_data_path("globalforms", appauthor=False) / "runs"
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", model)[:80]
    return Path(mkdtemp(prefix=f"{stamp}-{slug}-", dir=parent)).resolve()
