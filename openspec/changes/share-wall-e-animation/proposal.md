# Proposal

## Why

WALL-E 动画目前依赖某台测试电脑的用户配置，客户聊天页只能显示静态头像。将动画资源随仓库交付后，其他客户端也能看到同一个角色并预览动作。

## What Changes

- 将本机现用的 WALL-E 动画雪碧图加入仓库，作为测试 Web UI 和客户聊天页的默认角色。
- 客户聊天页复用测试 Web UI 的动画和动作预览，并通过角色状态反馈聊天进度。

## Capabilities

### New Capabilities

- `wall-e-animation` 规定角色动画资源的共享方式和客户端交互。

### Modified Capabilities

## Impact

涉及测试 Web UI、客户聊天页和反馈服务的静态资源路由。
