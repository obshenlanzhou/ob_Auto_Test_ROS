# 仓库工作说明

## 更新服务

更新当前部署所使用的运行时代码或配置后，重启受影响的服务，并验证新版已加载。重启前确认测试任务、结果打包和正在处理的聊天请求已经结束。

- 本机测试 Web UI 使用 `systemctl --user restart orbbec-auto-test-ui.service`。
- 客户反馈服务和 `:8765/wall-e` 使用 `systemctl --user restart orbbec-feedback.service`。
- WALL-E 的共用改动涉及两个入口时，分别重启两个服务。新版入口会在对应会话下一次请求时检查 Gateway 版本，并在版本变化时重新加载该实例。若改动需要立即生效，在实例空闲后重启目标 Gateway。

重启后检查 systemd 服务状态与进程启动时间。本机 Web UI 检查 `/api/status` 和 `/api/config`，客户服务检查 `/health` 和 `/wall-e`。涉及 WALL-E 时，确认对应 Gateway 的启动器版本和工具清单已更新。
