"""Runtime settings loaded from the environment and an optional .env file."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines without overriding variables already set."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key:
            os.environ.setdefault(key, value)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default


load_env_file(ROOT / ".env")

PORT = env_int("PORT", 8000)
MAX_UPLOAD_MB = env_int("MAX_UPLOAD_MB", 200)
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024


def _data_dir() -> Path:
    raw = os.environ.get("DATA_DIR", "data")
    path = Path(raw)
    if not path.is_absolute():
        path = ROOT / path
    return path


DATA_DIR = _data_dir()
JOBS_DIR = DATA_DIR / "jobs"
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"
STATIC_DIR = ROOT / "src" / "static"

# Optional override. Otherwise the renderer searches the workspace Mukta Mahee
# file and a few common system font locations.
FONT_PATH = os.environ.get("FONT_PATH", "").strip()
