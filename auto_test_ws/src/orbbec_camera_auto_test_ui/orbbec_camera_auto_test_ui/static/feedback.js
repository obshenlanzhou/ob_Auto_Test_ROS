import "./feedback-receipts.js";

const form = document.getElementById("feedback");
const status = document.getElementById("status");
const button = document.getElementById("submit");
const category = form.elements.namedItem("category");
const suggestion = form.elements.namedItem("suggestion");
const length = document.getElementById("feedbackLength");
const diagnosticsSection = document.getElementById("feedbackDiagnostics");
const autoSsh = document.body.hasAttribute("data-auto-ssh");
const sshSection = document.getElementById("feedbackSsh");
const sshPassword = document.getElementById("sshPassword");
const task = document.getElementById("feedbackTask");
const report = document.getElementById("feedbackReport");
const reportChoice = document.getElementById("reportChoice");
const summaryStatus = document.getElementById("summaryStatus");
const preview = document.getElementById("summaryPreview");
const summaryFile = document.getElementById("summaryFile");
const removeSummary = document.getElementById("removeSummary");
let attempt;
let summary;
let selectedTask;
let loadingTasks = false;
let issueLog;
const logInput = document.getElementById("issueLog");
const removeLog = document.getElementById("removeLog");
const logStatus = document.getElementById("logStatus");
const progressLink = document.getElementById("progressLink");

document.documentElement.classList.toggle("embedded", window.parent !== window);

function updatePrompt() {
  const testIssue = category.value === "test_issue";
  diagnosticsSection.hidden = !testIssue;
  sshSection.hidden = !(testIssue && autoSsh);
  sshPassword.required = !sshSection.hidden;
  if (sshSection.hidden) clearPassword();
  window.frameElement?.classList.toggle("feedback-frame-extended", testIssue);
  if (testIssue) loadTestTasks();
}

function updateLength() {
  length.textContent = `${suggestion.value.length} / ${suggestion.maxLength}`;
}

function showStatus(message, state) {
  status.textContent = message;
  status.dataset.state = state;
}

function selectedRunId() {
  try {
    return window.parent !== window ? window.parent.feedbackSelectedRun?.() : undefined;
  } catch {
    return undefined;
  }
}

async function loadTestTasks() {
  if (loadingTasks) return;
  loadingTasks = true;
  try {
    const response = await fetch("/api/feedback/diagnostics");
    if (!response.ok) return;
    const { runs } = await response.json();
    const existing = task.value;
    const selected = existing || (!summary && selectedRunId());
    task.length = 1;
    const labels = { passed: "通过", warning: "有警告", failed: "失败", running: "运行中",
      starting: "启动中", stopping: "停止中", interrupted: "已中断" };
    for (const item of runs) {
      const state = labels[item.status] || "";
      task.add(new Option(state ? `${item.run_id} · ${state}` : item.run_id, item.run_id));
    }
    if (selected && !runs.some(item => item.run_id === selected)) task.add(new Option(selected, selected));
    if (selected) {
      task.value = selected;
      if (!existing && !summary) await selectTask();
    }
    document.getElementById("taskControls").hidden = false;
  } catch {
    // The standalone form accepts uploaded files when test tasks are unavailable.
  } finally {
    loadingTasks = false;
  }
}

async function requestJson(path) {
  const response = await fetch(path);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function setSummary(value) {
  summary = value;
  preview.hidden = !value;
  preview.open = false;
  document.getElementById("summaryText").textContent = value?.content || "";
  removeSummary.hidden = !value;
  summaryStatus.textContent = value ? `已附上 ${value.source === "upload" ? "summary.md（手动上传）" : value.source}。` : "";
}

function setBusy(busy) {
  for (const field of [button, sshPassword, task, report, summaryFile, removeSummary, logInput, removeLog]) {
    field.disabled = busy;
  }
}

function clearPassword() {
  if (sshPassword.value) {
    sshPassword.value = "";
    attempt = undefined;
  }
}

sshPassword.addEventListener("input", () => { attempt = undefined; });
window.addEventListener("pagehide", clearPassword);

async function selectTask() {
  if (button.disabled) return;
  selectedTask = undefined;
  reportChoice.hidden = true;
  report.replaceChildren();
  setSummary(undefined);
  if (!task.value) return;
  setBusy(true);
  summaryStatus.textContent = "正在读取测试任务…";
  try {
    const path = `/api/feedback/task-summary?run_id=${encodeURIComponent(task.value)}`;
    const result = await requestJson(path);
    selectedTask = result.task;
    for (const name of result.reports) report.add(new Option(name, name));
    reportChoice.hidden = result.reports.length <= 1;
    if (report.value) {
      setSummary(await requestJson(`${path}&name=${encodeURIComponent(report.value)}`));
    } else {
      summaryStatus.textContent = "该任务的 summary.md 尚未生成，可上传本地文件。";
    }
  } catch (error) {
    summaryStatus.textContent = error.message || "无法读取测试任务。";
  } finally {
    setBusy(false);
  }
}

task.addEventListener("change", selectTask);
report.addEventListener("change", async () => {
  if (button.disabled || !task.value || !report.value) return;
  setBusy(true);
  setSummary(undefined);
  summaryStatus.textContent = "正在读取 summary.md…";
  try {
    const path = `/api/feedback/task-summary?run_id=${encodeURIComponent(task.value)}&name=${encodeURIComponent(report.value)}`;
    setSummary(await requestJson(path));
  } catch (error) {
    summaryStatus.textContent = error.message || "无法读取 summary.md。";
  } finally {
    setBusy(false);
  }
});

summaryFile.addEventListener("change", async () => {
  const file = summaryFile.files[0];
  if (!file || button.disabled) return;
  setBusy(true);
  setSummary(undefined);
  try {
    if (file.name.toLowerCase() !== "summary.md") throw new Error("请选择 summary.md。");
    if (file.size > 256 * 1024) throw new Error("summary.md 超过 256 KiB。");
    const content = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
    if (!content.trim() || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(content)) {
      throw new Error("summary.md 必须是非空的 UTF-8 文本。");
    }
    setSummary({ filename: "summary.md", source: "upload", content });
  } catch (error) {
    summaryStatus.textContent = error instanceof TypeError ? "summary.md 必须使用 UTF-8 编码。" : error.message;
  } finally {
    summaryFile.value = "";
    setBusy(false);
  }
});

removeSummary.addEventListener("click", () => setSummary(undefined));

function clearLog() {
  issueLog = undefined;
  logInput.value = "";
  removeLog.hidden = true;
  logStatus.textContent = ".log 或 .txt，UTF-8 编码，最大 256 KiB。";
}

removeLog.addEventListener("click", clearLog);
logInput.addEventListener("change", async () => {
  const file = logInput.files[0];
  if (!file || button.disabled) return;
  clearLog();
  setBusy(true);
  try {
    if (!/\.(log|txt)$/i.test(file.name)) throw new Error("请选择 .log 或 .txt 日志。");
    if (file.size > 256 * 1024) throw new Error("日志超过 256 KiB，请选择相关日志片段。");
    const content = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    if (!content.trim() || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(content)) throw new Error("日志必须是非空的 UTF-8 文本。");
    issueLog = { filename: file.name, content };
    logStatus.textContent = `已附上 ${file.name} · ${Math.ceil(file.size / 1024)} KiB`;
    removeLog.hidden = false;
  } catch (error) {
    logStatus.textContent = error instanceof TypeError ? "日志必须使用 UTF-8 编码。" : error.message;
  } finally {
    setBusy(false);
  }
});

function issueDetails() {
  const details = { schema_version: 2 };
  if (selectedTask) details.task = selectedTask;
  if (summary) details.summary = summary;
  if (issueLog) details.log = issueLog;
  return Object.keys(details).length > 1 ? details : undefined;
}

window.addEventListener("message", (event) => {
  if (event.source !== window.parent || event.origin !== window.location.origin) return;
  if (event.data === "orbbec-feedback-opened" && category.value === "test_issue") loadTestTasks();
  if (event.data === "orbbec-feedback-hidden") clearPassword();
});

form.addEventListener("change", (event) => {
  if (event.target.name === "category") updatePrompt();
});
suggestion.addEventListener("input", updateLength);
updatePrompt();
updateLength();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (button.disabled) return;

  const data = Object.fromEntries(new FormData(form));
  const content = JSON.stringify(data);
  const testIssue = data.category === "test_issue";
  const attachment = testIssue ? issueDetails() : undefined;
  if (attachment) data.diagnostics = attachment;
  const requestContent = JSON.stringify(data);
  if (attempt?.content !== requestContent) {
    const id = Array.from(crypto.getRandomValues(new Uint32Array(4)),
      (part) => part.toString(16).padStart(8, "0")).join("");
    const key = Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, "0")).join("");
    attempt = { content: requestContent, id, key };
  }
  const { id, key } = attempt;
  setBusy(true);
  showStatus("正在提交反馈…", "pending");
  try {
    const remoteLog = testIssue && autoSsh;
    let path = "/api/feedback";
    if (testIssue) {
      path += "/test-issue";
      if (remoteLog) path += "/remote-log";
      else if (attachment) path += attachment.log ? "/log" : "/diagnostics";
    }
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Feedback-Tracking": key },
      body: JSON.stringify({ ...data, ...(remoteLog && { ssh_password: sshPassword.value }), request_id: id }),
    });
    const result = await response.json();
    if (!response.ok) {
      if (response.status === 409) attempt = undefined;
      showStatus(result.error || "反馈提交失败，请稍后重试。", "error");
      return;
    }
    if (!Number.isSafeInteger(result.id) || result.id < 1) throw new Error();
    if ((result.category ?? "tool_suggestion") !== data.category) {
      showStatus("暂时无法确认反馈类型，请联系反馈服务器管理员。", "error");
      return;
    }
    if (attachment && result.has_diagnostics !== true) {
      showStatus("接收端未确认保存附件，请联系反馈服务器管理员。", "error");
      return;
    }
    clearPassword();
    if (JSON.stringify(Object.fromEntries(new FormData(form))) === content) {
      form.reset();
      selectedTask = undefined;
      reportChoice.hidden = true;
      diagnosticsSection.open = false;
      setSummary(undefined);
      clearLog();
      updatePrompt();
      updateLength();
    }
    let receipt = null;
    if (typeof result.progress_url === "string" && result.progress_url) {
      try {
        const link = new URL(result.progress_url, location.href);
        if (!link.hash) {
          link.hash = result.id + "." + key;
          receipt = globalThis.wallEFeedbackReceipts.remember(link.href, data.title);
        }
      } catch (_) {
        // A malformed progress link does not invalidate the saved feedback.
      }
    }
    progressLink.hidden = !receipt;
    if (receipt) {
      progressLink.href = receipt.href;
      progressLink.textContent = `查看 #${receipt.id} 的 Agent 处理进度`;
    } else {
      progressLink.removeAttribute("href");
    }
    attempt = undefined;
    let notice = "";
    if (remoteLog && result.remote_log_queued) notice = "Agent 将在后台读取设备日志。";
    else if (remoteLog && result.remote_log_collected === false) notice = "设备上暂未找到测试日志。";
    showStatus(`反馈已保存，编号 #${result.id}。${notice}`, "saved");
  } catch {
    showStatus("暂时无法确认提交结果，请稍后重试。", "error");
  } finally {
    setBusy(false);
  }
});
