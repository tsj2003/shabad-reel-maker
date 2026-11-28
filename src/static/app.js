const form = document.querySelector("#reel-form");
const cuesEl = document.querySelector("#cues");
const addButton = document.querySelector("#add-cue");
const fileInput = document.querySelector("#video");
const fileName = document.querySelector("#file-name");
const sourcePreview = document.querySelector("#source-preview");
const renderButton = document.querySelector("#render");
const formError = document.querySelector("#form-error");
const statusEl = document.querySelector("#status");
const reel = document.querySelector("#reel");
const download = document.querySelector("#download");

let previewUrl = "";
let pollToken = 0;

function addCue() {
  const index = cuesEl.children.length + 1;
  const row = document.createElement("article");
  row.className = "cue";
  row.innerHTML = `
    <div class="cue-top">
      <p class="cue-label">Cue ${index}</p>
      <button type="button" class="text-button" data-remove>Remove</button>
    </div>
    <div class="times">
      <label class="field">Start (seconds)
        <input name="start" type="number" min="0" step="0.01" value="0" required />
      </label>
      <label class="field">End (seconds)
        <input name="end" type="number" min="0" step="0.01" value="5" required />
      </label>
      <button type="button" class="mini" data-stamp="start">Start here</button>
      <button type="button" class="mini" data-stamp="end">End here</button>
    </div>
    <div class="texts">
      <label class="field">Gurmukhi
        <textarea name="gurmukhi" lang="pa" placeholder="ਗੁਰਮੁਖੀ ਲਾਈਨ"></textarea>
      </label>
      <label class="field">English meaning
        <textarea name="english" placeholder="Short English meaning"></textarea>
      </label>
    </div>
  `;
  row.querySelector("[data-remove]").addEventListener("click", () => {
    row.remove();
    renumber();
  });
  row.querySelectorAll("[data-stamp]").forEach((button) => {
    button.addEventListener("click", () => stamp(row, button.dataset.stamp));
  });
  cuesEl.appendChild(row);
}

function renumber() {
  [...cuesEl.querySelectorAll(".cue-label")].forEach((label, index) => {
    label.textContent = `Cue ${index + 1}`;
  });
}

function stamp(row, which) {
  if (!fileInput.files[0]) {
    showFormError("Choose a video first, then play it to the moment you want.");
    return;
  }
  const time = sourcePreview.currentTime;
  if (!Number.isFinite(time)) return;
  const input = row.querySelector(`[name=${which}]`);
  input.value = time.toFixed(2);
  showFormError("");
}

function showFormError(message) {
  formError.hidden = !message;
  formError.textContent = message;
}

function setStatus(message, kind) {
  statusEl.textContent = message;
  statusEl.classList.toggle("ok", kind === "ok");
}

fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  if (!file) {
    fileName.textContent = "No file yet";
    sourcePreview.hidden = true;
    sourcePreview.removeAttribute("src");
    return;
  }
  fileName.textContent = file.name;
  previewUrl = URL.createObjectURL(file);
  sourcePreview.src = previewUrl;
  sourcePreview.hidden = false;
});

addButton.addEventListener("click", () => addCue());

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  showFormError("");
  const file = fileInput.files[0];
  if (!file) {
    showFormError("Choose a video.");
    return;
  }
  const cues = [...cuesEl.querySelectorAll(".cue")].map((row) => ({
    start: Number(row.querySelector("[name=start]").value),
    end: Number(row.querySelector("[name=end]").value),
    gurmukhi: row.querySelector("[name=gurmukhi]").value,
    english: row.querySelector("[name=english]").value,
  }));
  if (cues.length === 0) {
    showFormError("Add at least one cue.");
    return;
  }

  const body = new FormData();
  body.append("video", file);
  body.append("cues", JSON.stringify(cues));
  renderButton.disabled = true;
  reel.hidden = true;
  download.hidden = true;
  setStatus("Uploading…");
  const token = ++pollToken;

  try {
    const response = await fetch("/api/jobs", { method: "POST", body });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = payload.detail;
      const message = Array.isArray(detail)
        ? detail.map((item) => item.msg || "Invalid cue").join(" ")
        : detail || "Upload failed.";
      showFormError(message);
      setStatus("The reel was not started.");
      return;
    }
    setStatus("Queued. Rendering starts on the server.");
    poll(payload.id, token);
  } catch (error) {
    showFormError("Could not reach the server.");
    setStatus("The reel was not started.");
  } finally {
    renderButton.disabled = false;
  }
});

async function poll(id, token) {
  if (token !== pollToken) return;
  try {
    const response = await fetch(`/api/jobs/${id}`, { cache: "no-store" });
    const job = await response.json();
    if (!response.ok) {
      setStatus(job.detail || "Could not read the job.");
      return;
    }
    if (job.status === "queued" || job.status === "rendering") {
      setStatus(job.status === "queued" ? "Queued." : "Rendering the 1080×1920 reel…");
      setTimeout(() => poll(id, token), 1500);
      return;
    }
    if (job.status === "failed") {
      setStatus(job.error || "Render failed.");
      return;
    }
    const fileUrl = `/api/jobs/${id}/file`;
    reel.src = fileUrl;
    reel.hidden = false;
    download.href = fileUrl;
    download.hidden = false;
    setStatus("Done. Play it here or download the mp4.", "ok");
  } catch (error) {
    setStatus("Lost contact while waiting for the reel. Refresh and check the job again.");
  }
}

addCue();
