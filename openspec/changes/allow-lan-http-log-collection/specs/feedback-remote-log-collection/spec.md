# Spec Delta

## Purpose

定义测试工具在提交问题时如何向反馈服务提供当次 SSH 登录授权，让局域网部署能随反馈采集指定测试任务的日志。

## ADDED Requirements

### Requirement: 内网 HTTP 自动采集

本机测试 Web UI SHALL 在反馈服务使用局域网 HTTP 地址或 HTTPS 时提供设备密码输入框。测试工具和接收端 SHALL 在 HTTP 下依据连接对端限制密码提交范围。

#### Scenario: 内网反馈服务

- **WHEN** 测试工具直接连接局域网 HTTP 反馈服务，且请求实际来自内网地址
- **THEN** 测试工具通过普通 HTTP 请求正文传递用户填写的密码，接收服务按现有 SFTP 流程读取测试日志

#### Scenario: 公网 HTTP 连接

- **WHEN** 测试工具通过 HTTP 连接到公网反馈地址，或接收服务通过 HTTP 收到来自公网地址的远程采集请求
- **THEN** 相应服务拒绝密码转发或采集，并提示公网连接使用 HTTPS

### Requirement: 当次密码仅参与 SSH 登录

反馈接收端 SHALL 只在当次采集时使用密码，校验设备的 SSH 主机密钥，并在 Issue 中保存采集到的日志摘录。

#### Scenario: 提交并采集成功

- **WHEN** 合格请求的 SSH 登录和读取完成
- **THEN** 反馈接收端返回提交回执，Issue 材料包含日志摘录且没有密码字段
