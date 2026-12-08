"use strict";

const AGENT_STREAM_LIMIT = 2 * 1024 * 1024;

function agentSshInfoText(info) {
  const { host, port, username } = info || {};
  if (typeof host !== "string" || !/^[A-Za-z0-9_.:-]{1,253}$/.test(host)
      || !Number.isInteger(port) || port < 1 || port > 65535
      || typeof username !== "string" || !/^[A-Za-z0-9_.-]{1,64}$/.test(username)) {
    throw new Error("无法识别本机 SSH 信息。");
  }
  return `本机 SSH 地址 ${host}，端口 ${port}，用户名 ${username}。`;
}

function addAgentSshInfoToDraft(input, info) {
  const text = agentSshInfoText(info);
  const draft = input.value.trimEnd();
  if (draft.split("\n").includes(text)) {
    input.focus({ preventScroll: true });
    return;
  }
  const value = draft ? `${draft}\n\n${text}` : text;
  if (value.length > input.maxLength) throw new Error("输入框空间不足，请缩短草稿后重试。");
  input.value = value;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.focus({ preventScroll: true });
}

async function streamAgentReply(request, receiveText, path = "/api/agent/analyze/stream", options = {}) {
  const interrupted = Object.assign(new Error("回复连接中断，请重新发送。"), { mayHaveSaved: true });
  const invalidResponse = "收到的回复格式无效，请重新发送。";
  const response = await fetch(path, {
    ...options,
    method: "POST",
    headers: { ...options.headers, "Content-Type": "application/json", "Accept": "application/x-ndjson" },
    body: JSON.stringify(request),
  }).catch(() => {
    throw interrupted;
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw Object.assign(new Error(payload?.error || "回复失败，请重新发送。"), { status: response.status });
  }
  if (!response.body || !/^application\/x-ndjson(?:\s*;|$)/i.test(response.headers.get("Content-Type"))) {
    throw new Error(invalidResponse);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let pending = "";
  let bytesRead = 0;
  try {
    for (;;) {
      const { value, done } = await reader.read().catch(() => {
        throw interrupted;
      });
      if (done) throw interrupted;
      bytesRead += value.byteLength;
      if (bytesRead > AGENT_STREAM_LIMIT) throw new Error("回复超过大小限制，请重新发送。");
      try {
        pending += decoder.decode(value, { stream: true });
      } catch (_) {
        throw new Error(invalidResponse);
      }
      let newline = pending.indexOf("\n");
      while (newline !== -1) {
        const line = pending.slice(0, newline);
        pending = pending.slice(newline + 1);
        if (line.trim()) {
          let event;
          try {
            event = JSON.parse(line);
          } catch (_) {
            throw new Error(invalidResponse);
          }
          if (event?.type === "delta" && typeof event.text === "string") {
            if (event.text) receiveText(event.text);
          } else if (event?.type === "done" && typeof event.truncated === "boolean") {
            return event.truncated;
          } else if (event?.type === "error") {
            throw new Error(event.error || interrupted.message);
          } else {
            throw new Error(invalidResponse);
          }
        }
        newline = pending.indexOf("\n");
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
