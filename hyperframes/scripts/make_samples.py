#!/usr/bin/env python3
"""Create small placeholder clips so the project renders before real footage is added."""

from pathlib import Path
import subprocess

PROJECT = Path(__file__).resolve().parents[1]
SAMPLES = PROJECT / "samples"
SAMPLES.mkdir(exist_ok=True)


def make(path: Path, source: str, seconds: float) -> None:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-y",
         "-f", "lavfi", "-i", source,
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
         "-t", str(seconds), "-map", "0:v:0", "-map", "1:a:0",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
        check=True,
    )


make(SAMPLES / "hook.mp4", "testsrc2=s=1080x1920:r=30", 3)
make(SAMPLES / "demo.mp4", "color=#38506a:s=1080x1920:r=30", 2)
(SAMPLES / "caption.txt").write_text(
    "you’re telling me I can know if my\nvideo will GO VIRAL BEFORE\nPOSTING?",
    encoding="utf-8",
)
print("wrote samples/hook.mp4, samples/demo.mp4 and samples/caption.txt")
