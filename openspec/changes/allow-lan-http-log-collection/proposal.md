# Proposal

## Why

公司内网反馈服务使用 HTTP。客户需要直接提交测试问题，由后台 Agent 登录设备获取日志，省去在反馈服务器上为新设备登记 SSH 主机密钥的步骤。

## What Changes

- 内网 HTTP 反馈支持提交设备 SSH 登录密码并自动采集测试日志。
- 本机测试 Web UI 根据反馈地址提供密码输入框，接收服务根据实际连接来源判断是否接收 HTTP 远程日志请求。
- 接收服务保存反馈并返回回执，由 Agent 在后台使用已保存的设备信息和登录密码，采集任务输出和相机启动日志。
- 在问题的原始反馈中展示设备信息，本机 Issue 工作台可以按需查看仍在保存期内的登录密码。

## Capabilities

### New Capabilities

- `feedback-remote-log-collection` 规定如何随反馈提交授权并采集测试日志。

### Modified Capabilities

## Impact

涉及反馈表单、接收接口、Agent 分析队列、Issue 工作台和内网部署说明。
