"""Render a 1080×1920 reel by shelling out to ffmpeg.

The picture is a blurred full-frame background with a sharper centered frame
on top. Timed cards put the Gurmukhi line above a short English meaning.
The last cue stays up through the end of the clip. There is no raag header.

Cards are drawn with Pillow when that works. If font drawing fails and a font
file exists, the same reel is burned with ffmpeg drawtext. If that also fails,
or no font file exists, ffmpeg still writes the picture and audio.
A missing ffmpeg binary fails the job. Nothing here invents a video file.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from src.config import FONT_PATH, OUTPUTS_DIR, ROOT
from src.models import Cue

logger = logging.getLogger(__name__)

WIDTH = 1080
HEIGHT = 1920
CARD_HEIGHT = 440
CARD_TOP = 1460

FONT_CANDIDATES = (
    ROOT / "_shabad" / "fonts" / "MuktaMahee.ttc",
    Path("/Library/Fonts/MuktaMahee.ttc"),
    Path("/System/Library/Fonts/Supplemental/MuktaMahee.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSansGurmukhi-Regular.ttf"),
    Path("/usr/share/fonts/opentype/noto/NotoSansGurmukhi-Regular.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansGurmukhi-Regular.otf"),
)


@dataclass(frozen=True)
class Window:
    start: float
    end: float
    gurmukhi: str
    english: str
    hold: bool


def render_reel(source: Path, output: Path, cues: list[Cue], work_dir: Path) -> None:
    """Write an mp4. Raises RuntimeError with a user-visible message on failure."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "ffmpeg is not installed or not on PATH. Install ffmpeg and submit the job again."
        )
    if shutil.which("ffprobe") is None:
        raise RuntimeError(
            "ffprobe is not installed or not on PATH. It ships with ffmpeg."
        )

    output = output.resolve()
    if output.parent != OUTPUTS_DIR.resolve():
        raise RuntimeError("Refusing to write the reel outside the outputs directory.")
    output.parent.mkdir(parents=True, exist_ok=True)

    probe = ffprobe(source)
    streams = probe.get("streams") or []
    if not any(stream.get("codec_type") == "video" for stream in streams):
        raise RuntimeError("That file has no video stream.")
    duration = media_duration(probe)
    audio = select_audio_stream(streams)
    windows = cue_windows(cues, duration)
    font = find_font()

    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        mode, cards = burn_plan(windows, font, work_dir)
        try:
            run_ffmpeg(
                build_command(source, output, audio, mode, cards, windows, font),
                output,
            )
        except RuntimeError:
            if mode == "none":
                raise
            logger.exception("Burning subtitles failed; writing the reel without text")
            run_ffmpeg(
                build_command(source, output, audio, "none", [], windows, font),
                output,
            )
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def cue_windows(cues: list[Cue], duration: float) -> list[Window]:
    """Place each cue on the timeline and hold the last visible one to the end."""
    ordered = sorted(cues, key=lambda cue: (cue.start, cue.end))
    windows: list[Window] = []
    for index, cue in enumerate(ordered):
        start = max(0.0, float(cue.start))
        if start >= duration:
            continue
        end = float(cue.end)
        if index + 1 < len(ordered):
            end = min(end, float(ordered[index + 1].start))
        end = min(end, duration)
        if end <= start:
            continue
        gurmukhi = cue.gurmukhi.strip()
        english = cue.english.strip()
        if not gurmukhi and not english:
            continue
        windows.append(Window(start, end, gurmukhi, english, False))
    if windows:
        last = windows[-1]
        windows[-1] = Window(last.start, duration, last.gurmukhi, last.english, True)
    return windows


def select_audio_stream(streams: list[dict]) -> dict | None:
    """Prefer a stereo AAC stream. Otherwise use the first audio stream."""
    audio = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if not audio:
        return None
    for stream in audio:
        codec = str(stream.get("codec_name") or "").lower()
        if codec.startswith("aac") and _is_stereo(stream):
            return stream
    return audio[0]


def find_font() -> Path | None:
    if FONT_PATH:
        chosen = Path(FONT_PATH)
        if chosen.is_file():
            return chosen
        logger.warning("FONT_PATH does not point at a file: %s", FONT_PATH)
    for candidate in FONT_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


def burn_plan(
    windows: list[Window], font: Path | None, work_dir: Path
) -> tuple[str, list[Path]]:
    if not windows:
        return "none", []
    if font is None:
        logger.warning("No Gurmukhi font file found; writing the reel without burned subtitles")
        return "none", []
    try:
        return "pillow", write_pillow_cards(work_dir, windows, font)
    except Exception:
        logger.exception("Pillow could not draw subtitle cards; using ffmpeg drawtext")
        return "drawtext", []


def write_pillow_cards(work_dir: Path, windows: list[Window], font_path: Path) -> list[Path]:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise RuntimeError("Pillow is not installed") from exc

    cards: list[Path] = []
    for index, window in enumerate(windows):
        image = Image.new("RGBA", (WIDTH, CARD_HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            (36, 12, WIDTH - 36, CARD_HEIGHT - 12),
            radius=28,
            fill=(10, 12, 16, 176),
        )
        gurmukhi_font, english_font, gurmukhi_lines, english_lines = _fit_card_text(
            ImageFont, draw, window, font_path
        )
        _paint_lines(draw, gurmukhi_lines, english_lines, gurmukhi_font, english_font)
        path = work_dir / f"card_{index:02d}.png"
        image.save(path, "PNG")
        if not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError("Pillow did not write a subtitle card.")
        cards.append(path)
    return cards


def _fit_card_text(image_font, draw, window: Window, font_path: Path):
    max_gurmukhi = WIDTH - 150
    max_english = WIDTH - 170
    last = None
    for gurmukhi_size, english_size in ((62, 34), (54, 30), (46, 28), (40, 24)):
        gurmukhi_font = _load_font(image_font, font_path, gurmukhi_size)
        english_font = _load_font(image_font, font_path, english_size)
        gurmukhi_lines = _wrap(draw, window.gurmukhi, gurmukhi_font, max_gurmukhi)[:3]
        english_lines = _wrap(draw, window.english, english_font, max_english)[:3]
        block = _block_height(draw, gurmukhi_lines, english_lines, gurmukhi_font, english_font)
        last = (gurmukhi_font, english_font, gurmukhi_lines, english_lines)
        if block <= CARD_HEIGHT - 56:
            return last
    return last


def _load_font(image_font, font_path: Path, size: int):
    try:
        return image_font.truetype(str(font_path), size=size)
    except OSError:
        return image_font.truetype(str(font_path), size=size, index=0)


def _paint_lines(draw, gurmukhi_lines, english_lines, gurmukhi_font, english_font) -> None:
    gap = 16 if gurmukhi_lines and english_lines else 0
    block = _block_height(draw, gurmukhi_lines, english_lines, gurmukhi_font, english_font)
    top = max(24, (CARD_HEIGHT - block) / 2)
    cursor = top
    for line in gurmukhi_lines:
        draw.text(
            ((WIDTH - draw.textlength(line, font=gurmukhi_font)) / 2, cursor),
            line,
            font=gurmukhi_font,
            fill=(255, 255, 255, 255),
        )
        cursor += _line_height(draw, line, gurmukhi_font) + 6
    cursor += gap
    for line in english_lines:
        draw.text(
            ((WIDTH - draw.textlength(line, font=english_font)) / 2, cursor),
            line,
            font=english_font,
            fill=(228, 242, 255, 255),
        )
        cursor += _line_height(draw, line, english_font) + 4


def _block_height(draw, gurmukhi_lines, english_lines, gurmukhi_font, english_font) -> float:
    height = 0.0
    for line in gurmukhi_lines:
        height += _line_height(draw, line, gurmukhi_font) + 6
    if gurmukhi_lines and english_lines:
        height += 16
    for line in english_lines:
        height += _line_height(draw, line, english_font) + 4
    return height


def _line_height(draw, line: str, font) -> float:
    bbox = draw.textbbox((0, 0), line or " ", font=font)
    return float(bbox[3] - bbox[1])


def _wrap(draw, text: str, font, max_width: float) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        trial = word if not current else f"{current} {word}"
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
            continue
        if current:
            lines.append(current)
        if draw.textlength(word, font=font) <= max_width:
            current = word
            continue
        chunk = ""
        for character in word:
            trial_chunk = chunk + character
            if draw.textlength(trial_chunk, font=font) <= max_width:
                chunk = trial_chunk
            else:
                if chunk:
                    lines.append(chunk)
                chunk = character
        current = chunk
    if current:
        lines.append(current)
    return lines


def build_command(
    source: Path,
    output: Path,
    audio: dict | None,
    mode: str,
    cards: list[Path],
    windows: list[Window],
    font: Path | None,
) -> list[str]:
    command = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source),
    ]
    if mode == "pillow":
        for card in cards:
            command.extend(["-i", str(card)])

    graph = _filter_graph(mode, cards, windows, font)
    command.extend(["-filter_complex", graph, "-map", "[v]"])
    if audio is not None:
        # Map the selected stream itself so a stereo AAC track is not replaced
        # by another mix that happens to be first.
        command.extend(["-map", f"0:{int(audio['index'])}"])
    command.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "30",
        ]
    )
    if audio is not None:
        command.extend(["-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000"])
    command.extend(["-movflags", "+faststart", str(output)])
    return command


def _filter_graph(
    mode: str, cards: list[Path], windows: list[Window], font: Path | None
) -> str:
    parts = [
        "[0:v]split=2[vb][vs]",
        (
            "[vb]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,setsar=1,boxblur=22:3,eq=brightness=-0.08:saturation=1.12[bg]"
        ),
        (
            "[vs]scale=1000:1240:force_original_aspect_ratio=decrease,"
            "scale=trunc(iw/2)*2:trunc(ih/2)*2,eq=contrast=1.04:saturation=1.05,setsar=1[fg]"
        ),
        "[bg][fg]overlay=x=(W-w)/2:y=(1460-h)/2[base]",
    ]
    label = "base"
    if mode == "pillow":
        for index, window in enumerate(windows):
            parts.append(f"[{index + 1}:v]format=rgba[card{index}]")
            step = f"step{index}"
            parts.append(
                f"[{label}][card{index}]overlay=x=0:y={CARD_TOP}:enable='{_enable(window)}':eof_action=repeat[{step}]"
            )
            label = step
    elif mode == "drawtext" and font is not None:
        filters = []
        for window in windows:
            filters.extend(_drawtext_filters(window, font))
        if filters:
            parts.append(f"[base]{','.join(filters)}[painted]")
            label = "painted"
    parts.append(f"[{label}]fps=30,setsar=1,format=yuv420p[v]")
    return ";".join(parts)


def _drawtext_filters(window: Window, font: Path) -> list[str]:
    enable = _enable(window)
    fontfile = _escape_filter_path(font)
    filters = []
    if window.gurmukhi:
        filters.append(
            "drawtext="
            f"fontfile='{fontfile}':"
            f"text='{_escape_drawtext(window.gurmukhi)}':"
            "fontsize=58:fontcolor=white:"
            "borderw=3:bordercolor=0x101218@0.85:"
            "x=(w-text_w)/2:y=h-430:"
            f"enable='{enable}'"
        )
    if window.english:
        filters.append(
            "drawtext="
            f"fontfile='{fontfile}':"
            f"text='{_escape_drawtext(window.english)}':"
            "fontsize=34:fontcolor=0xE4F2FF:"
            "borderw=2:bordercolor=0x101218@0.85:"
            "x=(w-text_w)/2:y=h-300:"
            f"enable='{enable}'"
        )
    return filters


def _enable(window: Window) -> str:
    start = f"{window.start:.3f}"
    if window.hold:
        return f"gte(t\\,{start})"
    return f"between(t\\,{start}\\,{window.end:.3f})"


def _escape_filter_path(path: Path) -> str:
    text = str(path)
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", r"\'")


def _escape_drawtext(text: str) -> str:
    cleaned = " ".join(text.replace("\n", " ").split())
    return (
        cleaned.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", r"\'")
        .replace("%", r"\%")
        .replace(",", r"\,")
        .replace("[", r"\[")
        .replace("]", r"\]")
    )


def ffprobe(source: Path) -> dict:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=index,codec_type,codec_name,channels,channel_layout",
        "-of",
        "json",
        str(source),
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "ffprobe failed").strip()
        raise RuntimeError(detail[-2000:] or "ffprobe could not read that video.")
    try:
        return json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError("ffprobe returned something that was not JSON.") from exc


def media_duration(probe: dict) -> float:
    container = probe.get("format") or {}
    raw = container.get("duration")
    if raw:
        duration = float(raw)
        if duration > 0:
            return duration
    for stream in probe.get("streams") or []:
        if stream.get("codec_type") == "video" and stream.get("duration"):
            duration = float(stream["duration"])
            if duration > 0:
                return duration
    raise RuntimeError("Could not read the video duration.")


def run_ffmpeg(command: list[str], output: Path) -> None:
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        errors="replace",
        stdin=subprocess.DEVNULL,
        check=False,
    )
    if completed.returncode != 0:
        output.unlink(missing_ok=True)
        detail = (completed.stderr or completed.stdout or "ffmpeg failed").strip()
        raise RuntimeError(detail[-4000:] or "ffmpeg failed to render the reel.")
    if not output.is_file() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg finished without writing a reel.")


def _is_stereo(stream: dict) -> bool:
    channels = stream.get("channels")
    if channels == 2:
        return True
    layout = str(stream.get("channel_layout") or "").lower()
    return layout in {"stereo", "2.0"}
