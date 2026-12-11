FROM python:3.13-slim-bookworm

ENV PYTHONUNBUFFERED=1
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --create-home --home-dir /home/video-finisher video-finisher

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py finish.py ./
COPY templates/ templates/
COPY static/ static/
COPY fonts/ fonts/

USER video-finisher
EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "900", "app:app"]
