import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from flask import Flask, jsonify, render_template, request, send_file

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 250 * 1024 * 1024
SCRIPT = Path(__file__).resolve().with_name("finish.py")
MAX_HOOKS = 8
PROCESS_TIMEOUT = 600
MEDIA_FORMATS = "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,flv,mp3,wav,aac,ogg,flac,aiff"


def save_media(upload, path):
    upload.save(path)
    # Keep playlists and other inputs that can reference external media out of finish.py.
    subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", MEDIA_FORMATS, path],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=10,
    )


@app.get("/")
def index():
    return render_template("index.html", max_hooks=MAX_HOOKS)


@app.errorhandler(413)
def too_large(_error):
    return jsonify(error="Uploads must total less than 250 MB."), 413


@app.post("/api/finish")
def finish_video():
    hooks = request.files.getlist("hook")
    lengths = request.form.getlist("length")
    if not 1 <= len(hooks) <= MAX_HOOKS or len(hooks) != len(lengths):
        return jsonify(error=f"Submit between 1 and {MAX_HOOKS} hooks with a trim length for each."), 400
    if not all(upload.filename for upload in hooks):
        return jsonify(error="Choose a video file for each hook."), 400
    try:
        lengths = [float(length) for length in lengths]
    except ValueError:
        return jsonify(error="Trim lengths must be numbers."), 400
    if not all(math.isfinite(length) and 0.1 <= length <= 60 for length in lengths):
        return jsonify(error="Trim lengths must be between 0.1 and 60 seconds."), 400

    caption = request.form.get("caption", "").strip()
    if len(caption) > 500:
        return jsonify(error="The caption must be 500 characters or fewer."), 400

    job = tempfile.TemporaryDirectory(prefix="video-job-")
    work = Path(job.name)
    response = None
    try:
        output = work / "finished.mp4"
        command = [sys.executable, str(SCRIPT), str(output)]
        for index, (hook, length) in enumerate(zip(hooks, lengths), start=1):
            clip_path = work / f"hook-{index}"
            save_media(hook, clip_path)
            segment = f"{clip_path}:{length}"
            sound = request.files.get(f"audio-{index}")
            if sound and sound.filename:
                audio_path = work / f"audio-{index}"
                save_media(sound, audio_path)
                segment += f":{audio_path}"
            command.append(segment)

        demo = request.files.get("demo")
        if demo and demo.filename:
            demo_path = work / "demo"
            save_media(demo, demo_path)
            command.extend(["--demo", str(demo_path)])
        if caption:
            caption_path = work / "caption.txt"
            caption_path.write_text(caption, encoding="utf-8")
            command.extend(["--caption", str(caption_path)])
        for option in ("caption-hook-only", "ai-tag"):
            if request.form.get(option) == "on":
                command.append(f"--{option}")

        with subprocess.Popen(command, cwd=work, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                              text=True, errors="replace", start_new_session=True,
                              env={**os.environ, "TMPDIR": str(work)}) as process:
            try:
                _, stderr = process.communicate(timeout=PROCESS_TIMEOUT)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
                return jsonify(error="Processing exceeded 10 minutes. Try shorter clips."), 504
            if process.returncode or not output.is_file() or not output.stat().st_size:
                app.logger.warning("Video processing failed: %s", stderr.strip())
                return jsonify(error="Could not process the uploads. Check that each clip plays and is a supported media file."), 422

        response = send_file(output, mimetype="video/mp4", as_attachment=True,
                             download_name="finished.mp4", conditional=False)
        response.direct_passthrough = False
        response.call_on_close(job.cleanup)
        return response
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return jsonify(error="Could not read an upload. Check that each clip plays and is a supported media file."), 422
    finally:
        if response is None:
            job.cleanup()
