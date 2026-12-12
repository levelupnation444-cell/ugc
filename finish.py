#!/usr/bin/env python3
"""Finish AI reaction hooks into a ready-to-post vertical video.

What it does, in order:
  1. Trims each AI hook to the length you give (the model usually adds a few frames at the end).
  2. Grades it like a phone video: 1080x1920, 30 fps, a little less saturation, film grain, light sharpening.
  3. Puts audio under it (a sound you own, the reference clip you filmed, or silence).
  4. Joins the hooks one after another, then your app demo with a hard cut.
  5. Burns the caption in TikTok style (white, black outline). It stays on through the demo,
     like the originals do. Use --caption-hook-only if your demo already has text in that spot.
  6. Re-encodes a second time at 4 Mbps so it looks like a re-uploaded phone video.

Usage:
  python3 finish.py out.mp4 --caption caption.txt hook1.mp4:2.8 hook2.mp4:3.0:sound.mp4 --demo demo.mp4

  hook.mp4:LEN[:AUDIO]   LEN = seconds to keep (2 to 3 is the sweet spot). AUDIO = any file with sound,
                         read from second 0. Leave AUDIO out for silence.
  --caption FILE         the caption, 2 or 3 short lines. Long lines are wrapped for you.
                         Emoji can't be drawn by ffmpeg: add them in TikTok's text tool or any editing app instead.
  --caption-y PX         bottom of the caption block, 500..840 in 1080x1920 pixels (default 760).
  --demo FILE            your app demo, with its own sound. Added after the hooks.
  --caption-hook-only    show the caption only over the hooks.
  --ai-tag               put a small "AI" tag in the corner of the hooks (recommended when you share the video
                         outside your own ad account).

Needs ffmpeg and ffprobe on your PATH.
"""
import os, re, subprocess, sys, tempfile, textwrap

LOGLEVEL = os.environ.get("FFMPEG_LOGLEVEL", "error")
PRESET = os.environ.get("FFMPEG_PRESET", "medium")
FFMPEG = ["ffmpeg", "-v", LOGLEVEL, "-nostdin", "-y"]
if LOGLEVEL != "error":
    FFMPEG += ["-stats", "-stats_period", "1"]
X264 = ["-c:v", "libx264", "-preset", PRESET]

FONTS = [
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "TikTokSans36pt-Black.ttf"),  # bundled
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",            # macOS
    "/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf",       # Linux (ttf-mscorefonts)
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",         # Linux fallback
    "C:/Windows/Fonts/arialbd.ttf",                                 # Windows
]
GRADE = ("scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,"
         "eq=saturation=0.96:contrast=1.02,noise=c0s=5:c0f=t+u:c1s=2:c1f=t,unsharp=3:3:0.2,format=yuv420p")
PLAIN = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p"
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
# TikTok's 9:16 clear area, scaled to 1080x1920. Above y=840 it spans x=120..960;
# below that, the right edge steps in to x=780 for the platform's action buttons.
# Captions stay in the upper band so the full 840px width is usable.
SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, SAFE_BOTTOM = 120, 960, 240, 760
SAFE_AREA_BOTTOM = 840
CAPTION_SIZE, CAPTION_STEP, CAPTION_WRAP = 51, 65, 34


def fail(msg):
    sys.exit(f"error: {msg}\nrun with --help for usage")


def run(cmd):
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    tail = b""
    while chunk := p.stderr.read(4096):
        tail = (tail + chunk)[-4000:]
        sys.stderr.buffer.write(chunk.replace(b"\r", b"\n"))
        sys.stderr.buffer.flush()
    if p.wait() != 0:
        fail(f"ffmpeg failed:\n{tail.decode(errors='replace').strip()[-800:]}")


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        fail(f"can't read {path}")


def has_audio(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return bool(r.stdout.strip())


def parse_seg(seg):
    # file:LEN[:AUDIO], safe for Windows paths like C:\clips\a.mp4:2.8:C:\s.mp4
    parts = seg.split(":")
    for i in range(1, len(parts)):
        try:
            length = float(parts[i])
        except ValueError:
            continue
        clip, audio = ":".join(parts[:i]), ":".join(parts[i + 1:]) or None
        return clip, length, audio
    fail(f"'{seg}' needs a length, like hook.mp4:2.8")


def main(argv):
    if not argv or "-h" in argv or "--help" in argv:
        print(__doc__); return
    out, rest = argv[0], argv[1:]
    caption = demo = None
    caption_y = SAFE_BOTTOM
    hook_only = ai_tag = False
    segs, i = [], 0
    while i < len(rest):
        a = rest[i]
        if a in ("--caption", "--demo"):
            if i + 1 >= len(rest): fail(f"{a} needs a file")
            if a == "--caption": caption = rest[i + 1]
            else: demo = rest[i + 1]
            i += 2
        elif a == "--caption-y":
            if i + 1 >= len(rest): fail("--caption-y needs a number")
            try:
                caption_y = float(rest[i + 1])
            except ValueError:
                fail("--caption-y needs a number")
            i += 2
        elif a == "--caption-hook-only": hook_only = True; i += 1
        elif a == "--ai-tag": ai_tag = True; i += 1
        else: segs.append(a); i += 1
    if not segs: fail("add at least one hook, like hook.mp4:2.8")
    if not 500 <= caption_y <= SAFE_AREA_BOTTOM:
        fail(f"--caption-y must be between 500 and {SAFE_AREA_BOTTOM}")
    for f in [caption, demo]:
        if f and not os.path.exists(f): fail(f"file not found: {f}")

    tmp = tempfile.mkdtemp()
    parts, hook_len = [], 0.0
    for n, seg in enumerate(segs):
        clip, length, audio = parse_seg(seg)
        for f in [clip, audio]:
            if f and not os.path.exists(f): fail(f"file not found: {f}")
        real = duration(clip)
        if length > real + 0.01:
            print(f"note: {clip} is only {real:.2f}s, using that instead of {length}s")
            length = real
        hook_len += length
        part = f"{tmp}/p{n}.mp4"
        cmd = [*FFMPEG, "-i", clip]
        if audio and has_audio(audio):
            cmd += ["-i", audio, "-map", "0:v", "-map", "1:a"]
        else:
            if audio: print(f"note: {audio} has no sound, using silence")
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v", "-map", "1:a"]
        vf = GRADE
        if ai_tag:
            font = next((f for f in FONTS if os.path.exists(f)), None)
            if font:
                vf += (f",drawbox=x={SAFE_LEFT}:y=260:w=104:h=62:color=black@0.55:t=fill,"
                       f"drawtext=fontfile='{font}':text=AI:fontsize=40:fontcolor=white:"
                       f"x={SAFE_LEFT}+(104-tw)/2:y=260+(62-th)/2")
        cmd += ["-t", f"{length:.3f}", "-vf", vf,
                "-af", f"afade=t=in:d=0.04,afade=t=out:st={max(length - 0.05, 0):.3f}:d=0.05",
                *X264, "-crf", "18", "-c:a", "aac", "-ar", "44100", "-ac", "2", part]
        run(cmd)
        parts.append(part)

    if demo:
        part = f"{tmp}/demo.mp4"
        cmd = [*FFMPEG, "-i", demo]
        if not has_audio(demo):
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-map", "0:v", "-map", "1:a"]
        cmd += ["-vf", PLAIN, *X264, "-crf", "18", "-c:a", "aac", "-ar", "44100", "-ac", "2", part]
        run(cmd)
        parts.append(part)

    listing = f"{tmp}/list.txt"
    with open(listing, "w") as f:
        f.writelines(f"file '{p}'\n" for p in parts)
    joined = f"{tmp}/joined.mp4"
    run([*FFMPEG, "-f", "concat", "-safe", "0", "-i", listing, "-c", "copy", joined])

    captioned = joined
    if caption:
        font = next((f for f in FONTS if os.path.exists(f)), None)
        if not font: fail("no bold font found, edit FONTS at the top of this file")
        raw = open(caption, encoding="utf-8").read()
        if EMOJI.search(raw):
            print("note: emoji removed from the caption (ffmpeg can't draw them), add them in your editor's text tool")
        lines = []
        for line in raw.strip().split("\n"):
            line = EMOJI.sub("", line).strip()
            if line: lines += textwrap.wrap(line, CAPTION_WRAP)
        if lines:
            size, step = CAPTION_SIZE, CAPTION_STEP
            height = size + (len(lines) - 1) * step
            available = caption_y - SAFE_TOP
            if height > available:
                scale = available / height
                size = max(24, int(size * scale))
                step = max(size + 6, int(step * scale))
                height = size + (len(lines) - 1) * step
            start = max(SAFE_TOP, caption_y - height)
            enable = f":enable='lt(t,{hook_len:.2f})'" if hook_only else ""
            draws = []
            for k, line in enumerate(lines):
                tf = f"{tmp}/cap{k}.txt"
                open(tf, "w", encoding="utf-8").write(line)
                draws.append(f"drawtext=fontfile='{font}':textfile='{tf}':expansion=none:fontsize={size}:"
                             f"fontcolor=white:borderw=6:bordercolor=black:shadowcolor=black@0.45:shadowx=4:shadowy=5:"
                             f"x=(w-tw)/2:y={start + k * step}{enable}")
            captioned = f"{tmp}/captioned.mp4"
            run([*FFMPEG, "-i", joined, "-vf", ",".join(draws), *X264, "-crf", "20",
                 "-c:a", "copy", captioned])

    run([*FFMPEG, "-i", captioned, *X264, "-b:v", "4000k", "-maxrate", "4500k",
         "-bufsize", "8000k", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out])
    print(f"done: {out}  (hooks {hook_len:.1f}s)")


if __name__ == "__main__":
    main(sys.argv[1:])
