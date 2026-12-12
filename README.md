# Video Finisher

```sh
docker compose up --build
```

Open [http://localhost:18080](http://localhost:18080). Choose a hook video and click **Finish video**. The hook is graded with the phone-video filters, cut to **2.1 seconds**, and your demo plays after it. When processing completes, preview the result with the TikTok safe-area guide or download `finished.mp4`.

In Coolify, assign your domain to the `video-finisher` service. Enter `https://your-domain.example:8000` in the domain setting so Coolify routes to container port `8000`; visit `https://your-domain.example` in your browser.

You can add up to eight hooks in playback order, supply replacement audio per hook, and append a demo with its original sound. Hooks without replacement audio are silent. The caption and AI tag are optional. Captions stay inside TikTok's 9:16 safe area, and the preview can show that boundary. A slider sets the caption height and saves the choice in the browser's local storage. The app accepts up to 250 MB of uploads per request and allows up to 10 minutes for processing.

Processing runs as a background job, and the page streams FFmpeg's log while it works. Finished jobs stay available under the server's temporary directory for two hours, then are removed automatically.

The web app encodes with x264's `veryfast` preset, which is roughly 3–4× faster than the script's default `medium` preset. Set `FFMPEG_PRESET` on the container (for example to `medium` or `faster`) to change it. FFmpeg runs on CPU, so long clips still need several minutes on a small server.

The backend runs `finish.py` with FFmpeg. Captions use the bundled TikTok Sans Black font (`fonts/`, SIL Open Font License). The script also works from the terminal if `ffmpeg` and `ffprobe` are installed:

```sh
python3 finish.py finished.mp4 hook.mp4:2.8 --caption caption.txt --demo demo.mp4
```

## HyperFrames composition

A standalone [HyperFrames](https://hyperframes.heygen.com) project lives in `hyperframes/`. It renders a 2.1s graded hook, a safe-area TikTok Sans caption, and the demo that follows. See [`hyperframes/README.md`](hyperframes/README.md); the quickest path is:

```sh
cd hyperframes
npm run sample
npm run check
npm run render
```
