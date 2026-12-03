const message = document.getElementById("workspaceStatus");
try {
  const { mountIssueWorkspace } = await import("/static/issue-workspace.js");
  mountIssueWorkspace(document.getElementById("issueCenter"));
  message.hidden = true;
} catch {
  message.dataset.state = "error";
  message.textContent = "暂时无法加载工作台，请刷新后重试。";
}
