# 任务操作路径（索引）

每个任务按同一顺序给出：**入口 → 输入 → 执行 → 输出 → 证据要求 → 失败分支**。执行前先读 [路由](../routing.md) 确认版本与目标；沿 [知识地图](../INDEX.md) 只加载当前任务文件。

| 任务 | 文件 | 适用入口 |
|---|---|---|
| 环境、版本与安装核对 | [environment.md](environment.md) | 全部 |
| C++ / Python 采集、保存、回读、释放 | [capture.md](capture.md) | SDK C++、Python |
| 彩色/IR格式、MJPG解码与通道顺序 | [image-formats.md](image-formats.md) | SDK C++、Python、ROS 2 |
| Frame/像素所有权、回调队列与确定性退出 | [frame-lifetime.md](frame-lifetime.md) | SDK C、C++、Python |
| IMU profile、单位、采样与消费 | [imu.md](imu.md) | SDK C++、Python、ROS 2 |
| 逐帧metadata支持性、原值和单位 | [frame-metadata.md](frame-metadata.md) | SDK C++、Python |
| 参数读写与读回、预设/深度模式 | [parameters.md](parameters.md) | SDK C++、Python、ROS 2 |
| HDR两组曝光、软件合并与ROS参数生效 | [hdr.md](hdr.md) | SDK C++、Python、ROS 2 |
| 标定参数读取、消费者接入与重新标定 | [calibration.md](calibration.md) | SDK C++、Python、ROS 2 |
| 数据处理：对齐、点云 | [data-processing.md](data-processing.md) | SDK C++、Python、ROS 2 |
| SDK 录制/回放、ROS 2 录包/回放 | [record-replay.md](record-replay.md) | Python、ROS 2 |
| ROS 2型号launch、流/profile、YAML与参数生效 | [ros-launch-configuration.md](ros-launch-configuration.md) | ROS 2 |
| ROS 2客户节点消费：话题、QoS、TF、CameraInfo | [ros2-consumer.md](ros2-consumer.md) | ROS 2 |
| LeRobot 相机后端 | [lerobot.md](lerobot.md) | LeRobot |
| GMSL A/B/C 范围 | [gmsl.md](gmsl.md) | GMSL 载板 |
| GMSL 按序列号识别、选流和单机／多机取流 | [gmsl-capture.md](gmsl-capture.md) | Jetson 上的 SDK 或 ROS 2 GMSL 工程 |
| GMSL新载板线路表、VC/CSI、设备树补丁与目标验证 | [gmsl-adaptation.md](gmsl-adaptation.md) | 无现成支持包的明确适配任务 |
| GMSL文件部署、读回、回执与失败恢复 | [gmsl-deployment.md](gmsl-deployment.md) | 支持组合的目标Jetson |
| Jetson-IO版本、活动启动分区与实际写入范围 | [gmsl-jetson-io.md](gmsl-jetson-io.md) | GMSL部署/恢复 |
| GMSL主机触发、相机模式、编码频率与同步证据 | [gmsl-synchronization.md](gmsl-synchronization.md) | 已匹配的GMSL多机组合 |
| 多机吞吐、物理同步、单机 D2C、跨机空间标定 | [multi-camera.md](multi-camera.md) | 多机 |
| 同步集线器版本、拓扑、线缆和针序 | [sync-hub.md](sync-hub.md) | 多机、匹配的同步附件 |
| 按需精确查 API/手册页图 | [../retrieval.md](../retrieval.md) | 全部 |
| 故障诊断 | [../diagnosis.md](../diagnosis.md) | 全部 |

## 通用六步

1. **环境与版本**：记录 OS/架构、解释器或编译器、wrapper/wheel 与**底层 SDK 运行时**实际版本、相机固件。
2. **指定目标**：用设备序列号（SDK）或序列号+端口（ROS 2 `serial_number`）指定设备，不依赖“第一个设备”或固定 `/dev/videoN`。
3. **合法 profile**：从设备实际枚举的 profile 中选择，并保存所选值与枚举结果。
4. **采集/消费**：按任务指南写数据；不用 Viewer 画面代替程序输出。
5. **保存**：保留原始 payload 与元数据（profile、时间戳、帧号、单位）。
6. **独立回读 → 释放**：用独立读取器检查文件/消息，然后停止并重新打开设备确认真实数据。

证据统一要求见 [数据验收](../data-validation.md)。

## 配套示例

四类配套程序见[示例目录](../../examples/reused/README.md)及文件清单。它们提供任务起点，各型号、版本与接口必须按合同分别验证。

## 专项操作

- [Python源码构建、离线输入与wheel验收](python-build.md)
- [访问模式、硬件抽降、回调与队列](stream-configuration.md)
- [USB热插拔事件、指定相机恢复与回调收尾](hotplug-recovery.md)
- [ApplicationConfig、SDK JSON、颜色预设、ROI与视差](advanced-configuration.md)
- [激光交替、序列筛选与左右IR](laser-interleave.md)
- [诊断状态、日志及时间域](diagnostics-and-time.md)
- [ROS压缩话题、服务与性能设置](ros-advanced.md)
- [ROS统计、延迟、服务基准及多机配对工具](ros-tools.md)
- [SDK时间戳、资源基准与批量升级工具](sdk-tools.md)
- [固件、标定、授权材料与用户数据](maintenance.md)
- [C API、Viewer、迁移及无操作效果的旧接口](developer-tools.md)

- [网口连接、DHCP/持久IP/Force IP与压缩图像解码](network-camera.md)
- [Ethernet Group Actions配置、读回与触发](action-command.md)
- [ROS 2服务、字段与任务精确查询](ros-services.md)
- [AE/AWB测试Action：目标、反馈、结果与恢复](ae-awb-action.md)
- [Physis公开规格与操作条件缺口](physis.md)
