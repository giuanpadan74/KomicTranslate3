# KomicTranslate3 Web — headless image for Linux servers (Hetzner, etc.)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    QT_QPA_PLATFORM=offscreen \
    KT3_WEB_DATA=/data/kt3

RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
        libegl1 \
        libdbus-1-3 \
        libfontconfig1 \
        libxkbcommon0 \
        fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY webapp/requirements.txt ./webapp-requirements.txt
RUN pip install --no-cache-dir -r webapp-requirements.txt

COPY . .
RUN mkdir -p /data/kt3

EXPOSE 8000
CMD ["uvicorn", "webapp.app:app", "--host", "0.0.0.0", "--port", "8000"]
