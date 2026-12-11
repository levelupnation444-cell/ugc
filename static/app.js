const form = document.querySelector("#finish-form");
const controls = document.querySelector("#controls");
const hooks = document.querySelector("#hooks");
const template = document.querySelector("#hook-template");
const addHookButton = document.querySelector("#add-hook");
const status = document.querySelector("#status");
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
  status.textContent = "Uploading and processing your video…";

  try {
    const response = await fetch(form.action, { method: "POST", body });
    if (!response.ok) {
      const error = await response.json().catch(() => null);
      throw new Error(error?.error || `The server returned an error (${response.status}).`);
    }
    videoUrl = URL.createObjectURL(await response.blob());
    preview.src = videoUrl;
    download.href = videoUrl;
    result.hidden = false;
    status.textContent = "Video ready to download.";
  } catch (error) {
    status.dataset.error = "true";
    status.textContent = error.message;
  } finally {
    controls.disabled = false;
  }
});
