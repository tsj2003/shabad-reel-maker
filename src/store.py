"""File-based job store. One JSON document per job, no database client."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no fcntl
    fcntl = None  # type: ignore[assignment]

from src.config import JOBS_DIR
from src.models import Job

_JOB_ID = re.compile(r"^[0-9a-f]{32}$")


class JobStore:
    def __init__(self, jobs_dir: Path | None = None) -> None:
        self.jobs_dir = jobs_dir or JOBS_DIR

    def path_for(self, job_id: str) -> Path:
        if not _JOB_ID.fullmatch(job_id):
            raise KeyError(job_id)
        return self.jobs_dir / f"{job_id}.json"

    def create(self, job: Job) -> dict[str, Any]:
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        payload = job.model_dump()
        self._atomic_write(self.path_for(job.id), payload)
        return payload

    def get(self, job_id: str) -> dict[str, Any] | None:
        try:
            path = self.path_for(job_id)
        except KeyError:
            return None
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def update(self, job_id: str, **fields: Any) -> dict[str, Any]:
        path = self.path_for(job_id)
        with path.open("r+", encoding="utf-8") as handle:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                payload = json.load(handle)
                payload.update(fields)
                handle.seek(0)
                handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
                handle.truncate()
            finally:
                if fcntl is not None:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return payload

    @staticmethod
    def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)


def directory_writable(path: Path) -> bool:
    """True when the directory exists (or can be created) and a file can be written."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".readyz-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False
