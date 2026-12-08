"use strict";

const localSshOrigin = "http://127.0.0.1:8000";
const sshShareWindowName = `orbbec-wall-e-ssh-${Math.random().toString(36).slice(2)}`;

const byId = id => document.getElementById(id);
const conversationsPath = "/api/agent/conversations";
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
let sshSharePopup = null;
let selectedFeedback = null;
let receiptOptions = [];

function notice(message = "", error = false) {
  byId("notice").textContent = message;
  byId("notice").dataset.error = String(error);
}

function controls() {
  byId("send").disabled = !ready || changing || gatewayBusy || (!byId("question").value.trim() && !selectedFeedback);
  byId("new-chat").disabled = !ready || changing || !selectedId;
  byId("history-list").disabled = !ready || changing || byId("history-list").options.length <= 1;
  byId("open-local-ssh").disabled = !ready || changing;
  byId("open-feedback-picker").disabled = !ready || changing;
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

byId("open-local-ssh").addEventListener("click", () => {
  if (sshSharePopup && !sshSharePopup.closed) {
    sshSharePopup.focus();
    return;
  }
  try {
    sshSharePopup = window.open(`${localSshOrigin}/?wall-e-ssh=1`, sshShareWindowName, "popup,width=520,height=640");
  } catch (_) {
    sshSharePopup = null;
  }
  if (!sshSharePopup) notice("无法打开本机测试页面，请允许此站点打开弹窗。", true);
});

window.addEventListener("message", event => {
  const popup = sshSharePopup;
  if (!ready || !popup || event.source !== popup || event.origin !== localSshOrigin
      || event.data?.type !== "orbbec-wall-e-ssh-info") return;
  try {
    const input = byId("question");
    addAgentSshInfoToDraft(input, event.data.ssh);
    sshSharePopup = null;
    popup.close();
    input.focus();
    notice("SSH 信息已填入草稿，可编辑后发送。");
  } catch (error) {
    notice(error.message || "无法将 SSH 信息加入草稿。", true);
  }
});

function selectFeedback(receipt) {
  selectedFeedback = receipt;
  const open = byId("open-feedback-picker");
  open.textContent = receipt ? `已关联反馈 #${receipt.id}` : "关联反馈";
  open.title = receipt?.title || "";
  controls();
}

function setFeedbackNotice(message = "", error = false) {
  const target = byId("receipt-notice");
  target.textContent = message;
  target.dataset.error = String(error);
}

function listFeedback() {
  receiptOptions = wallEFeedbackReceipts.list(location.origin);
  const select = byId("feedback-receipt");
  const selectedIndex = receiptOptions.findIndex(row => row.id === selectedFeedback?.id && row.key === selectedFeedback?.key);
  select.replaceChildren(new Option("不关联反馈", ""));
  receiptOptions.forEach((entry, index) => {
    select.add(new Option(entry.title ? `#${entry.id} · ${entry.title}` : `#${entry.id}`, String(index)));
  });
  select.value = selectedIndex >= 0 ? String(selectedIndex) : "";
}

byId("open-feedback-picker").addEventListener("click", () => {
  listFeedback();
  setFeedbackNotice();
  byId("feedback-picker").showModal();
});

byId("feedback-receipt").addEventListener("change", event => {
  const index = event.target.value;
  selectFeedback(index === "" ? null : receiptOptions[Number(index)] || null);
  setFeedbackNotice();
});

byId("feedback-picker-form").addEventListener("submit", event => {
  event.preventDefault();
  const input = byId("feedback-progress-link");
  const value = input.value.trim();
  let receipt;
  try {
    const link = new URL(value);
    if (link.origin === location.origin) {
      const title = receiptOptions.find(row => row.href === link.href)?.title;
      receipt = wallEFeedbackReceipts.remember(link.href, title);
    }
  } catch (_) {}
  if (!receipt) {
    setFeedbackNotice("请输入当前 WALL-E 服务的完整反馈回执链接。", true);
    return;
  }
  input.value = "";
  selectFeedback(receipt);
  listFeedback();
  setFeedbackNotice(`已关联反馈 #${receipt.id}。`);
});

byId("finish-feedback-picker").addEventListener("click", () => byId("feedback-picker").close());
byId("feedback-picker").addEventListener("close", () => {
  byId("feedback-progress-link").value = "";
});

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
  if (clearDraft) {
    byId("question").value = "";
    selectFeedback(null);
  }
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
  if (clearDraft) {
    byId("question").value = "";
    selectFeedback(null);
  }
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
    await establishBrowserSession();
    const list = await listConversations();
    let preferred;
    try {
      preferred = sessionStorage.getItem(selectedKey);
    } catch (_) {}
    const item = list.find(row => row.id === preferred) || (preferred !== "" && list[0]);
    if (item) await openConversation(item.id, false);
    else resetView(false);
    ready = true;
    byId("question").focus();
  } catch (error) {
    const message = error.status === 401
      ? "浏览器需要允许此网站保存 Cookie 才能继续对话。"
      : "暂时无法连接 WALL-E，请检查网络后重试。";
    notice(message, true);
    agentPet.setReplyState("failed");
    byId("retry").hidden = false;
  } finally {
    connecting = false;
    controls();
    scheduleHistoryCheck();
  }
}

byId("retry").addEventListener("click", connectSession);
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
  const receipt = selectedFeedback;
  if (!ready || (!question && !receipt) || changing || gatewayBusy) return;
  const message = question || "请分析这条反馈并建议后续处理步骤。";
  changing = true;
  controls();
  clearTimeout(pollTimer);
  const previousCount = visibleRows;
  const draft = input.value;
  input.value = "";
  selectFeedback(null);
  const questionRow = addMessage("user", message).parentNode;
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
    const payload = { conversation_id: selectedId, question: message, device_control: false };
    if (receipt) payload.feedback_receipt = { id: receipt.id, key: receipt.key };
    const truncated = await streamAgentReply(payload, delta => {
      const follow = nearBottom();
      text.appendData(delta);
      if (follow) scrollDown();
    });
    const follow = nearBottom();
    reply.classList.remove("preserve-space");
    reply.replaceChildren(feedbackReportPreview(text.data));
    visibleRows += 2;
    if (follow) scrollDown();
    notice(truncated ? "回答达到长度上限，可以让助手继续。" : "");
    agentPet.setReplyState("review");
  } catch (error) {
    questionRow.remove();
    reply.parentNode.remove();
    byId("welcome").hidden = previousCount > 0;
    if (!input.value) {
      input.value = draft;
      selectFeedback(receipt);
    }
    await reportError(error);
    // A closed connection may still finish server-side. Reconcile before accepting another turn.
    if (selectedId && (error.mayHaveSaved || error.status === 409)) {
      try {
        const { conversation } = await request(conversationsPath + "/" + encodeURIComponent(selectedId));
        if (conversation.busy || conversation.messages.length > previousCount) {
          if (!conversation.busy && input.value === draft) {
            input.value = "";
            selectFeedback(null);
          }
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

if (location.hash.startsWith("#wall-e-control=")) {
  history.replaceState(null, "", location.pathname + location.search);
}
agentPet.configure(false);
const petAsset = new Image();
petAsset.addEventListener("load", () => {
  agentPet.configure(true);
}, { once: true });
petAsset.src = "/static/assets/agent-pet.webp";
connectSession();
