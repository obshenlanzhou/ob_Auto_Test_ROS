# 知识地图与加载顺序

开放查询先遵循[查询与证据流程](query-workflow.md)，由Skill引用并由MCP初始化直接提供；两种入口共享同一份维护文本。

本目录分三层：**路由**（[routing.md](routing.md)，选路线与确认支持状态）→ **任务指南**（[tasks/README.md](tasks/README.md)，可执行路径，按需加载）→ **参考**。

资料按任务自由查询与组合；工程执行须[遵守适用操作流程](retrieval.md#follow-applicable-procedures)，保留必要前提、顺序、数据语义与收尾。可选示例和实现方式不代替这些要求。

English and other non-Chinese requests, Ubuntu/macOS/Windows command selection: [platform and language guidance](language-platform.md). Keep the same model/version conditions and answer in the user's language.

按官方示例名或功能名称定位时，检索 [公开示例与教程导航](public-topics.md)，再读命中的一项；其中明确列出任务、指南、固定来源及产品/阶段边界，不必一次读取全部主题。

查看 ROS 2 相机坐标系和安装关节时，可在包内搜索型号对应的 Xacro。模型可视化所用的 STL 随[匹配提交的官方 orbbec_description 包](https://github.com/orbbec/OrbbecSDK_ROS2/tree/ffba347cadc96d0457a91af59fc06cdf86052728/orbbec_description)获取；实际外参与安装姿态需结合目标设备核对。

按公开功能表的行为名称查找时，使用[逐项功能导航](feature-inventory.md)。它保留旧表与当前资料的差异，不把历史支持列当作当前设备结论。

寻找中英文手册、固件记录、CAD或认证资料时，使用[官方资料中心收录状态](official-resource-catalogue.md)，区分发现链接、URL关联、实际下载和图文核验。

官方网页正文、Sphinx源文件或图片链接失效时，使用[离线资料入口](source-navigation.md)定位已核对的本地文件，区分原页对应资源与仅供继续任务的替代指南。

只拿到ZIP或客户没有外网时，先读[独立包与离线使用](offline-use.md)，按当前需要准备资料读取、CLI、MCP或相机工程依赖；包内包含可手工填写的stdio配置。

涉及来源冲突时先看[资料差异目录](CONFLICTS.md)，近期已完成的整理与问答沉淀见维护日志。详细结论继续维护在对应主主题中。

## 任务指南

| 文件 | 内容 |
|---|---|
| [tasks/stream-configuration.md#profile-switch-and-persistence](tasks/stream-configuration.md#profile-switch-and-persistence) | 枚举档位、核对实收格式、USB带宽与多流组合、A/B切换与有效配置恢复 |
| [tasks/environment.md](tasks/environment.md) | 客户SDK来源选择、参考快照与运行路径分离、Python wheel资产与运行环境核对 |
| [Linux USB 权限与 udev](tasks/environment.md#linux-usb-permissions) | SDK 打开被拒绝、USB 节点读写权限、官方规则及原用户复测 |
| [tasks/network-camera.md](tasks/network-camera.md) | 网口身份、IP持久性、Windows 网口零帧与解码。零帧时查[实际收包进程与入站 UDP](tasks/network-camera.md#windows-ethernet-no-frames) |
| [tasks/capture.md](tasks/capture.md) | C++/Python 采集、保存、独立回读、释放；[直接采集 V4L2 Z16 的深度单位](tasks/capture.md#direct-v4l2-depth-scale) |
| [tasks/windows-wmf-startup.md](tasks/windows-wmf-startup.md) | Windows WMF首图候选补丁、版本/字节校验、构建部署与复验条件 |
| [tasks/hotplug-recovery.md](tasks/hotplug-recovery.md) | USB事件、按SN重建取流、回调与对象收尾 |
| [tasks/image-formats.md](tasks/image-formats.md) | 彩色/IR编码、RGB/BGR顺序、MJPG与码流边界 |
| [tasks/frame-metadata.md](tasks/frame-metadata.md) | 逐帧字段支持性、曝光/增益/时间单位 |
| [tasks/imu.md](tasks/imu.md) | 加速度/角速度采样、单位、温度与配对 |
| [tasks/parameters.md](tasks/parameters.md) | 参数读写、读回、预设/深度模式 |
| [tasks/manual-controls.md](tasks/manual-controls.md) | 手册控制名称到使用路径、型号差异与表格歧义 |
| [tasks/calibration.md](tasks/calibration.md) | 参数读取、位置与外参方向、ROS TF父子帧、CameraInfo覆盖与重新标定 |
| [tasks/maintenance.md](tasks/maintenance.md) | 固件升级终态、Astra 协议迁移、435Le 分阶段升级、Mega I 网络恢复、用户标定与共享数据存储 |
| [tasks/optical-coordinate-reference.md](tasks/optical-coordinate-reference.md) | 光心、XYZ、安装基准、测距零点和USB V1.6 IMU项目采用值 |
| [tasks/firmware-release-notes.md](tasks/firmware-release-notes.md) | 固件变更、型号和功能专项 SDK 条件、[官方手册与 PCN 附件](tasks/firmware-release-notes.md#firmware-release-attachments) |
| [tasks/data-processing.md](tasks/data-processing.md) | 对齐、点云、滤波；[点云投影、同源取证和单位](tasks/data-processing.md#point-cloud-source-evidence) |
| [tasks/record-replay.md](tasks/record-replay.md) | SDK `.bag` 与 ROS 2 `ros2 bag` |
| [tasks/ros2-consumer.md](tasks/ros2-consumer.md) | ROS 2 话题、QoS、TF、CameraInfo、时间 |
| [workflows/ros1.md](workflows/ros1.md) | ROS 1 存量工程、wrapper 分支迁移、启动、深度编码与排障 |
| [tasks/ros1-field-experience.md](tasks/ros1-field-experience.md) | ROS 1 现场经验、发行变更与升级验证 |
| [tasks/ros2-macos.md](tasks/ros2-macos.md) | Native macOS ROS 2：固定源码移植、隔离依赖及工程验证 |
| [tasks/ros-tools.md](tasks/ros-tools.md) | ROS 统计、延迟、服务测试、多机保存与配对 |
| [tasks/lerobot.md](tasks/lerobot.md) | LeRobot 相机后端与重连 |
| [tasks/lerobot-dshow-startup.md](tasks/lerobot-dshow-startup.md) | Windows DirectShow initial graph, first-frame deadline, cleanup and retry |
| [tasks/gmsl.md](tasks/gmsl.md) | USB/GMSL 切换、板卡身份、精确 BSP 及本地候选、驱动启动后 SerDes 探测 |
| [tasks/gmsl-platforms.md](tasks/gmsl-platforms.md) | ADLINK、Thor 与 Orin 32GB 的板级 BSP、解串器、CSI/VC 和启动验收 |
| [tasks/gmsl-capture.md](tasks/gmsl-capture.md) | GMSL 相机身份、端口选择、单机与多机取流、IR/IMU 和点云 |
| [tasks/gmsl-adaptation.md](tasks/gmsl-adaptation.md) | 新载板驱动/设备树适配与完整客户结果 |
| [tasks/multi-camera.md](tasks/multi-camera.md) | 多机吞吐/同步/D2C、空间标定方法与观测条件 |
| [tasks/synchronization-measurement.md](tasks/synchronization-measurement.md) | PTP状态、触发/曝光独立测量、事件关联与误差判据 |

## 参考

- [cpp-python.md](cpp-python.md)、[ros2.md](ros2.md)、[lerobot.md](lerobot.md)：各入口原则。
- [connections-multicamera.md](connections-multicamera.md)：连接、GMSL、多机合同。
- [data-validation.md](data-validation.md)：数据与产物验收。
- [hardware-reference.md](hardware-reference.md)：型号手册、关键图表与版本差异。
- [retrieval.md](retrieval.md)：按需精确检索 CLI/MCP（勿加载全部 manifest）。
- [diagnosis.md](diagnosis.md)：诊断与恢复；实际执行顺序见[内部诊断路线](workflows/diagnose.md)。

## 证据边界

任务指南的失败分支保留平台、固件和SDK适用条件，不能将某个版本的现象泛化；**不表示当前版本已通过实机验证**。配套示例与文件哈希见 reused-evidence.json；示例说明见 [examples/reused](../examples/reused/README.md)。

[按症状选择相机技术诊断](troubleshooting/README.md)：连接、SDK数据流、ROS数据消费及资源/格式检查。

实际案例入口 / Field cases: [Python integration](cpp-python.md) · [ROS 2 field diagnostics](ros2.md) · [SDK 帧率](troubleshooting/sdk-stream-diagnostics.md) · [时间戳与恢复](tasks/diagnostics-and-time.md) · [IMU](tasks/imu.md) · [双目标定](tasks/calibration.md) · [GMSL CSI/VC](tasks/gmsl-adaptation.md) · [Sync Hub 接入](tasks/sync-hub.md)。

按上游问题症状查操作 / Troubleshoot from upstream cases: [C++ SDK](tasks/sdk-field-experience.md) · [Python](tasks/python-field-experience.md) · [ROS 2](tasks/ros2-field-experience.md) · [固件版本与适用条件](tasks/firmware-release-notes.md)。
