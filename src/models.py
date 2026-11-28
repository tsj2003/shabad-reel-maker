"""On-disk job document for a reel render.

Each job is one JSON file under the jobs directory:

{
  "id": "32 hex characters",
  "status": "queued" | "rendering" | "done" | "failed",
  "original_filename": "clip.mov",
  "cues": [
    {"start": 1.2, "end": 4.8, "gurmukhi": "...", "english": "..."}
  ],
  "output_path": "/absolute/or/null",
  "error": null
}
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

MAX_CUES = 40
MAX_TEXT = 500

JobStatus = Literal["queued", "rendering", "done", "failed"]


class Cue(BaseModel):
    start: float
    end: float
    gurmukhi: str = ""
    english: str = ""

    @field_validator("start", "end")
    @classmethod
    def finite_time(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("cue times must be finite numbers")
        return value

    @field_validator("gurmukhi", "english")
    @classmethod
    def trim_text(cls, value: str) -> str:
        text = value.strip()
        if len(text) > MAX_TEXT:
            raise ValueError(f"cue text is limited to {MAX_TEXT} characters")
        return text


class Job(BaseModel):
    id: str
    status: JobStatus
    original_filename: str
    cues: list[Cue] = Field(default_factory=list)
    output_path: str | None = None
    error: str | None = None


def parse_cues(payload: Any) -> list[Cue]:
    """Validate a JSON array of subtitle cues. Times are seconds, chosen by the user."""
    if not isinstance(payload, list):
        raise ValueError("cues must be a JSON array")
    if len(payload) == 0:
        raise ValueError("Add at least one cue with a start, an end, and text.")
    if len(payload) > MAX_CUES:
        raise ValueError(f"A reel can include at most {MAX_CUES} cues.")

    cues: list[Cue] = []
    for index, item in enumerate(payload, start=1):
        try:
            cue = Cue.model_validate(item)
        except ValidationError as exc:
            message = exc.errors()[0].get("msg", "invalid cue")
            raise ValueError(f"Cue {index}: {message}") from exc
        if cue.start < 0:
            raise ValueError(f"Cue {index}: start must be 0 or greater.")
        if cue.end <= cue.start:
            raise ValueError(f"Cue {index}: end must be greater than start.")
        if not cue.gurmukhi and not cue.english:
            raise ValueError(f"Cue {index}: add a Gurmukhi line or an English meaning.")
        cues.append(cue)
    cues.sort(key=lambda cue: (cue.start, cue.end))
    return cues
