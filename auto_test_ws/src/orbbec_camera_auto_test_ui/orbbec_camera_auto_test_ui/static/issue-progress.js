const message = document.getElementById("receiptStatus");
// A hash link would replace the receipt key and break bookmarked progress.
document.getElementById("skipReceipt").addEventListener("click", () => document.getElementById("receipt").focus());
const match = /^#([1-9]\d{0,18})\.([a-f0-9]{64})$/.exec(location.hash);
if (!match) {
  message.dataset.state = "error";
  message.textContent = "请打开提交反馈后获得的完整进度链接。";
} else {
  const baseUrl = "/api/feedback/progress/" + match[1];
  try {
    const response = await fetch(baseUrl + "/session", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: match[2] }),
    });
    if (!response.ok) throw new Error((await response.json()).error);
    const { mountIssueWorkspace } = await import("/static/issue-workspace.js");
    mountIssueWorkspace(document.getElementById("receiptWorkspace"), { issueId: Number(match[1]), baseUrl, readOnly: true });
    message.hidden = true;
  } catch (error) {
    message.dataset.state = "error";
    message.textContent = error.message || "暂时无法打开问题回执，请刷新后重试。";
  }
}
