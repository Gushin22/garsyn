const form = document.getElementById("job-form");
const keyForm = document.getElementById("key-form");
const submit = document.getElementById("submit");
const formStatus = document.getElementById("form-status");
const keyStatus = document.getElementById("key-status");
const keyBanner = document.getElementById("key-banner");
const jobsEl = document.getElementById("jobs");
const refreshBtn = document.getElementById("refresh");
const imagesInput = document.getElementById("images");
const fileList = document.getElementById("file-list");
const dropzone = document.getElementById("dropzone");

let pollTimer = null;

function setStatus(text) {
  formStatus.textContent = text || "";
}

function setKeyReady(ready) {
  keyStatus.textContent = ready ? "密钥已就绪" : "密钥未设置";
  keyBanner.classList.toggle("hidden", ready);
}

function renderFiles() {
  fileList.innerHTML = "";
  const files = Array.from(imagesInput.files || []);
  for (const file of files) {
    const li = document.createElement("li");
    li.textContent = `${file.name} · ${(file.size / 1024).toFixed(1)} KB`;
    fileList.appendChild(li);
  }
}

function jobCard(job) {
  const article = document.createElement("article");
  article.className = "job";
  article.dataset.id = job.id;

  const header = document.createElement("header");
  const title = document.createElement("strong");
  title.textContent = job.id;
  const pill = document.createElement("span");
  pill.className = `pill ${job.status}`;
  pill.textContent = job.status;
  header.append(title, pill);

  const prompt = document.createElement("p");
  prompt.textContent = job.prompt;

  const meta = document.createElement("p");
  meta.className = "meta";
  meta.textContent = [
    `${job.duration}s`,
    job.resolution,
    job.ratio,
    `${job.image_count} image(s)`,
    job.generate_audio ? "audio on" : "silent",
    job.task_id ? `task ${job.task_id}` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  const footer = document.createElement("footer");
  if (job.download_ready) {
    const link = document.createElement("a");
    link.href = `/api/jobs/${job.id}/download`;
    link.textContent = "下载视频";
    footer.append(link);
  }
  if (job.error) {
    const error = document.createElement("p");
    error.className = "error";
    error.textContent = job.error;
    footer.append(error);
  }

  article.append(header, prompt, meta, footer);
  return article;
}

async function loadJobs() {
  const response = await fetch("/api/jobs");
  const data = await response.json();
  jobsEl.innerHTML = "";
  if (!data.jobs || data.jobs.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "还没有任务。提交后会显示在这里。";
    jobsEl.append(empty);
    return data.jobs || [];
  }
  for (const job of data.jobs) {
    jobsEl.append(jobCard(job));
  }
  return data.jobs;
}

function schedulePoll(jobs) {
  if (pollTimer) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
  const busy = (jobs || []).some((job) => job.status === "queued" || job.status === "running");
  if (busy) {
    pollTimer = setTimeout(async () => {
      const next = await loadJobs();
      schedulePoll(next);
    }, 3000);
  }
}

keyForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const apiKey = document.getElementById("api_key").value.trim();
  if (!apiKey) {
    keyStatus.textContent = "请输入密钥";
    return;
  }
  try {
    const response = await fetch("/api/settings/key", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ api_key: apiKey }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    document.getElementById("api_key").value = "";
    setKeyReady(true);
  } catch (error) {
    keyStatus.textContent = error.message || String(error);
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submit.disabled = true;
  setStatus("任务已提交，生成通常需要一分钟左右…");

  const body = new FormData();
  body.set("prompt", document.getElementById("prompt").value.trim());
  body.set("duration", document.getElementById("duration").value);
  body.set("resolution", document.getElementById("resolution").value);
  body.set("ratio", document.getElementById("ratio").value);
  body.set("image_role", document.getElementById("image_role").value);
  body.set(
    "generate_audio",
    document.getElementById("generate_audio").checked ? "true" : "false"
  );
  for (const file of imagesInput.files || []) {
    body.append("images", file);
  }

  try {
    const response = await fetch("/api/jobs", { method: "POST", body });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    setStatus(`已创建 ${data.id}`);
    const jobs = await loadJobs();
    schedulePoll(jobs);
  } catch (error) {
    setStatus(error.message || String(error));
  } finally {
    submit.disabled = false;
  }
});

refreshBtn.addEventListener("click", async () => {
  const jobs = await loadJobs();
  schedulePoll(jobs);
});

imagesInput.addEventListener("change", renderFiles);

["dragenter", "dragover"].forEach((name) => {
  dropzone.addEventListener(name, (event) => {
    event.preventDefault();
    dropzone.classList.add("dragover");
  });
});

["dragleave", "drop"].forEach((name) => {
  dropzone.addEventListener(name, (event) => {
    event.preventDefault();
    dropzone.classList.remove("dragover");
  });
});

dropzone.addEventListener("drop", (event) => {
  const files = event.dataTransfer?.files;
  if (!files || files.length === 0) return;
  const transfer = new DataTransfer();
  for (const file of files) {
    if (file.type.startsWith("image/")) transfer.items.add(file);
  }
  imagesInput.files = transfer.files;
  renderFiles();
});

loadJobs().then(schedulePoll);
