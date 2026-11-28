FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000 \
    DATA_DIR=/var/app/data \
    MAX_UPLOAD_MB=200 \
    FONT_PATH=/usr/share/fonts/truetype/noto/NotoSansGurmukhi-Regular.ttf

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-noto-core \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system app \
    && useradd --system --gid app --create-home --home-dir /home/app app \
    && mkdir -p /var/app/data \
    && chown -R app:app /var/app

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --only-binary=Pillow -r requirements.txt

COPY src ./src

USER app

EXPOSE 8000

CMD ["gunicorn", "-w", "2", "-k", "uvicorn.workers.UvicornWorker", "src.main:app", "--bind", "0.0.0.0:8000"]
