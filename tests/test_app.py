"""Checks the reel maker can start and accept a timeline."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

os.environ["DATA_DIR"] = str(Path(__file__).resolve().parents[1] / "data" / "test-jobs")

from fastapi.testclient import TestClient

from src.main import app
from src.models import parse_cues


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_healthz_is_ok(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_reports_ffmpeg(client: TestClient) -> None:
    response = client.get("/readyz")
    assert response.status_code in (200, 503)
    body = response.json()
    assert "ffmpeg" in body
    assert "jobs_dir_writable" in body


def test_parse_cues_sorts_and_rejects_empty() -> None:
    cues = parse_cues(
        [
            {"start": 4, "end": 6, "gurmukhi": "ਕੋਇ", "english": "No one can erase it."},
            {"start": 0, "end": 3, "gurmukhi": "ਸੋਭਾ", "english": "Their honor lasts."},
        ]
    )
    assert cues[0].start == 0
    with pytest.raises(ValueError):
        parse_cues([])


def test_create_job_rejects_bad_cues(client: TestClient) -> None:
    response = client.post(
        "/api/jobs",
        data={"cues": json.dumps([])},
        files={"video": ("clip.mp4", b"not-a-real-video", "video/mp4")},
    )
    assert response.status_code == 400
