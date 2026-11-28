# Shabad Reel Maker

Upload a video, place Gurmukhi lines and English meanings on a timeline you set yourself, and render an Instagram-style vertical reel (1080×1920).

**Live site:** https://ca-shabad-reel-maker-dev-8912.blueriver-d8c120f3.centralindia.azurecontainerapps.io

## Run locally

From this directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env
uvicorn src.main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

Open http://127.0.0.1:8000

`ffmpeg` and `ffprobe` must be installed and on your PATH (`brew install ffmpeg` on a Mac). The app does not invent a video if they are missing. Liveness is `GET /healthz`. Readiness is `GET /readyz` (ffmpeg, ffprobe, and a writable jobs directory).

Subtitle cards use Pillow with a Gurmukhi-capable font. Mukta Mahee is a good choice: set `FONT_PATH`, or leave `_shabad/fonts/MuktaMahee.ttc` where it is. If Pillow cannot draw that font, the renderer falls back to ffmpeg `drawtext` when the font file exists, and still writes the reel.

You can also start it with `python src/main.py`, which binds `0.0.0.0` and `PORT` (default 8000).

## Production

```bash
gunicorn -w 4 -k uvicorn.workers.UvicornWorker src.main:app --bind "0.0.0.0:${PORT:-8000}"
```

## Environment

| Variable | Purpose |
| --- | --- |
| `PORT` | HTTP port. Default `8000`. |
| `DATA_DIR` | Directory for job JSON, uploads, and rendered reels. Default `data`. |
| `MAX_UPLOAD_MB` | Upload limit in megabytes. Default `200`. |

Each job is a JSON file in `DATA_DIR/jobs` with `id`, `status` (`queued`, `rendering`, `done`, or `failed`), `original_filename`, `cues` (`start`, `end`, `gurmukhi`, `english`), `output_path`, and `error`.
