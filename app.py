import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from threading import Thread, get_ident
from uuid import uuid4

from flask import Flask, abort, jsonify, render_template, request, send_file

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 250 * 1024 * 1024
SCRIPT = Path(__file__).resolve().with_name("finish.py")
MAX_HOOKS = 8
HOOK_SECONDS = 2.1
CAPTION_Y_MIN = 500
CAPTION_Y_MAX = 840
CAPTION_Y_DEFAULT = 760
PROCESS_TIMEOUT = 600
JOB_RETENTION = 2 * 60 * 60
JOB_ID = re.compile(r"[0-9a-f]{32}")
JOBS = Path(os.environ.get("VIDEO_JOB_DIR") or Path(tempfile.gettempdir()) / "video-finisher-jobs")
JOBS.mkdir(parents=True, exist_ok=True)
MEDIA_FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,flv,mp3,wav,aac,ogg,flac,aiff"


def save_media(upload, path):
    upload.save(path)
    # Keep playlists and other inputs that can reference external media out of finish.py.
    subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", MEDIA_FORMATS, path],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=10,
    )


def find_job(job_id):
    if not JOB_ID.fullmatch(job_id):
        abort(404)
    job = JOBS / job_id
    if not job.is_dir():
        abort(404)
    return job


def read_status(job):
    try:
        return json.loads((job / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_status(job, **status):
    temporary = job / f"status-{os.getpid()}-{get_ident()}.tmp"
    temporary.write_text(json.dumps(status), encoding="utf-8")
    temporary.replace(job / "status.json")


def cleanup_old_jobs():
    cutoff = time.time() - JOB_RETENTION
    for job in JOBS.iterdir():
        try:
            if job.is_dir() and job.stat().st_mtime < cutoff:
                shutil.rmtree(job, ignore_errors=True)
        except OSError:
            continue


def run_job(job, command):
    output = job / "finished.mp4"
    log = (job / "log.txt").open("wb")
    try:
        log.write(b"Starting video processing...\n")
        process = subprocess.Popen(
            command, cwd=job, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            start_new_session=True,
            env={**os.environ, "TMPDIR": str(job), "FFMPEG_LOGLEVEL": "info",
                 "FFMPEG_PRESET": os.environ.get("FFMPEG_PRESET", "veryfast")},
        )

        def copy_output():
            for chunk in iter(lambda: process.stdout.read(4096), b""):
                try:
                    log.write(chunk.replace(b"\r", b"\n"))
                    log.flush()
                except ValueError:
                    break

        reader = Thread(target=copy_output, daemon=True)
        reader.start()
        timed_out = False
        try:
            returncode = process.wait(timeout=PROCESS_TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(process.pid, signal.SIGKILL)
            returncode = process.wait()
        reader.join(timeout=5)

        if returncode or not output.is_file() or not output.stat().st_size:
            log.write(b"\n--- processing failed ---\n")
            log.flush()
            error = ("Processing exceeded 10 minutes. Try shorter clips." if timed_out else
                     "Could not process the uploads. Check that each clip plays and is a supported media file.")
            write_status(job, state="error", error=error)
            app.logger.warning("Video job %s failed", job.name)
        else:
            log.write(b"\n--- finished ---\n")
            log.flush()
            write_status(job, state="done", download=f"/api/jobs/{job.name}/video")
    except Exception:
        app.logger.exception("Video job %s crashed", job.name)
        write_status(job, state="error",
                     error="Could not process the uploads. Check that each clip plays and is a supported media file.")
    finally:
        log.close()


@app.get("/")
def index():
    return render_template(
        "index.html",
        max_hooks=MAX_HOOKS,
        caption_y_min=CAPTION_Y_MIN,
        caption_y_max=CAPTION_Y_MAX,
        caption_y_default=CAPTION_Y_DEFAULT,
    )


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Uploads must total less than 250 MB."), 413


@app.post("/api/finish")
def finish_video():
    hooks = request.files.getlist("hook")
    if not 1 <= len(hooks) <= MAX_HOOKS:
        return jsonify(error=f"Submit between 1 and {MAX_HOOKS} hooks."), 400
    if not all(upload.filename for upload in hooks):
        return jsonify(error="Choose a video file for each hook."), 400

    caption = request.form.get("caption", "").strip()
    if len(caption) > 500:
        return jsonify(error="The caption must be 500 characters or fewer."), 400
    try:
        caption_y = float(request.form.get("caption-y", CAPTION_Y_DEFAULT))
    except ValueError:
        return jsonify(error="Caption position must be a number."), 400
    if not CAPTION_Y_MIN <= caption_y <= CAPTION_Y_MAX:
        return jsonify(error=f"Caption position must be between {CAPTION_Y_MIN} and {CAPTION_Y_MAX}."), 400

    cleanup_old_jobs()
    job = JOBS / uuid4().hex
    job.mkdir()
    try:
        output = job / "finished.mp4"
        command = [sys.executable, "-u", str(SCRIPT), str(output)]
        for index, hook in enumerate(hooks, start=1):
            clip_path = job / f"hook-{index}"
            save_media(hook, clip_path)
            segment = f"{clip_path}:{HOOK_SECONDS}"
            sound = request.files.get(f"audio-{index}")
            if sound and sound.filename:
                audio_path = job / f"audio-{index}"
                save_media(sound, audio_path)
                segment += f":{audio_path}"
            command.append(segment)

        demo = request.files.get("demo")
        if demo and demo.filename:
            demo_path = job / "demo"
            save_media(demo, demo_path)
            command.extend(["--demo", str(demo_path)])
        if caption:
            caption_path = job / "caption.txt"
            caption_path.write_text(caption, encoding="utf-8")
            command.extend(["--caption", str(caption_path)])
        command.extend(["--caption-y", f"{caption_y:.0f}"])
        for option in ("caption-hook-only", "ai-tag"):
            if request.form.get(option) == "on":
                command.append(f"--{option}")

        write_status(job, state="running")
        Thread(target=run_job, args=(job, command), daemon=True).start()
        return jsonify(id=job.name), 202
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        shutil.rmtree(job, ignore_errors=True)
        return jsonify(error="Could not read an upload. Check that each clip plays and is a supported media file."), 422
    except BaseException:
        shutil.rmtree(job, ignore_errors=True)
        raise


@app.get("/api/jobs/<job_id>")
def job_status(job_id):
    job = find_job(job_id)
    status = read_status(job)
    if status is None:
        abort(404)
    try:
        offset = max(0, int(request.args.get("offset", 0)))
    except (TypeError, ValueError):
        offset = 0
    try:
        with (job / "log.txt").open("rb") as log:
            log.seek(offset)
            chunk = log.read(256 * 1024)
            offset = log.tell()
    except OSError:
        chunk = b""
    status["log"] = chunk.decode("utf-8", "replace")
    status["offset"] = offset
    return jsonify(status)


@app.get("/api/jobs/<job_id>/video")
def job_video(job_id):
    job = find_job(job_id)
    status = read_status(job) or {}
    output = job / "finished.mp4"
    if status.get("state") != "done" or not output.is_file():
        abort(404)
    return send_file(output, mimetype="video/mp4", download_name="finished.mp4", conditional=True)
