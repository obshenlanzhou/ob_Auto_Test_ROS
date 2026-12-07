# 相机诊断路线

本模块由统一相机Skill按任务加载，无需单独安装。

macOS 原生 Orbbec SDK 的设备打开报 `uvc_open -3` 时，按[原生 USB 打开检查](../tasks/platform-installation.md#macos-native-camera-open)核对当前进程、接口占用和已授权的采集命令。

1. 读 [diagnosis](../../knowledge/diagnosis.md)，按一次尝试保存原命令、实际设备和配置、退出状态或首个有效错误。排查重开时明确是同一采集对象、同一进程的新对象，还是新进程。按[实收数据与重开核对](../tasks/capture.md#verify-reopened-streams)保留新旧样本，按[回调收尾](../tasks/frame-lifetime.md#callback-shutdown)核对控制路径。 For a restart diagnosis, preserve the original invocation, device and active settings, first error or exit state, and the identity of each capture attempt. Check new data at the affected consumer after reopening.
2. 按症状加载：

| 症状 | 加载 |
|---|---|
| 安装/版本/依赖 | [environment](../../knowledge/tasks/environment.md) |
| Linux USB 打不开、访问被拒绝 / Linux USB access denied | [设备节点与官方 udev 规则](../tasks/environment.md#linux-usb-permissions) |
| Windows 网口相机已开流却零帧 / Windows Ethernet starts streaming but receives zero frames | [实际收包进程与 UDP 入站对照](../tasks/network-camera.md#windows-ethernet-no-frames) |
| 找不到设备、能枚举无帧 | [capture](../../knowledge/tasks/capture.md)（失败分支） |
| 首次成功、立即重开失败 | [停开间隔及资源诊断](../../knowledge/troubleshooting/sdk-stream-diagnostics.md#首次能取流立即重开却无帧) |
| 参数写入无效 | [parameters](../../knowledge/tasks/parameters.md) |
| ROS 无话题/QoS/TF/时间 | [ros2-consumer](../../knowledge/tasks/ros2-consumer.md) |
| LeRobot 重连/节点错误 | [lerobot](../../knowledge/tasks/lerobot.md) |
| GMSL 驱动/端口 | [确认板卡和选包](../tasks/gmsl.md#gmsl-board-identity) · [启动后探测失败](../tasks/gmsl.md#gmsl-probe-first-failure) |
| 文件已生成但不可读 | [data-processing](../../knowledge/tasks/data-processing.md)、[data-validation](../../knowledge/data-validation.md) |

3. PLY格式、WMF首帧、ROS生命周期、LeRobot重连等现象按指南核对版本与条件；已知处理方法不自动证明当前版本也有相同问题。Windows WMF的精确版本与已交付源码候选见[首图就绪指南](../tasks/windows-wmf-startup.md)，按补丁和源文件哈希选用，保留构建/运行待验状态。
精确 API/手册页图：按需用 [retrieval](../../retrieval/run.py) 指南（`lookup-api` / `manual-page` / `render-page`），只读命中条目。

4. 恢复后必须用真实负载复验；输出已观察事实、原因证据、修复/规避、重跑结果与未解决项。

固件升级及共享服务变更须属于当前任务已有授权范围；本模块不新增设备控制授权。

按症状选择[技术诊断指南](../../knowledge/troubleshooting/README.md)，先核对适用版本及观测口径，再验证故障分支。只读当前相关章节，不把单条日志或候选缺帧指标当成根因。

Pipeline状态读后清零、固件日志和时钟域见 [diagnostics-and-time](../../knowledge/tasks/diagnostics-and-time.md)；访问状态见 [stream-configuration](../../knowledge/tasks/stream-configuration.md)。
