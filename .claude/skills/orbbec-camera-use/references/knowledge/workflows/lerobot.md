# LeRobot相机路线

本模块由统一相机Skill按任务加载，无需单独安装。

按任务渐进加载（范围见 [lerobot](../../knowledge/lerobot.md)）：

| 任务 | 加载 |
|---|---|
| 版本、后端选择与文件哈希核对 | [lerobot 任务](../../knowledge/tasks/lerobot.md) |
| 客户配置、相机工厂与数据消费者适配 | [lerobot任务](../../knowledge/tasks/lerobot.md#接入客户已有工程)，保留实际工程接口 |
| 原生OpenCVCamera RGB与重连 | [lerobot任务](../../knowledge/tasks/lerobot.md)；[validate_opencv.py](../../examples/reused/lerobot/validate_opencv.py)为可选辅助 |
| RGB-D、D2C与原子快照 | [lerobot任务](../../knowledge/tasks/lerobot.md)；按明确缺口选择[候选适配器](../../examples/reused/lerobot/rgbd_plugin/pyproject.toml) |
| 选择视频节点并核对序列号 | [capture](../../knowledge/tasks/capture.md)（设备身份） |
| 重连后配置异常、无帧 | [diagnosis](../../knowledge/diagnosis.md) |

精确 API 声明或手册接线/引脚/页图：按需用 [retrieval](../../retrieval/run.py) 指南（`lookup-api --name <符号>` / `render-page <manual_id> <page>`），只读命中的条目，不加载全部 manifest。

macOS 使用 Orbbec 原生 USB 后端并报 `uvc_open -3` 时，按[原生 USB 打开检查](../tasks/platform-installation.md#macos-native-camera-open)验证相机访问。OpenCVCamera 使用 AVFoundation 时，按[实际应用的相机授权](../tasks/platform-installation.md#macos的相机授权与opencv打开失败)核对。

核对插件与框架版本；通过实际 Camera 接口验收，不直接调 SDK 取帧冒充框架集成。原生 OpenCVCamera 仅 RGB，深度需单独核对厂商功能分支或随仓库 RGB-D 示例。本阶段不承诺训练、遥操作或 episode 验收。验收见 [data-validation](../../knowledge/data-validation.md)。
