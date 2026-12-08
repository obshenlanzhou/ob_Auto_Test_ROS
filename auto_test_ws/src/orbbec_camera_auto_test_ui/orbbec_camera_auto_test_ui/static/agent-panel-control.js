"use strict";

function mountAgentPanelControl({ decide, onLayout }) {
  const holder = document.getElementById("agentPanelControlAction");
  const template = document.getElementById("agentPanelControlProposal");
  const draft = document.getElementById("agentQuestion");
  let active;

  function status(action, message, error = false) {
    action.status.textContent = message;
    action.status.dataset.error = String(error);
    action.status.hidden = false;
  }

  function copyOutput(action, result, output) {
    if (active !== action || draft.disabled || action.copy.hidden) return;
    const header = `请分析以下测试电脑操作结果（退出码 ${result.exit_code}${result.truncated ? "，输出已截断" : ""}）：\n`;
    const prefix = draft.value ? `${draft.value}\n\n${header}` : header;
    const remaining = draft.maxLength - prefix.length;
    const clip = "\n[输出已截断]";
    if (remaining < output.length && remaining <= clip.length) {
      action.copyStatus.textContent = "输入框空间不足，请缩短草稿后再放入输出。";
      action.copyStatus.hidden = false;
    } else {
      draft.value = prefix + (output.length <= remaining ? output : output.slice(0, remaining - clip.length) + clip);
      draft.dispatchEvent(new Event("input", { bubbles: true }));
      action.copy.hidden = true;
      action.copyStatus.hidden = true;
    }
    draft.focus({ preventScroll: true });
    onLayout();
  }

  async function resolve(action, approve) {
    if (active !== action || action.approve.disabled) return;
    const focusStatus = document.activeElement === (approve ? action.approve : action.dismiss);
    action.approve.disabled = true;
    action.dismiss.disabled = true;
    status(action, approve ? "已批准，正在执行…" : "正在拒绝操作…");
    if (focusStatus) action.status.focus({ preventScroll: true });
    onLayout();
    try {
      const result = await decide(approve, action.conversationId, action.id);
      if (active !== action) return;
      if (approve) {
        if (!Number.isInteger(result?.exit_code)) throw new Error("服务器未返回有效的操作结果。");
        const output = typeof result.output === "string" ? result.output : "";
        status(action, `退出码 ${result.exit_code}${result.truncated ? " · 输出已截断" : ""}`, result.exit_code !== 0);
        action.output.textContent = output || "（无输出）";
        action.output.hidden = false;
        action.copy.hidden = !output;
        action.copy.addEventListener("click", () => copyOutput(action, result, output));
      } else {
        status(action, "已拒绝操作。");
      }
    } catch (error) {
      if (active !== action) return;
      status(action, error?.message || "无法确认操作结果。", true);
    }
    onLayout();
  }

  return {
    show(proposal, conversationId) {
      if (!conversationId || typeof proposal?.id !== "string" || typeof proposal.label !== "string"
          || typeof proposal.device !== "string") return;
      const card = template.content.firstElementChild.cloneNode(true);
      const part = name => card.querySelector(`[data-panel-control-${name}]`);
      part("device").textContent = proposal.device;
      part("label").textContent = proposal.label;
      const action = {
        id: proposal.id, conversationId,
        approve: part("approve"), dismiss: part("dismiss"), status: part("status"),
        output: part("output"), copy: part("copy"), copyStatus: part("copy-status"),
      };
      active = action;
      action.approve.addEventListener("click", () => resolve(action, true));
      action.dismiss.addEventListener("click", () => resolve(action, false));
      holder.replaceChildren(card);
      holder.hidden = false;
      onLayout();
    },
    clear() {
      if (!active) return;
      active = undefined;
      holder.replaceChildren();
      holder.hidden = true;
      onLayout();
    },
  };
}
