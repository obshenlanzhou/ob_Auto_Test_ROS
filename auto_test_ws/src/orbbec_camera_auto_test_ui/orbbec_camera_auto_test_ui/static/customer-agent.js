"use strict";

const controlCodePattern = /^[A-Za-z0-9_-]{43}$/;
const localControlOrigin = "http://127.0.0.1:8000";

function readControlFragment() {
  const fragment = location.hash;
  if (fragment) history.replaceState(null, "", location.pathname + location.search);
  const prefix = "#wall-e-control=";
  if (!fragment.startsWith(prefix)) return {};
  const code = fragment.slice(prefix.length);
  return controlCodePattern.test(code) ? { code } : { invalid: true };
}

let { code: pendingControlCode, invalid: invalidControlFragment } = readControlFragment();

const byId = id => document.getElementById(id);
const conversationsPath = "/api/agent/conversations";
const controlPath = "/api/agent/control";
const selectedKey = "wall-e-customer-conversation";
const agentPet = mountAgentPet({ storageKey: "orbbec-customer-pet-position" });
let selectedId = "";
let changing = false;
let ready = false;
let connecting = false;
let gatewayBusy = false;
let pollTimer;
let visibleRows = 0;
let showingCache = false;
let controlDevice = "";
let controlRevision = 0;
let controlAction = null;
let controlBinding = false;
let controlAuthorizationPopup = null;
const controlAuthorizationWindowName = `orbbec-wall-e-control-${Math.random().toString(36).slice(2)}`;

function notice(message = "", error = false) {
  byId("notice").textContent = message;
  byId("notice").dataset.error = String(error);
}

function controls() {
  byId("send").disabled = !ready || changing || gatewayBusy || !byId("question").value.trim();
  byId("new-chat").disabled = !ready || changing || !selectedId;
  byId("history-list").disabled = !ready || changing || byId("history-list").options.length <= 1;
  updateControlButtons();
}

async function request(path, method = "GET", payload = {}, signal) {
  const options = { method, cache: "no-store", signal };
  if (method === "POST") {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(payload);
  }
  const response = await fetch(path, options);
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Object.assign(new Error(error.error || "无法访问 WALL-E 服务。"), { status: response.status });
  }
  return response.json();
}

function updateControlBanner() {
  byId("device-control").hidden = byId("control-device").hidden && byId("control-notice").hidden;
}

function setControlNotice(message = "", error = false) {
  const status = byId("control-notice");
  status.textContent = message;
  status.dataset.error = String(error);
  status.hidden = !message;
  updateControlBanner();
}

function setControlDevice(device) {
  const label = typeof device?.label === "string" ? device.label : "";
  if (label !== controlDevice) {
    controlRevision += 1;
    if (controlAction && !controlAction.settled) {
      controlAction.settled = true;
      setControlActionNotice(controlAction, "设备授权已变更，请重新提出操作请求。", true);
    }
    controlDevice = label;
  }
  const status = byId("control-device");
  status.textContent = label ? `已关联测试电脑 ${label}。每项操作需要单独确认。` : "";
  status.hidden = !label;
  byId("open-local-control").textContent = label ? "管理本机授权" : "允许 WALL-E 控制本机";
  updateControlBanner();
  updateControlButtons();
}

async function bindControlDevice(code, revision) {
  if (controlBinding) return false;
  controlBinding = true;
  setControlNotice("正在关联测试电脑…");
  try {
    const { device } = await request(`${controlPath}/bind`, "POST", { code });
    if (typeof device?.label !== "string" || !device.label) throw new Error("服务器未返回已关联的测试电脑。");
    if (revision === controlRevision) {
      setControlDevice(device);
      setControlNotice();
      return true;
    }
  } catch (error) {
    if (revision === controlRevision) {
      setControlNotice(error.message || "关联测试电脑失败。请从测试客户端重新发起授权。", true);
    }
  } finally {
    controlBinding = false;
  }
  return false;
}

byId("open-local-control").addEventListener("click", event => {
  if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey
      || location.protocol !== "https:" || !ready) return;
  if (controlAuthorizationPopup && !controlAuthorizationPopup.closed) {
    event.preventDefault();
    controlAuthorizationPopup.focus();
    return;
  }
  if (controlBinding) return;
  let popup;
  try {
    popup = window.open(event.currentTarget.href, controlAuthorizationWindowName, "popup,width=520,height=640");
  } catch (_) {
    return;
  }
  if (popup) {
    controlAuthorizationPopup = popup;
    event.preventDefault();
  }
});

window.addEventListener("message", async event => {
  const popup = controlAuthorizationPopup;
  const code = event.data?.code;
  if (!ready || controlBinding || !popup || event.source !== popup || event.origin !== localControlOrigin
      || event.data?.type !== "orbbec-wall-e-control-authorized" || typeof code !== "string" || !controlCodePattern.test(code)) return;
  controlRevision += 1;
  clearControlAction();
  setControlDevice(null);
  if (await bindControlDevice(code, controlRevision) && controlAuthorizationPopup === popup) {
    controlAuthorizationPopup = null;
    popup.close();
  }
});

async function refreshControlDevice() {
  if (!ready || !controlDevice) return;
  const revision = controlRevision;
  try {
    const { device } = await request(`${controlPath}/status`);
    if (revision === controlRevision) {
      setControlDevice(device);
      if (!controlDevice) setControlNotice("测试电脑授权已停止。");
    }
  } catch (error) {
    if (revision === controlRevision && [401, 403, 404].includes(error.status)) {
      setControlDevice(null);
      setControlNotice("无法确认测试电脑授权。请回到测试客户端检查授权状态。", true);
    }
  }
}

function clearControlAction() {
  controlAction = null;
  const container = byId("control-action");
  container.hidden = true;
  container.replaceChildren();
}

function setControlActionNotice(action, message, error = false) {
  action.notice.textContent = message;
  action.notice.dataset.error = String(error);
  action.notice.hidden = false;
}

function updateControlButtons() {
  if (!controlAction) return;
  const action = controlAction;
  const busy = !ready || changing || gatewayBusy || selectedId !== action.conversationId;
  action.approve.disabled = busy || !controlDevice || action.settled;
  action.dismiss.disabled = action.approve.disabled;
  action.copy.disabled = busy;
}

function copyControlOutput(action, result, output) {
  if (controlAction !== action || action.copy.disabled) return;
  const input = byId("question");
  const header = `请分析以下测试电脑操作结果（退出码 ${result.exit_code}${result.truncated ? "，输出已截断" : ""}）：\n`;
  const prefix = input.value ? `${input.value}\n\n${header}` : header;
  const available = input.maxLength - prefix.length;
  const clip = "\n[输出已截断]";
  if (available <= clip.length) {
    notice("输入框空间不足，请缩短草稿后再放入输出。", true);
  } else {
    input.value = prefix + (output.length <= available ? output : output.slice(0, available - clip.length) + clip);
    action.copy.hidden = true;
    notice();
    controls();
  }
  input.focus();
}

async function decideControlAction(action, approve) {
  if (controlAction !== action || action.approve.disabled) return;
  action.settled = true;
  updateControlButtons();
  setControlActionNotice(action, approve ? "已批准，正在执行…" : "正在拒绝操作…");
  try {
    const result = await request(`${controlPath}/${approve ? "approve" : "dismiss"}`, "POST", {
      conversation_id: action.conversationId, proposal_id: action.id,
    });
    if (controlAction !== action) return;
    if (approve) {
      const output = typeof result.output === "string" ? result.output : "";
      const follow = nearBottom();
      setControlActionNotice(action, `退出码 ${result.exit_code}${result.truncated ? " · 输出已截断" : ""}`, result.exit_code !== 0);
      action.output.textContent = output || "（无输出）";
      action.output.hidden = false;
      action.copy.hidden = !output;
      action.copy.addEventListener("click", () => copyControlOutput(action, result, output));
      if (follow) scrollDown();
    } else {
      setControlActionNotice(action, "已拒绝操作。");
    }
  } catch (error) {
    if (controlAction === action) setControlActionNotice(action, error.message || "无法确认操作结果。", true);
    refreshControlDevice();
  }
}

function showControlProposal(proposal, conversationId) {
  if (!controlDevice || conversationId !== selectedId || typeof proposal?.id !== "string"
      || typeof proposal.label !== "string" || typeof proposal.device !== "string") return;
  clearControlAction();
  const card = byId("control-proposal").content.firstElementChild.cloneNode(true);
  const element = name => card.querySelector(`[data-control-${name}]`);
  element("device").textContent = proposal.device;
  element("label").textContent = proposal.label;
  const action = {
    id: proposal.id, conversationId, settled: false,
    approve: element("approve"), dismiss: element("dismiss"), notice: element("notice"),
    copy: element("copy"), output: element("output"),
  };
  controlAction = action;
  action.approve.addEventListener("click", () => decideControlAction(action, true));
  action.dismiss.addEventListener("click", () => decideControlAction(action, false));
  const container = byId("control-action");
  container.replaceChildren(card);
  container.hidden = false;
  updateControlButtons();
}

function changeLease(db, token, release = false) {
  return new Promise((resolve, reject) => {
    const transaction = db.transaction("leases", "readwrite");
    const leases = transaction.objectStore("leases");
    const current = leases.get("session");
    let acquired = false;
    current.onsuccess = () => {
      const lease = current.result;
      if (release) {
        if (lease?.token === token) leases.delete("session");
      } else if (!lease || lease.until <= Date.now()) {
        leases.put({ token, until: Date.now() + 15000 }, "session");
        acquired = true;
      }
    };
    transaction.oncomplete = () => resolve(acquired);
    transaction.onabort = () => reject(transaction.error);
  });
}

async function establishBrowserSession() {
  const create = async () => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      return await request("/api/agent/session", "POST", {}, controller.signal);
    } finally {
      clearTimeout(timeout);
    }
  };
  if (navigator.locks) return navigator.locks.request("wall-e-session", create);

  // Plain HTTP on a LAN does not offer Web Locks. Serialize first visits from
  // concurrent tabs so two Set-Cookie responses cannot assign different visitors.
  // The lease contains no credential and expires if a tab disappears.
  let db;
  let acquired = false;
  const token = Math.random().toString(36);
  try {
    db = await new Promise((resolve, reject) => {
      const opening = indexedDB.open("wall-e-tabs", 1);
      opening.onupgradeneeded = () => opening.result.createObjectStore("leases");
      opening.onsuccess = () => resolve(opening.result);
      opening.onerror = () => reject(opening.error);
    });
    while (!(acquired = await changeLease(db, token))) {
      await new Promise(resolve => setTimeout(resolve, 80));
    }
  } catch (_) {
    // Cookies can still work when a browser disables IndexedDB.
  }
  try {
    return await create();
  } finally {
    if (acquired) await changeLease(db, token, true).catch(() => {});
    db?.close();
  }
}

function remember(id) {
  if (selectedId !== id) clearControlAction();
  selectedId = id;
  try {
    sessionStorage.setItem(selectedKey, id);
  } catch (_) {}
}

function resetView(clearDraft = true) {
  clearTimeout(pollTimer);
  remember("");
  gatewayBusy = false;
  agentPet.setReplyState("idle");
  visibleRows = 0;
  showingCache = false;
  byId("transcript").replaceChildren();
  byId("welcome").hidden = false;
  if (clearDraft) byId("question").value = "";
  byId("history-list").value = "";
  notice();
  controls();
}

async function reportError(error) {
  if (error.status === 401) {
    resetView(false);
    byId("history-list").replaceChildren();
    await connectSession();
    if (ready && byId("question").value) notice("会话已重新连接，可以发送草稿。");
  } else {
    agentPet.setReplyState("failed");
    notice(error.message || "连接失败，请重试。", true);
  }
}

function nearBottom() {
  const area = byId("scroll-area");
  return area.scrollHeight - area.scrollTop - area.clientHeight < 64;
}

function scrollDown() {
  const area = byId("scroll-area");
  area.scrollTop = area.scrollHeight;
}

function addMessage(role, text) {
  const article = document.createElement("article");
  article.className = role === "user" ? "message you" : "message";
  const name = document.createElement("strong");
  name.className = "speaker";
  name.textContent = role === "user" ? "你" : "WALL-E";
  const body = document.createElement("div");
  body.className = "message-body";
  if (role === "assistant" && text) body.append(feedbackReportPreview(text));
  else {
    body.classList.add("preserve-space");
    body.textContent = text;
  }
  article.append(name, body);
  byId("transcript").append(article);
  byId("welcome").hidden = true;
  return body;
}

function showConversation(conversation, follow = true) {
  const wasBusy = gatewayBusy;
  const sameConversation = selectedId === conversation.id;
  remember(conversation.id);
  gatewayBusy = Boolean(conversation.busy);
  showingCache = Boolean(conversation.gateway_offline);
  if (gatewayBusy) agentPet.setReplyState("waiting");
  else if (wasBusy) agentPet.setReplyState(sameConversation && !showingCache ? "review" : "idle");
  byId("transcript").replaceChildren();
  visibleRows = conversation.messages.length;
  byId("welcome").hidden = visibleRows > 0 || gatewayBusy;
  for (const row of conversation.messages) addMessage(row.role, row.content);
  byId("history-list").value = selectedId;
  notice(gatewayBusy ? "WALL-E 正在回复…" : showingCache ? "正在显示已保存的对话。" : "");
  controls();
  if (follow) scrollDown();
}

function scheduleHistoryCheck() {
  clearTimeout(pollTimer);
  if (!ready || !selectedId || changing) return;
  const id = selectedId;
  pollTimer = setTimeout(async () => {
    if (changing || id !== selectedId) return;
    if (!document.hidden) {
      try {
        const { conversation } = await request(conversationsPath + "/" + encodeURIComponent(id));
        if (!changing && selectedId === id && (visibleRows !== conversation.messages.length
            || Boolean(conversation.busy) !== gatewayBusy || Boolean(conversation.gateway_offline) !== showingCache)) {
          showConversation(conversation, nearBottom());
        }
      } catch (error) {
        if (!changing && selectedId === id) await reportError(error);
      }
    }
    if (!changing && selectedId === id) scheduleHistoryCheck();
  }, gatewayBusy ? 2200 : 30000);
}

async function listConversations() {
  const { conversations } = await request(conversationsPath);
  const menu = byId("history-list");
  menu.replaceChildren(new Option("新对话", ""));
  for (const item of conversations) menu.add(new Option(item.title, item.id));
  menu.value = selectedId;
  controls();
  return conversations;
}

async function openConversation(id, clearDraft = true) {
  const { conversation } = await request(conversationsPath + "/" + encodeURIComponent(id));
  if (clearDraft) byId("question").value = "";
  showConversation(conversation);
}

async function connectSession() {
  if (connecting) return;
  connecting = true;
  ready = false;
  controls();
  clearTimeout(pollTimer);
  byId("retry").hidden = true;
  notice("正在连接 WALL-E…");
  try {
    const session = await establishBrowserSession();
    const restoringControl = !pendingControlCode && Boolean(session.ssh_control?.device);
    controlRevision += 1;
    clearControlAction();
    if (pendingControlCode) {
      const code = pendingControlCode;
      pendingControlCode = undefined;
      setControlDevice(null);
      bindControlDevice(code, controlRevision);
    } else {
      setControlDevice(session.ssh_control?.device);
    }
    const list = await listConversations();
    let preferred;
    try {
      preferred = sessionStorage.getItem(selectedKey);
    } catch (_) {}
    const item = list.find(row => row.id === preferred) || (preferred !== "" && list[0]);
    if (item) await openConversation(item.id, false);
    else resetView(false);
    ready = true;
    if (restoringControl) refreshControlDevice();
    byId("question").focus();
  } catch (error) {
    const message = error.status === 401
      ? "浏览器需要允许此网站保存 Cookie 才能继续对话。"
      : "暂时无法连接 WALL-E，请检查网络后重试。";
    notice(message, true);
    if (pendingControlCode) setControlNotice("暂未关联测试电脑，连接恢复后可重试。", true);
    agentPet.setReplyState("failed");
    byId("retry").hidden = false;
  } finally {
    connecting = false;
    controls();
    scheduleHistoryCheck();
  }
}

byId("retry").addEventListener("click", connectSession);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refreshControlDevice();
});
window.addEventListener("focus", () => {
  if (controlAuthorizationPopup) refreshControlDevice();
});

byId("openAgent").addEventListener("click", event => {
  if (agentPet.acceptClick(event)) byId("question").focus();
});

byId("new-chat").addEventListener("click", () => {
  resetView();
  byId("question").focus();
});

byId("history-list").addEventListener("change", async event => {
  const id = event.target.value;
  if (!id) {
    resetView();
    return;
  }
  changing = true;
  controls();
  clearTimeout(pollTimer);
  try {
    await openConversation(id);
  } catch (error) {
    byId("history-list").value = selectedId;
    await reportError(error);
  } finally {
    changing = false;
    controls();
    scheduleHistoryCheck();
  }
});

byId("question").addEventListener("input", controls);
byId("question").addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault();
    if (!byId("send").disabled) byId("composer").requestSubmit();
  }
});

byId("composer").addEventListener("submit", async event => {
  event.preventDefault();
  const input = byId("question");
  const question = input.value.trim();
  if (!ready || !question || changing || gatewayBusy) return;
  changing = true;
  controls();
  clearTimeout(pollTimer);
  clearControlAction();
  const previousCount = visibleRows;
  const draft = input.value;
  input.value = "";
  const questionRow = addMessage("user", question).parentNode;
  const reply = addMessage("assistant", "");
  const text = document.createTextNode("");
  reply.append(text);
  notice("WALL-E 正在回复…");
  agentPet.setReplyState("waiting");
  scrollDown();
  try {
    if (!selectedId) {
      const { conversation } = await request(conversationsPath, "POST");
      remember(conversation.id);
    }
    const id = selectedId;
    const revision = controlRevision;
    let proposal;
    const truncated = await streamAgentReply({ conversation_id: id, question }, delta => {
      const follow = nearBottom();
      text.appendData(delta);
      if (follow) scrollDown();
    }, action => {
      proposal = action;
    });
    const follow = nearBottom();
    reply.classList.remove("preserve-space");
    reply.replaceChildren(feedbackReportPreview(text.data));
    visibleRows += 2;
    if (proposal && revision === controlRevision) showControlProposal(proposal, id);
    if (follow) scrollDown();
    notice(truncated ? "回答达到长度上限，可以让助手继续。" : "");
    agentPet.setReplyState("review");
  } catch (error) {
    questionRow.remove();
    reply.parentNode.remove();
    byId("welcome").hidden = previousCount > 0;
    if (!input.value) input.value = draft;
    await reportError(error);
    // A closed connection may still finish server-side. Reconcile before accepting another turn.
    if (selectedId && (error.mayHaveSaved || error.status === 409)) {
      try {
        const { conversation } = await request(conversationsPath + "/" + encodeURIComponent(selectedId));
        if (conversation.busy || conversation.messages.length > previousCount) {
          if (!conversation.busy && input.value === draft) input.value = "";
          showConversation(conversation);
        }
      } catch (snapshotError) {
        await reportError(snapshotError);
      }
    }
  } finally {
    if (ready) {
      try {
        await listConversations();
      } catch (error) {
        await reportError(error);
      }
    }
    changing = false;
    controls();
    scheduleHistoryCheck();
  }
});

if (pendingControlCode) setControlNotice("正在关联测试电脑…");
else if (invalidControlFragment) setControlNotice("授权链接无效。请从测试客户端重新发起授权。", true);
agentPet.configure(false);
const petAsset = new Image();
petAsset.addEventListener("load", () => {
  agentPet.configure(true);
}, { once: true });
petAsset.src = "/static/assets/agent-pet.webp";
connectSession();
