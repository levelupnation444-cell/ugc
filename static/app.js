const form = document.querySelector("#finish-form");
const controls = document.querySelector("#controls");
const hooks = document.querySelector("#hooks");
const template = document.querySelector("#hook-template");
const addHookButton = document.querySelector("#add-hook");
const status = document.querySelector("#status");
const progressPanel = document.querySelector("#progress-panel");
const progress = document.querySelector("#progress");
const progressPercent = document.querySelector("#progress-percent");
const result = document.querySelector("#result");
const preview = document.querySelector("#preview");
const download = document.querySelector("#download");
let videoUrl;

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
    addHookButton.focus();
  });
  hooks.append(hook);
  updateHooks();
  return hook.querySelector('input[name="hook"]');
}

addHookButton.addEventListener("click", () => addHook().focus());
addHook();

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

function processVideo(body) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    let receiving = false;
    request.open("POST", form.action);
    request.responseType = "blob";
    request.upload.addEventListener("progress", updateProgress);
    request.upload.addEventListener("load", () => showPhase("Processing your video…"));
    request.addEventListener("progress", (event) => {
      if (request.status >= 200 && request.status < 300) {
        if (!receiving) {
          receiving = true;
          showPhase("Receiving your finished video…");
        }
        updateProgress(event);
      }
    });
    request.addEventListener("error", () => reject(new Error("Connection lost. Try uploading again.")));
    request.addEventListener("load", async () => {
      if (request.status >= 200 && request.status < 300) {
        resolve(request.response);
      } else {
        const error = await request.response?.text().then(JSON.parse).catch(() => null);
        reject(new Error(error?.error || `The server returned an error (${request.status}).`));
      }
    });
    request.send(body);
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const body = new FormData(form);
  controls.disabled = true;
  result.hidden = true;
  if (videoUrl) {
    preview.removeAttribute("src");
    preview.load();
    download.removeAttribute("href");
    URL.revokeObjectURL(videoUrl);
    videoUrl = undefined;
  }
  status.dataset.error = "false";
  showPhase("Uploading your video…");
  progressPanel.hidden = false;

  try {
    videoUrl = URL.createObjectURL(await processVideo(body));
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
