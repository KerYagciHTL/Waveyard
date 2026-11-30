FROM denoland/deno:bin AS deno

FROM python:3.12-slim

# ffmpeg converts/tags audio and covers; deno is the JS runtime yt-dlp needs for YouTube.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=deno /deno /usr/local/bin/deno

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY waveyard ./waveyard

ENV PYTHONUNBUFFERED=1 HOME=/data
EXPOSE 8000
CMD ["uvicorn", "waveyard.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
