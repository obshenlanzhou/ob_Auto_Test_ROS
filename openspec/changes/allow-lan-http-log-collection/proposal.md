# Proposal

## Why

公司内网反馈服务使用 HTTP，测试问题无法在提交时自动采集日志。允许在内网直接提交登录密码，可以沿用现有反馈服务地址。

## What Changes

- 内网 HTTP 反馈支持提交设备 SSH 登录密码并自动采集测试日志。
- 本机测试 Web UI 根据反馈地址提供密码输入框，接收服务根据实际连接来源判断是否接收 HTTP 远程日志请求。

## Capabilities

### New Capabilities

- `feedback-remote-log-collection` 规定如何随反馈提交授权并采集测试日志。

### Modified Capabilities

## Impact

涉及测试 Web UI 的反馈转发、反馈接收接口及内网部署说明。
