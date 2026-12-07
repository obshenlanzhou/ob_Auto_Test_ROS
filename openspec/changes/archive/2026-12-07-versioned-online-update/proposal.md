# Proposal

## Why

在线更新当前按上游分支的最新 commit 提示用户更新。`main` 与 `develop` 需要分别发布稳定版和内测版，让用户能用版本号确认自己安装的版本，以及即将安装的版本。

## What Changes

- 将跟踪 `main` 的安装识别为稳定版，跟踪 `develop` 的安装识别为预览版，分别手动发布 `vX.Y.Z` 和 `vX.Y.Z-beta.N` 标签。
- **BREAKING** 两个官方渠道改为按发布标签检查更新。发布者通过标签决定哪些提交可以在线交付。
- 在线更新弹窗展示当前渠道、更新来源、当前版本号和目标版本号，在详情中提供短提交号。安装仍使用已确认的完整提交和 Git 快进。
- 已有 Git 安装和 Gitee `main` ZIP 安装可沿用现有入口迁移。没有精确发布标签的安装显示「未标记版本」及短提交号。

## Capabilities

### New Capabilities

- `online-update` 规定本机 Web UI 的更新渠道、版本识别、目标选择、安装和存量迁移。

### Modified Capabilities

## Impact

涉及 Git 更新器、Web UI 更新接口与弹窗、现有 Git 和 ZIP 安装流程，以及 GitHub 源仓库与 Gitee 镜像的发版说明。
