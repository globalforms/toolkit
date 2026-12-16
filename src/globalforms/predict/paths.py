"""Stable paths for editable checkouts and installed wheels."""
import os
from pathlib import Path
import re
from datetime import datetime, timezone
from tempfile import mkdtemp

from dotenv import dotenv_values
from platformdirs import user_cache_path, user_data_path

ROOT = Path(__file__).resolve().parents[3]
CHECKOUT = ROOT if (ROOT / "pyproject.toml").is_file() and (ROOT / "src/globalforms").is_dir() else None


def cache_root(cache_dir=None):
    if cache_dir is not None:
        return Path(cache_dir).expanduser()
    override = os.getenv("GLOBALFORMS_CACHE_DIR")
    if not override:
        env = (CHECKOUT or Path.cwd()) / ".env"
        override = dotenv_values(env).get("GLOBALFORMS_CACHE_DIR")
    if override:
        path = Path(override).expanduser()
        return (CHECKOUT or Path.cwd()) / path
    if CHECKOUT:
        return CHECKOUT / "output/cache"
    return user_cache_path("globalforms", appauthor=False)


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
