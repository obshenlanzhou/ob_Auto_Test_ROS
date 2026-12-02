# ROS 2集成路线

本模块由统一相机Skill按任务加载，无需单独安装。

已有工程先在目标主机使用工程提供的 ROS 环境脚本，在同一个 shell 中启动原消费者。SSH 登录后的默认 Python 缺少 rclpy 时，按工程说明激活环境再验证。文件回放也可以用原生订阅回调核对消息内容和顺序，无需相机。

For an existing project, use its ROS environment script on the target host and launch the original consumer in that shell. For recorded inputs, compare the native subscriber callback payload and order with the source recording.

<a id="空工程--empty-project"></a>

## 空工程 / Empty project / 接入相机 / Add a camera / 安装驱动 / Wrapper installation / Build workspace

1. [确认平台与依赖 / check platform dependencies](../tasks/environment.md#sdk-source-selection)，再[选择驱动与工作区 / select the wrapper and workspace](../ros2.md#select-wrapper)。复用已有 ROS 2 underlay 和兼容驱动。公版 Linux 源码用 `colcon build --packages-up-to orbbec_camera` 构建相机包及工作区依赖。原生 macOS 使用已有适配驱动、随包移植或原生 SDK 发布节点。Reuse the underlay. For the bundled native macOS port, run `prepare_macos_overlay.py` before colcon.
2. [核对相机身份 / identify connected cameras](../tasks/capture.md#discover-connected-devices)。按型号选择 launch，按发现的序列号分配命名空间，用设备信息核对。Select a launch file for the model and confirm which camera each namespace opened.
3. [设置流 / configure streams](../tasks/ros-launch-configuration.md#stream-launch-parameters)。先用型号 launch 的 `--show-args` 核对参数。Example for a Gemini 330 wrapper when both 640×480 profiles at 30 fps are supported（值按设备支持的组合替换） `ros2 launch orbbec_camera gemini_330_series.launch.py enable_color:=true color_width:=640 color_height:=480 color_fps:=30 color_format:=RGB enable_depth:=true depth_width:=640 depth_height:=480 depth_fps:=30 depth_format:=Y16`。从各路实收消息核对尺寸、encoding 和到达率。Compare each received stream's dimensions, encoding and measured rate with the request.
4. [检查图像负载 / validate the received image](../tasks/ros2-consumer.md#image与压缩消息)。在 RGB、深度订阅回调中，用收到的未压缩 `sensor_msgs/msg/Image` 检查 `len(msg.data) == msg.height * msg.step`。`step` 包含行填充。保留实际与预期字节数供复查；使用同一条图像[核对 CameraInfo / check its paired CameraInfo](../tasks/calibration.md#ros-image-and-calibration-checks)。For each received raw Image, compare the actual byte count with `height * step`. The step is bytes per row including padding. Then check its paired calibration. [固定版本字段定义 / Image payload definition](../../upstream/common_interfaces/sensor_msgs/msg/Image.msg#L21-L26)
5. [停止与重开 / stop and reopen](../tasks/capture.md#verify-reopened-streams)。关闭采集节点，重启后接收新消息。Stop the capture node and verify fresh messages after restart.

按所需输出继续 / For the requested outputs

- **标定、内外参与 CameraInfo / Calibration, intrinsics, extrinsics and CameraInfo** — [配对数据](../tasks/calibration.md#ros-camera-calibration)。在同一相机、同一流和处理阶段上核对时间戳、尺寸、光学 `frame_id`、畸变模型与 `D/K/R/P`，再按[同一消息对的检查示例 / paired message checks](../tasks/calibration.md#ros-image-and-calibration-checks)验证这条图像的负载。Match the acquisition stamp, optical frame and actual image geometry, and verify its payload. [固定版本时间和坐标帧语义 / CameraInfo timestamp and frame](../../upstream/common_interfaces/sensor_msgs/msg/CameraInfo.msg#L29-L35) · [畸变与矩阵定义 / CameraInfo calibration fields](../../upstream/common_interfaces/sensor_msgs/msg/CameraInfo.msg)
- **跨流配准 / Depth-to-color geometry** — 核对发布者和编码。固定 wrapper 的数值 `16UC1` 深度为毫米，反投影前用 `Z_m = sample / 1000.0`。Use metre depth and metre translation with the row-major depth-to-color rotation in `p_color = R @ p_depth + t`. CameraInfo `R` is the rectification matrix for its image. [外参消息和转换 / Extrinsics](../tasks/calibration.md#ros-camera-calibration)
- **点云 / Point cloud** — [采集前确定投影、同帧取证和输出单位 / plan projection, source evidence and units before capture](../tasks/data-processing.md#point-cloud-source-evidence)。按实际[消息字段和单位 / message fields and units](../tasks/ros2-consumer.md#pointcloud2-units-and-order)验收。
- **自定义 V4L2 深度发布者 / Custom V4L2 depth publisher** — [核实源流 Z16 的实际单位 / verify the source Z16 unit](../tasks/capture.md#direct-v4l2-depth-scale)，再记录发布时是否换算、发布单位及相应比例。
- **Ubuntu / Linux / WSL2** — 在目标 Linux 环境核对[二进制包与源码路线 / binary and source install](../ros2.md#ros2-binary-or-source)。WSL2 检查[来宾能否访问相机 / guest camera access](../tasks/platform-installation.md#wsl2-与-usb)。
- **Windows** — 原生 PowerShell 使用[匹配的驱动包、移植或 SDK 发布节点 / native driver or SDK publisher](../tasks/platform-installation.md#windows-原生)。WSL2 的 Linux 包在来宾内使用。Use Linux packages inside the WSL2 guest.
- **macOS** — 核对[原生相机驱动候选的固定版本与验证条件 / native build prerequisites](../tasks/ros2-macos.md#固定输入与修改范围)。驱动实际加载的 Orbbec SDK 报 `uvc_open -3` 时，按[原生 USB 打开检查](../tasks/platform-installation.md#macos-native-camera-open)复现 SDK 层访问，再回到所选 ROS 2 入口验收。

## 流组合 / Configure stream profiles / Switch stream profiles

1. [按相机型号选择 launch 和流参数 / match the launch and stream arguments](../tasks/ros-launch-configuration.md#stream-launch-parameters)。从当前设备选定彩色、深度和 IR 的有效 profile 组合，再写入实际 launch 或其支持的配置文件。Select the supported color, depth and IR combination for the current device.
2. [核对参数生效与错误路径 / verify the applied configuration](../tasks/stream-configuration.md#profile-switch-and-persistence)。记录请求、实际消息布局与到达率，切换后重启并读回。保留无效请求的错误和恢复到合法组合后的新帧。Compare the applied configuration, received messages and rate. Keep the rejected request and evidence of fresh frames after restoring a valid combination.

## QoS 不匹配 / QoS mismatch

1. 核对目标话题上[发布端与订阅端的 QoS / offered and requested QoS](../tasks/ros2-consumer.md#端点与qos检查)。Check the resolved topic and type and compare the endpoints for Image and CameraInfo separately.
2. 收到消息后，核对[图像行步长和数据长度 / image stride and payload size](../tasks/ros2-consumer.md#image与压缩消息)，用[配对的标定消息 / matching CameraInfo](../tasks/calibration.md#ros-camera-calibration)检查尺寸、时间和光学帧。
- **TF** — 核对[父子方向及驱动实际发布条件 / transform direction and broadcast conditions](../tasks/calibration.md#ros-tf-direction-frame-conventions-and-static-transforms)。Check the requested frame edge with the driver’s actual settings.

## 多源回放 / Multi-source playback

1. 为每份文件创建[独立读取会话 / independent playback reader](../tasks/record-replay.md#playback-sessions)。按[采集报告核对输入样本 / identify the original samples](../tasks/capture.md#identify-saved-samples)。Bind each reader and output namespace to the device identifier in the recording.
2. 分别保存每源的配置、计数和时间范围。Reopen one reader and verify that the others keep advancing.
3. 按[各相机的命名空间 / per-camera namespace](../tasks/ros2-consumer.md#subscriber-topic-selection)订阅，按源对照实际话题类型和样本。Resolve the topic, compare the received frame with the saved sample, and distinguish [storage time from message header time](../tasks/record-replay.md#rosbag-message-comparison).

## GMSL 触发 / GMSL trigger

1. 核对[主机触发源、相机模式与频率限制 / host trigger, camera mode and rate limits](../tasks/gmsl-synchronization.md#相机模式与主机触发参数是不同配置)。Compare the supported profiles and the requested and restored settings for each port.
2. 对照[实际发生的事件与逐机帧 / recorded events and delivered frames](../tasks/synchronization-measurement.md#log-evidence-layers)。Keep a missing or ambiguous frame visible in the result.

## 录包与回放 / Rosbag recording and playback

1. 分别核对 [rosbag 话题与回放选项 / recorded ROS topics and playback options](../tasks/record-replay.md#ros-2)，按所需流启用订阅并保存配置。Record the selected topics while the original consumer is running.
2. 释放相机，重放到相同消费者，比较[消息的原始数据与计数 / sample payloads and counts](../data-validation.md#原始图像与imu)。Match the original topic, message type and time domain when comparing recordings.

## 中心像素深度 / Center pixel depth

1. 从[原始 Image 消息 / raw Image message](../tasks/ros2-consumer.md#image与压缩消息)核对编码、端序和每行字节数，按中心坐标取像素。Read the selected depth pixel using the message layout.
2. [解码深度并保留无效值 / decode depth and preserve invalid pixels](../tasks/data-processing.md#decode-recorded-rgbd)。根据[深度单位 / depth units](../tasks/ros2-consumer.md#cloud-units)转换有效值，用[配对的 CameraInfo / matched CameraInfo](../tasks/calibration.md#ros-camera-calibration)确定光学坐标系。Keep invalid depth separate from the axial depth in metres.

- **彩色与 IR / Color and infrared** — 检查[像素布局与行步长 / color and IR payload layout](../tasks/image-formats.md#color-infrared-layout)，按流类型保存样本。

## 按任务查找指南 / Task guides

按任务渐进加载（原则见 [ros2](../../knowledge/ros2.md)）：

| 任务 / Task | 指南 / Guide |
|---|---|
| 建立 ROS 2 工作区并选择驱动依赖 / Set up a ROS 2 workspace, driver package and build dependencies | [发行版、deb、源码和已加载版本 / distribution, binary or source install and loaded version](../../knowledge/ros2.md) + [选择已有或公开依赖](../../knowledge/tasks/environment.md#sdk-source-selection) |
| Native macOS / Apple Silicon / RoboStack Jazzy | [原生macOS候选适配](../tasks/ros2-macos.md)：固定提交、补丁、隔离依赖与目标验收 |
| 选型号launch、流/profile、YAML覆盖及实际节点参数 / Select a launch file for the model, stream profiles, YAML overrides and node parameters | [流选择与启动参数](../../knowledge/tasks/ros-launch-configuration.md#按客户要求选择流) + 匹配版本launch源码 |
| 曝光、增益等成像设置与读回 / Configure manual imaging controls and verify actual exposure and gain | [设置前的查询与服务调用后的读回](../tasks/ros-services.md#调用前与结果检查) |
| 服务名、请求/响应、嵌套消息与注册条件 / Service names, request and response types, nested messages and registration conditions | [ros-services](../../knowledge/tasks/ros-services.md) |
| 将Image/IMU/CameraInfo/PointCloud2/TF接入客户节点，处理QoS与时间 / Consume Image, IMU, CameraInfo, PointCloud2 and TF with matching QoS and time domains | [订阅者 QoS 与端点匹配](../tasks/ros2-consumer.md#端点与qos检查)、[TF 方向与发布配置](../tasks/calibration.md#ros-tf-direction-frame-conventions-and-static-transforms)；[独立检查器](../../examples/reused/ros2/subscribe_evidence.py)为可选辅助 |
| 从深度或彩色图像消息读取像素并校验保存的数据 / Consume raw depth or color pixels and verify the saved image payload | [图像布局、行步长与编码](../tasks/ros2-consumer.md#image与压缩消息) |
| 订阅压缩图像或深度并核对解码结果 / Consume compressed images or compressedDepth in an existing subscriber | [压缩图像传输与实际解码](../tasks/ros-advanced.md#压缩图像) |
| 客户要求rosbag录制/回放，或具体故障需要录包定位 / Record or replay a rosbag for a requested capture or diagnosis | [话题录包与订阅端回放 / Record and play back ROS topics](../tasks/record-replay.md#ros-2) |
| 发布和验证深度或彩色点云 / Publish and check an XYZ or XYZRGB point cloud | [两个点云开关与实际话题](../tasks/ros2-consumer.md#深度与彩色点云发布话题--depth-and-colored-pointcloud2-topics)、[投影、同帧取证和输出单位 / projection, source evidence and units](../tasks/data-processing.md#point-cloud-source-evidence)。保存后按[独立读回 PLY 文件 / independently verify the saved point cloud](../tasks/developer-tools.md#verify-exported-cloud)核对坐标、单位、顶点数及颜色。 |
| 读取深度图中心像素的轴向距离，核对点云单位或对齐 / Read centre pixel depth in metres, check point cloud units or alignment | 先读 [ROS发布数据的深度与点云单位](../tasks/ros2-consumer.md#原始深度ros-2-深度-image-与点云各用什么单位--depth-image-and-pointcloud2-units)（已转换的Image与SDK原始帧不同）；测距/反投影还需读 [标定与像素投影](../../knowledge/tasks/calibration.md) 核对畸变及ROI几何，再按需读 [data-processing](../../knowledge/tasks/data-processing.md) |
| 从已录制的对应点估计多机外参 / Estimate camera-to-camera extrinsics from recorded 3D observations | [变换方向、光学坐标系与独立验证 / Fit and verify the rigid transform](../tasks/spatial-alignment.md#recorded-rigid-transform) |
| 多机软件触发、复查采集的触发日志与帧 / Verify software triggers and match recorded events across cameras | [设置并读回同步模式](../tasks/multi-camera.md#software-trigger-readback)、[跨机事件身份与未配对记录](../tasks/synchronization-measurement.md#association-statistics-and-decision) |
| 测量每路实际帧率、帧号缺口与接收间隔 / Measure delivered frame rate, frame gaps and arrival intervals for each stream | [逐流采集与窗口计算](../tasks/stream-evidence.md#单机每流吞吐的任务流程--measure-per-stream-throughput-and-frame-timing) |
| 多机/同步 / Multiple cameras and synchronization | [multi-camera](../../knowledge/tasks/multi-camera.md)、[connections-multicamera](../../knowledge/connections-multicamera.md) |
| 统计、延迟、服务测试与多机数据配对 / Statistics, latency, service testing and matching data across cameras | [ros-tools](../../knowledge/tasks/ros-tools.md) |
| 从已有断连记录判断 ROS 2 订阅何时恢复 / Check subscriber recovery from a recorded USB disconnect | [设备重新枚举与原订阅者的新帧](../tasks/hotplug-recovery.md#original-ros-subscriber)、[区分发布端和订阅端](../troubleshooting/ros-data-diagnostics.md) |
| 无帧、TF/QoS、服务恢复 / Diagnose missing frames, TF or QoS problems and restore services | [诊断与恢复](../../knowledge/diagnosis.md)，需要独立对照时读 [Viewer](../tasks/developer-tools.md#viewer) |
| 设备仍被占用、重开访问失败 / Camera busy or access denied after restarting capture | [核对原持有者、释放句柄 / Check the owner and release the handle](../tasks/stream-configuration.md#capture-owner)、[回调、消费者与释放顺序 / Stop callbacks and release the capture owner](../tasks/frame-lifetime.md#callback-shutdown) |
| USB 断开、重新枚举与节点恢复 / Restore the original ROS consumer after USB disconnect and reconnect | [按设备身份识别重连](../tasks/hotplug-recovery.md#入口对象与身份)、[确认订阅端收到新帧](../tasks/hotplug-recovery.md#输出与验收) |

精确 API 声明或手册接线/引脚/页图：按需用 [retrieval](../../retrieval/run.py) 指南（`lookup-api --name <符号>` / `render-page <manual_id> <page>`），只读命中的条目，不加载全部 manifest。

按实际安装版本选择 launch 和参数，不套用旧版参数表。订阅数据并检查字段，不能只列 topic。普通实时采集及代表消息保存不默认增加rosbag录制/回放；任务包含录包时，才在释放相机后用原消费者验证回放。完成客户要求及相应[data-validation](../../knowledge/data-validation.md)检查后交付。范围外：零拷贝、Isaac ROS。

压缩图像、动态服务与资源调优见 [ros-advanced](../../knowledge/tasks/ros-advanced.md)；SDK JSON优先级见 [advanced-configuration](../../knowledge/tasks/advanced-configuration.md)。
