# HyperFrames hook → demo

A [HyperFrames](https://hyperframes.heygen.com) composition for a 9:16 social video:

1. The hook is graded with the same FFmpeg filters as the finisher and cut to **2.1s**.
2. Its caption is drawn in **TikTok Sans Black** inside TikTok's 9:16 safe area.
3. The demo starts at 2.1s and plays for its full length.

Requires Node.js 22.19+, Python 3.10+ (for the preparation script), FFmpeg and FFprobe. HyperFrames can manage its own Chrome.

## Try the sample

```sh
npm run sample
npm run check
npm run render
```

`npm run sample` creates placeholder footage, grades the hook, writes `assets/hook.mp4`,
`assets/demo.mp4`, `assets/content.js`, and generates `index.html` from
`index.template`.

## Use your own footage

```sh
python3 scripts/prepare.py \
  --hook /path/to/hook.mp4 \
  --demo /path/to/demo.mp4 \
  --caption /path/to/caption.txt
```

Add `--ai-tag` to put a small AI badge in the hook's safe area. The caption is optional;
each input line is wrapped at 34 characters and kept inside TikTok's safe zone.

Then:

```sh
npm run check     # lint, runtime, layout, contrast, and --safe-zone tiktok
npm run snapshot  # PNGs at 1s and 2.5s
npm run render
```

The render is written under `renders/`.

## What is generated

- `assets/hook.mp4` — 2.1s, 1080x1920, 30fps, graded with the finisher's saturation,
  contrast, film-grain, and sharpening filters.
- `assets/demo.mp4` — 1080x1920, 30fps, full length.
- `assets/content.js` — wrapped caption lines and caption size.
- `index.html` — timing values from the generated assets (do not edit; edit
  `index.template`).

Safe-area geometry is TikTok's clear area from HyperFrames, scaled to 1080x1920:
the upper band is x 120–960 and y 240–840; below y 840 the right edge steps in to 780.
The caption block is bottom-aligned at y 740 inside the upper band.

## Files

```text
index.template                 Root composition template
index.html                     Generated root composition
compositions/hook-caption.html Caption sub-composition (TikTok safe area)
scripts/prepare.py             FFmpeg grade/trim + timing + caption generation
scripts/make_samples.py        Placeholder hook/demo generator
```
