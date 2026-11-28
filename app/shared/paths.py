from __future__ import annotations

import os
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    raw = os.getenv("RODI_DATA_DIR", "").strip()
    if raw:
        path = Path(raw).expanduser().resolve()
    else:
        path = _ROOT / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def images_dir() -> Path:
    path = data_dir() / "images"
    path.mkdir(parents=True, exist_ok=True)
    return path


def sqlite_path() -> Path:
    return data_dir() / "rodi.db"
