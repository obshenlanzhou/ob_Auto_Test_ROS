const form = document.getElementById("feedback");
const status = document.getElementById("status");
const button = document.getElementById("submit");
const category = form.elements.namedItem("category");
const suggestion = form.elements.namedItem("suggestion");
const length = document.getElementById("feedbackLength");
const diagnosticsSection = document.getElementById("feedbackDiagnostics");
const getSsh = document.getElementById("getSsh");
const sshHost = document.getElementById("sshHost");
const sshUser = document.getElementById("sshUser");
const sshPort = document.getElementById("sshPort");
const sshStatus = document.getElementById("sshStatus");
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
  suggestion.placeholder = testIssue
    ? "请描述测试项目、复现步骤、实际结果和预期结果。"
    : "请描述希望改进的功能和使用场景。";
  diagnosticsSection.hidden = !testIssue;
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
    getSsh.hidden = false;
  } catch {
    // The standalone LAN form accepts a manually supplied report and SSH address.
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
  for (const field of [button, getSsh, sshHost, sshUser, sshPort, task, report, summaryFile, removeSummary, logInput, removeLog]) {
    field.disabled = busy;
  }
}

getSsh.addEventListener("click", async () => {
  if (button.disabled) return;
  setBusy(true);
  sshStatus.textContent = "正在读取本机 SSH 信息…";
  try {
    const info = await requestJson("/api/feedback/ssh");
    sshHost.value = info.host;
    sshUser.value = info.username;
    sshPort.value = info.port;
    const addresses = [...new Set([info.hostname, ...info.addresses])];
    document.getElementById("sshAddresses").replaceChildren(...addresses.map(address => new Option(address)));
    sshStatus.textContent = info.port_detected ? `已获取 ${info.hostname} 的 SSH 信息，可按实际连接方式修改。`
      : `已读取 ${info.hostname}，请确认 SSH 端口。`;
  } catch (error) {
    sshStatus.textContent = error.message || "无法读取 SSH 信息，可手动填写。";
  } finally {
    setBusy(false);
  }
});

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
  logStatus.textContent = "可附一份 UTF-8 编码的 .log 或 .txt 文件，最大 256 KiB。";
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
  const host = sshHost.value.trim().replace(/^\[([^\]]+)\]$/, "$1");
  const username = sshUser.value.trim();
  const port = sshPort.value.trim();
  const details = { schema_version: 2 };
  if (host || username || (port && port !== "22")) {
    if (!host || !username || !/^\d{1,5}$/.test(port) || Number(port) < 1 || Number(port) > 65535) {
      throw new Error("请填写有效的 SSH 地址、用户名和端口。");
    }
    details.ssh = { host, username, port: Number(port) };
  }
  if (selectedTask) details.task = selectedTask;
  if (summary) details.summary = summary;
  if (issueLog) details.log = issueLog;
  return Object.keys(details).length > 1 ? details : undefined;
}

window.addEventListener("message", (event) => {
  if (event.source === window.parent && event.origin === window.location.origin
      && event.data === "orbbec-feedback-opened" && category.value === "test_issue") loadTestTasks();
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
  let attachment;
  try {
    if (data.category === "test_issue") attachment = issueDetails();
  } catch (error) {
    showStatus(error.message, "error");
    return;
  }
  if (attachment) data.diagnostics = attachment;
  const requestContent = JSON.stringify(data);
  if (attempt?.content !== requestContent) {
    const id = Array.from(crypto.getRandomValues(new Uint32Array(4)),
      (part) => part.toString(16).padStart(8, "0")).join("");
    const key = Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, "0")).join("");
    attempt = { content: requestContent, id, key };
  }
  setBusy(true);
  showStatus("正在提交反馈…", "pending");
  try {
    let path = data.category === "test_issue" ? "/api/feedback/test-issue" : "/api/feedback";
    if (attachment) path += attachment.log ? "/log" : "/diagnostics";
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Feedback-Tracking": attempt.key },
      body: JSON.stringify({ ...data, request_id: attempt.id }),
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
    if (JSON.stringify(Object.fromEntries(new FormData(form))) === content) {
      form.reset();
      selectedTask = undefined;
      reportChoice.hidden = true;
      sshStatus.textContent = "";
      setSummary(undefined);
      clearLog();
      updatePrompt();
      updateLength();
    }
    progressLink.hidden = !result.progress_url;
    if (result.progress_url) {
      const link = new URL(result.progress_url, location.href);
      if (["http:", "https:"].includes(link.protocol)) {
        link.hash = result.id + "." + attempt.key;
        progressLink.href = link.href;
        progressLink.textContent = `查看 #${result.id} 的 Agent 处理进度`;
      }
    }
    attempt = undefined;
    showStatus(`反馈已保存，编号 #${result.id}。`, "saved");
  } catch {
    showStatus("暂时无法确认提交结果，请稍后重试。", "error");
  } finally {
    setBusy(false);
  }
});
