"""Shabad Reel Maker HTTP server.

Production (from the workspace root):

    gunicorn -w 4 -k uvicorn.workers.UvicornWorker src.main:app --bind 0.0.0.0:$PORT
"""

from __future__ import annotations

import json
import logging
import shutil
import sys
import uuid
from pathlib import Path

# Allow `python src/main.py` as well as `gunicorn src.main:app` from the root.
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.config import (
    DATA_DIR,
    MAX_UPLOAD_BYTES,
    MAX_UPLOAD_MB,
    OUTPUTS_DIR,
    PORT,
    STATIC_DIR,
    UPLOADS_DIR,
)
from src.models import Cue, Job, parse_cues
from src.render import render_reel
from src.store import JobStore, directory_writable

logger = logging.getLogger(__name__)

VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
NO_STORE = {"Cache-Control": "no-store"}

app = FastAPI(title="Shabad Reel Maker", redirect_slashes=False)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

store = JobStore()


@app.get("/healthz")
def healthz() -> JSONResponse:
    """Liveness. Always 200, no redirect, no dependency checks."""
    return JSONResponse({"status": "ok"}, headers=NO_STORE)


@app.get("/readyz")
def readyz() -> JSONResponse:
    """Readiness: ffmpeg is on PATH and the jobs directory is writable."""
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    jobs_ok = directory_writable(store.jobs_dir)
    ready = ffmpeg_ok and jobs_ok
    body = {
        "status": "ok" if ready else "not_ready",
        "ffmpeg": ffmpeg_ok,
        "jobs_dir_writable": jobs_ok,
    }
    return JSONResponse(body, status_code=200 if ready else 503, headers=NO_STORE)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", media_type="text/html")


@app.post("/api/jobs")
async def create_job(
    background: BackgroundTasks,
    video: UploadFile = File(...),
    cues: str = Form(...),
) -> JSONResponse:
    try:
        parsed = parse_cues(json.loads(cues))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Cues must be JSON.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    original = Path(video.filename or "upload.mp4").name
    suffix = Path(original).suffix.lower()
    if suffix not in VIDEO_SUFFIXES:
        allowed = ", ".join(sorted(VIDEO_SUFFIXES))
        raise HTTPException(
            status_code=400,
            detail=f"Upload a video file ({allowed}).",
        )

    job_id = uuid.uuid4().hex
    destination = UPLOADS_DIR / f"{job_id}{suffix}"
    await _save_upload(video, destination)

    job = Job(
        id=job_id,
        status="queued",
        original_filename=original,
        cues=parsed,
        output_path=None,
        error=None,
    )
    try:
        payload = store.create(job)
    except OSError as exc:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="Could not store the job.") from exc

    background.add_task(render_job, job_id)
    return JSONResponse(payload, status_code=201, headers=NO_STORE)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> JSONResponse:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return JSONResponse(job, headers=NO_STORE)


@app.get("/api/jobs/{job_id}/file")
def get_job_file(job_id: str) -> FileResponse:
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.get("status") != "done":
        raise HTTPException(status_code=409, detail="The reel is not ready yet.")
    path = _safe_output(job.get("output_path"))
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="Rendered reel is missing.")
    # Inline, so the page can play it. The download attribute saves a copy.
    return FileResponse(path, media_type="video/mp4")


def render_job(job_id: str) -> None:
    output = OUTPUTS_DIR / f"{job_id}.mp4"
    try:
        job = store.get(job_id)
        if job is None:
            return
        store.update(job_id, status="rendering", error=None)
        source = _find_upload(job_id)
        if source is None:
            raise RuntimeError("Uploaded video is missing.")
        cues = [Cue.model_validate(item) for item in job.get("cues") or []]
        render_reel(source, output, cues, DATA_DIR / "work" / job_id)
        store.update(
            job_id,
            status="done",
            output_path=str(output.resolve()),
            error=None,
        )
    except Exception as exc:
        logger.exception("Job %s failed", job_id)
        output.unlink(missing_ok=True)
        message = (str(exc).strip() or "Render failed.")[-4000:]
        try:
            store.update(job_id, status="failed", error=message, output_path=None)
        except Exception:
            logger.exception("Could not record failure for job %s", job_id)


async def _save_upload(upload: UploadFile, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    try:
        with destination.open("wb") as handle:
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Video is larger than {MAX_UPLOAD_MB} MB.",
                    )
                handle.write(chunk)
    except HTTPException:
        destination.unlink(missing_ok=True)
        raise
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    if written == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="The video file is empty.")


def _find_upload(job_id: str) -> Path | None:
    matches = sorted(UPLOADS_DIR.glob(f"{job_id}.*"))
    return matches[0] if matches else None


def _safe_output(raw: object) -> Path | None:
    if not isinstance(raw, str) or not raw:
        return None
    path = Path(raw).resolve()
    root = OUTPUTS_DIR.resolve()
    if path.parent != root:
        return None
    return path


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=PORT)
