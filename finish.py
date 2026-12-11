#!/usr/bin/env python3
"""Finish reaction hooks into a ready-to-post vertical video.

Usage:
  python3 finish.py out.mp4 --caption caption.txt hook1.mp4:2.8 hook2.mp4:3.0:sound.mp4 --demo demo.mp4

  hook.mp4:LEN[:AUDIO]   Trim to LEN seconds; use AUDIO from second zero, or silence.
  --caption FILE         Burn in a UTF-8 caption near the top. Long lines wrap; emoji are removed.
  --demo FILE            Append your app demo, with its own sound.
  --caption-hook-only    Show the caption only over the hooks.
  --ai-tag               Put a small AI tag in the corner of the hooks.

Requires ffmpeg and ffprobe on PATH.
"""

import argparse
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import textwrap

FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]
PORTRAIT = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30"
GRADE = PORTRAIT + ",eq=saturation=0.96:contrast=1.02,noise=c0s=5:c0f=t+u:c1s=2:c1f=t,unsharp=3:3:0.2,format=yuv420p"
PLAIN = PORTRAIT + ",format=yuv420p"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
FFMPEG = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-filter_threads", "2"]
ENCODE = ["-c:v", "libx264", "-threads:v", "2"]
PART_ENCODING = ENCODE + ["-crf", "18", "-c:a", "aac", "-ar", "44100", "-ac", "2"]
SILENCE = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
# Uploaded inputs must be self-contained media, not playlists or concat scripts.
UPLOAD_INPUT = [
    "-protocol_whitelist", "file",
    "-format_whitelist", "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,flv,mp3,wav,aac,ogg,flac,aiff",
]


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise SystemExit(f"{cmd[0]} failed: {result.stderr.strip()[-800:]}")
    return result.stdout.strip()


def input_options():
    return UPLOAD_INPUT if os.environ.get("FINISH_UPLOADS") == "1" else []


def probe(path, *options):
    return run(["ffprobe", "-v", "error", *input_options(), *options, "-of", "csv=p=0", path])


def duration(path):
    for options in (("-select_streams", "V:0", "-show_entries", "stream=duration"),
                    ("-show_entries", "format=duration")):
        try:
            length = float(probe(path, *options))
        except ValueError:
            continue
        if math.isfinite(length) and length > 0:
            return length
    raise SystemExit(f"Can't read the duration of {Path(path).name}.")


def has_audio(path):
    return bool(probe(path, "-select_streams", "a:0", "-show_entries", "stream=index"))


def parse_seg(segment):
    # Find the length without breaking Windows drive letters.
    parts = segment.split(":")
    for i in range(1, len(parts)):
        try:
            length = float(parts[i])
        except ValueError:
            continue
        if math.isfinite(length) and length > 0:
            return ":".join(parts[:i]), length, ":".join(parts[i + 1:]) or None
        break
    raise argparse.ArgumentTypeError("Use a positive trim length, like hook.mp4:2.8.")


def finish(args, work):
    font = next((font for font in FONTS if Path(font).is_file()), None)
    parts = []
    hook_len = 0
    for index, (clip, length, audio) in enumerate(args.hooks):
        length = min(length, duration(clip))
        hook_len += length
        part = work / f"p{index}.mp4"
        source = [*input_options(), "-i", audio] if audio and has_audio(audio) else SILENCE
        grade = GRADE
        if args.ai_tag and font:
            grade += (f",drawbox=x=40:y=60:w=104:h=62:color=black@0.55:t=fill,"
                      f"drawtext=fontfile='{font}':text=AI:fontsize=40:fontcolor=white:x=40+(104-tw)/2:y=60+(62-th)/2")
        run([*FFMPEG, *input_options(), "-i", clip, *source, "-map", "0:V:0", "-map", "1:a:0",
             "-t", f"{length:.3f}", "-shortest", "-vf", grade, "-af",
             f"apad,afade=t=in:d=0.04,afade=t=out:st={max(length - 0.05, 0):.3f}:d=0.05",
             *PART_ENCODING, part])
        parts.append(part)

    if args.demo:
        part = work / "demo.mp4"
        cmd = [*FFMPEG, *input_options(), "-i", args.demo]
        if has_audio(args.demo):
            cmd += ["-map", "0:V:0", "-map", "0:a:0"]
        else:
            cmd += [*SILENCE, "-map", "0:V:0", "-map", "1:a:0"]
        run([*cmd, "-t", f"{duration(args.demo):.3f}", "-shortest", "-vf", PLAIN,
             "-af", "apad", *PART_ENCODING, part])
        parts.append(part)

    listing = work / "list.txt"
    listing.write_text("".join(f"file '{part.name}'\n" for part in parts), encoding="utf-8")
    joined = work / "joined.mp4"
    run([*FFMPEG, "-f", "concat", "-i", listing, "-c", "copy", joined])

    captioned = joined
    if args.caption:
        raw = EMOJI.sub("", Path(args.caption).read_text(encoding="utf-8"))
        lines = [wrapped for line in raw.splitlines() for wrapped in textwrap.wrap(line.strip(), 31)]
        if lines:
            if not font:
                raise SystemExit("No bold font found. Install DejaVu Sans Bold or edit FONTS.")
            enable = f":enable='lt(t,{hook_len:.2f})'" if args.caption_hook_only else ""
            draws = []
            for index, line in enumerate(lines):
                textfile = work / f"cap{index}.txt"
                textfile.write_text(line, encoding="utf-8")
                draws.append(f"drawtext=fontfile='{font}':textfile='{textfile}':expansion=none:fontsize=58:"
                             f"fontcolor=white:borderw=5:bordercolor=black:x=(w-tw)/2:y=h*0.16+{index * 76}{enable}")
            captioned = work / "captioned.mp4"
            run([*FFMPEG, "-i", joined, "-vf", ",".join(draws), *ENCODE, "-crf", "20",
                 "-c:a", "copy", captioned])

    run([*FFMPEG, "-i", captioned, *ENCODE, "-b:v", "4000k", "-maxrate", "4500k",
         "-bufsize", "8000k", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", args.output])
    print(f"done: {args.output} (hooks {hook_len:.1f}s)")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output")
    parser.add_argument("hooks", nargs="+", type=parse_seg)
    parser.add_argument("--caption")
    parser.add_argument("--demo")
    parser.add_argument("--caption-hook-only", action="store_true")
    parser.add_argument("--ai-tag", action="store_true")
    args = parser.parse_intermixed_args()
    with tempfile.TemporaryDirectory(prefix="finish-") as directory:
        finish(args, Path(directory))


if __name__ == "__main__":
    main()
