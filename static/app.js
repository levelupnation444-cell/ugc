const form = document.querySelector("#finish-form");
const controls = document.querySelector("#controls");
const hooks = document.querySelector("#hooks");
const template = document.querySelector("#hook-template");
const addHookButton = document.querySelector("#add-hook");
const status = document.querySelector("#status");
const progressPanel = document.querySelector("#progress-panel");
const progress = document.querySelector("#progress");
const progressPercent = document.querySelector("#progress-percent");
const logPanel = document.querySelector("#log-panel");
const log = document.querySelector("#log");
const result = document.querySelector("#result");
const preview = document.querySelector("#preview");
const download = document.querySelector("#download");
const safeArea = document.querySelector("#safe-area");
const showSafeArea = document.querySelector("#show-safe-area");
const captionInput = document.querySelector('textarea[name="caption"]');
const captionY = document.querySelector("#caption-y");
const captionYValue = document.querySelector("#caption-y-value");
const captionPreviewText = document.querySelector("#caption-preview-text");
const captionPreviewVideo = document.querySelector("#caption-preview-video");
const resetCaptionY = document.querySelector("#reset-caption-y");
const CAPTION_Y_KEY = "videoFinisher.captionY";
let previewVideoUrl;
const SAMPLE_CAPTION = [
  "you’re telling me I can know if my",
  "video will GO VIRAL BEFORE",
  "POSTING?",
];
const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

function clampCaptionY(value) {
  const number = Math.round(Number(value) / 5) * 5;
  return Math.min(Number(captionY.max), Math.max(Number(captionY.min), number));
}

function previewCaptionLines() {
  const entered = captionInput.value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  return (entered.length ? entered : SAMPLE_CAPTION)
    .slice(0, 3)
    .map((line) => (line.length > 34 ? `${line.slice(0, 33)}…` : line));
}

function updateCaptionPreview() {
  captionPreviewText.replaceChildren(
    ...previewCaptionLines().map((line) => {
      const element = document.createElement("div");
      element.textContent = line;
      return element;
    }),
  );
}

function refreshHookPreview() {
  const input = Array.from(hooks.querySelectorAll('input[name="hook"]')).find(
    (element) => element.files?.length,
  );
  if (previewVideoUrl) {
    URL.revokeObjectURL(previewVideoUrl);
    previewVideoUrl = undefined;
  }
  if (!input) {
    captionPreviewVideo.hidden = true;
    captionPreviewVideo.removeAttribute("src");
    captionPreviewVideo.load();
    return;
  }
  previewVideoUrl = URL.createObjectURL(input.files[0]);
  captionPreviewVideo.hidden = false;
  captionPreviewVideo.src = previewVideoUrl;
  captionPreviewVideo.load();
  captionPreviewVideo.addEventListener(
    "loadeddata",
    () => {
      captionPreviewVideo.currentTime = Math.min(0.4, (captionPreviewVideo.duration || 1) / 2);
    },
    { once: true },
  );
}

function applyCaptionY(value, persist) {
  const position = clampCaptionY(value);
  if (!Number.isFinite(position)) return;
  captionY.value = String(position);
  captionYValue.textContent = String(position);
  captionPreviewText.style.bottom = `${1920 - position}px`;
  updateCaptionPreview();
  if (persist) {
    try {
      localStorage.setItem(CAPTION_Y_KEY, String(position));
    } catch {
      // Private browsing can reject localStorage; the slider still works.
    }
  }
}

try {
  const saved = localStorage.getItem(CAPTION_Y_KEY);
  applyCaptionY(saved ?? captionY.value, false);
} catch {
  applyCaptionY(captionY.value, false);
}

captionY.addEventListener("input", () => applyCaptionY(captionY.value, true));
captionInput.addEventListener("input", updateCaptionPreview);
resetCaptionY.addEventListener("click", () => applyCaptionY(captionY.defaultValue, true));
hooks.addEventListener("change", (event) => {
  if (event.target.matches('input[name="hook"]')) refreshHookPreview();
});
captionPreviewVideo.addEventListener("error", () => {
  captionPreviewVideo.hidden = true;
});

function updateHooks() {
  const count = hooks.children.length;
  Array.from(hooks.children).forEach((hook, index) => {
    const number = index + 1;
    hook.querySelector("h2").textContent = `Hook ${number}`;
    hook.querySelector(".audio").name = `audio-${number}`;
    const remove = hook.querySelector(".remove");
    remove.hidden = count === 1;
    remove.setAttribute("aria-label", `Remove hook ${number}`);
  });
  addHookButton.disabled = count >= Number(form.dataset.maxHooks);
}

function addHook() {
  const hook = template.content.firstElementChild.cloneNode(true);
  hook.querySelector(".remove").addEventListener("click", () => {
    hook.remove();
    updateHooks();
    refreshHookPreview();
    addHookButton.focus();
  });
  hooks.append(hook);
  updateHooks();
  return hook.querySelector('input[name="hook"]');
}

addHookButton.addEventListener("click", () => addHook().focus());
addHook();

showSafeArea.addEventListener("change", () => {
  safeArea.hidden = !showSafeArea.checked;
});

function showPhase(message) {
  status.textContent = message;
  progress.removeAttribute("value");
  progressPercent.textContent = "";
}

function updateProgress(event) {
  if (event.lengthComputable && event.total > 0) {
    const percent = Math.round(100 * event.loaded / event.total);
    progress.value = percent;
    progressPercent.textContent = `${percent}%`;
  }
}

function appendLog(text) {
  if (!text) return;
  const pinned = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
  log.textContent += text;
  if (pinned || log.scrollHeight <= log.clientHeight) log.scrollTop = log.scrollHeight;
}

function uploadVideo(body) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", form.action);
    request.responseType = "json";
    request.upload.addEventListener("progress", updateProgress);
    request.upload.addEventListener("load", () => showPhase("Reading the uploads…"));
    request.addEventListener("error", () => reject(new Error("Connection lost. Try uploading again.")));
    request.addEventListener("load", () => {
      if (request.status === 202 && request.response?.id) {
        resolve(request.response.id);
      } else {
        reject(new Error(request.response?.error || `The server returned an error (${request.status}).`));
      }
    });
    request.send(body);
  });
}

async function followJob(id) {
  const endpoint = `/api/jobs/${id}`;
  let offset = 0;
  let failures = 0;
  for (;;) {
    let job;
    try {
      const response = await fetch(`${endpoint}?offset=${offset}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Could not read the job status (${response.status}).`);
      job = await response.json();
      failures = 0;
    } catch (error) {
      if (++failures >= 4) throw error;
      await wait(700);
      continue;
    }
    appendLog(job.log);
    offset = job.offset;
    if (job.state === "done") return job.download;
    if (job.state === "error") throw new Error(job.error || "Processing failed.");
    await wait(700);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = new FormData(form);
  controls.disabled = true;
  result.hidden = true;
  preview.removeAttribute("src");
  preview.load();
  download.removeAttribute("href");
  log.textContent = "";
  logPanel.hidden = false;
  logPanel.scrollIntoView({ block: "nearest" });
  status.dataset.error = "false";
  showPhase("Uploading your video…");
  progressPanel.hidden = false;

  try {
    const id = await uploadVideo(body);
    showPhase("Processing your video…");
    const videoUrl = await followJob(id);
    preview.src = videoUrl;
    download.href = videoUrl;
    result.hidden = false;
    status.textContent = "Video ready to download.";
  } catch (error) {
    status.dataset.error = "true";
    status.textContent = error.message;
  } finally {
    progressPanel.hidden = true;
    controls.disabled = false;
  }
});
