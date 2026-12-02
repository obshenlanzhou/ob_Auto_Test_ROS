# GMSL 相机身份与取流 / GMSL camera identity and capture

已有驱动时先识别运行系统、实际载板和绑定情况。没有对应视频节点、找不到串行器或未确认芯片绑定时，先核对[相机实体拨档与物理链路 / camera mode and physical link](gmsl.md#gmsl-transport-mode)。端口、profile 与固件能力以当前设备读回为准。

<a id="gmsl-select-by-serial"></a>

## 识别相机与链路 / Select the camera by serial and live GMSL UID

客户不知道 CAM 口时，从现场定位。先读活动设备树、驱动日志和 media 拓扑，确认可用的载板、解串器分支及视频节点。如果原厂系统尚未加载对应驱动，核对板型、BSP、模块 ABI、overlay 和回退入口。授权覆盖板级变更及设备发现时，用匹配候选做一次[可回退的识别启动](gmsl-adaptation.md#gmsl-port-overlay)，再从设备身份关联物理口。需要改变未获授权的共用供电、复位或链路，或现场证据仍不能区分目标口时，说明具体缺项再请客户确认。

用当前工程的入口或匹配的官方 SDK 先做一次身份列表检查。核对实际加载的 SDK、平台、固件与 GMSL 支持，再逐项按连接类型和序列号定位。若接口会在枚举期间自动打开或改变其他设备，先从匹配版本的源码或 API 确认行为，优先选择已有的设备选择器或运行时配置缩小范围。只有已验证的 SDK 和选择器确实无法在当前授权范围内完成任务，且源码修改针对已复现的限制时，才构建受影响的 SDK 目标。同一台主机还接着其他相机，本身无需重编 SDK。

When the customer cannot identify the CAM input, resolve the route on the running system. Read the active device tree, driver logs and media topology. On a stock system with no matching driver, first qualify the board, BSP, module ABI, overlay and rollback route. If the authorized scope covers the board change and discovery, boot the qualified candidate once, correlate the serial and UID with the physical input, and open only the requested camera. Ask for the smallest missing detail when evidence remains ambiguous or an additional shared-state change needs approval.

Test the existing integration or a matching official SDK before building an SDK from source. Inspect which library loads and whether discovery only lists identities or also opens or changes devices. Prefer verified runtime settings and existing device selectors. Build the smallest affected SDK target only after reproducing a limitation the available compatible SDK and selectors cannot address within the task's authorization.

遍历当前设备列表中的所有索引。先读连接类型，再读每个 GMSL 条目的序列号和 SDK UID。候选可有任意数量。用任务指定的序列号做精确匹配，恰有一个匹配时，只对它调用打开接口。零匹配时继续核对链路和枚举结果，重复匹配时先核对 UID 与物理链路，直到唯一识别目标。打开后读回实际设备身份、固件和传感器，再取流。ROS 2 可以使用实际枚举的 `gmsl2-…` UID 作为 `usb_port` 选择器。使用序列号时也要从节点核对实际绑定，特别是系统中同时接有 USB 相机时。

| 接口 | 在创建设备前读取身份 |
| --- | --- |
| C++ SDK v2 | `Context::queryDeviceList()`，逐项读取 `getConnectionType(i)`、`getSerialNumber(i)`、`getUid(i)`，再用 `getDevice(i)` 打开已核对的项。 |
| Python SDK v2 | `Context.query_devices()`，逐项读取 `get_device_connection_type_by_index(i)`、`get_device_serial_number_by_index(i)`、`get_device_uid_by_index(i)`，再用 `get_device_by_index(i)` 打开已核对的项。 |
| ROS 2 | 使用当前安装的型号 launch，显式设置每台 `camera_name` 和选择器。启动后从各命名空间的 `get_device_info` 或相应设备日志核对实际序列号与连接。 |

用实测连接表将物理口、解串器／mux 分支、设备序列号和 SDK UID 对应起来。SDK 的 `gmsl2-…` UID、Linux `/dev/videoN` 和载板丝印采用各自的编号。换线后重新枚举并实测对应关系。需要跟踪 CSI 或 VC 时查[逐路 GMSL 连接表](gmsl-adaptation.md#gmsl-link-map)。

Enumerate every entry in the current list. Read connection type first, then serial and UID from each GMSL entry. The list may contain any number of GMSL cameras. Filter by the exact requested serial and open only the single matching index. If it is missing, check the link and enumeration. If more than one entry matches, resolve their live UIDs and physical links before opening a device. Use the live UID when a ROS 2 launch expects a GMSL port selector. Correlate the carrier connector, deserializer branch and media route from the actual board before attributing missing frames to a port. [C++ device list](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp) · [Python device-list binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp) · [ROS 2 driver](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp).

<a id="gmsl-capture-baseline"></a>

## 单机、并发与重开 / Verify per-camera and concurrent capture

1. 按序列号绑定每台设备，枚举请求传感器的 stream profile，选定实际支持的格式、尺寸和帧率。先保存同步模式读回。需要无外部触发的单机基线时使用设备确认支持的独立模式，并按任务需要恢复任何临时改动。
2. 用原工程入口逐台取得所需负载。将同一组条件用于并发，每台设备保留独立 pipeline 或 ROS 命名空间。在共同采集窗口按序列号和流记录非空有效字节、独立帧数、帧号／时间戳、错误以及实际窗口。若单开通过而双开无帧，先核对解串器 pipe、目的 VC 和 CSI 路由。用实际连接表判断是否命中[已知的 FG12 共享 VC 案例](gmsl-adaptation.md#fg12-shared-vc)。
3. 结束所有本任务的流并释放设备。需要重开时，在新进程用同样身份与输入取得真实帧。保存一次成功的原始样本及其格式、单位和读回。完整证据见[流验收](stream-evidence.md)与[原始数据检查](../data-validation.md)。

First prove each requested stream on each selected serial, then prove overlap in a common observation window. A visible device or a frameset with one requested stream missing does not pass concurrent RGB-D. Keep independently sampled payloads. If the user requests shared triggering, also verify the live sync configuration, the single trigger owner, and the frame behavior before, during, and after the trigger in the [GMSL synchronization guide](gmsl-synchronization.md).

遇到 `Signal lost`、`No input source was detected`、打开设备长时间未返回，或本次启动找不到目标 video 节点，先用[只读分层排查](gmsl-adaptation.md#gmsl-kernel-wait)。即使最初能枚举，也要核对当前是否还有对应节点及挂起的采集调用。 / If a GMSL node disappears, an open call stalls, or the pipeline reports a missing input signal, start with the [read-only checks](gmsl-adaptation.md#gmsl-kernel-wait).

<a id="gmsl-ros2-capture"></a>

## ROS 2 实机入口与消息验收 / Run and verify a GMSL ROS 2 wrapper

对照当前 wrapper 的 `ros2 launch orbbec_camera <型号 launch> --show-args`。Gemini 335Lg 在已检查的发行版走 `gemini_330_series.launch.py`。给每台相机独立的 `camera_name` 和明确的序列号或当前 GMSL UID。若需要单机独立基线，选设备已确认支持的独立模式及 profile，关闭当前任务对主机触发器的控制。并发时分别核对节点绑定的型号、序列号、同步模式和实际流配置。

如果 launch 已启动容器，但加载组件失败，查看容器的 `Load Library` 和 `dlopen` 日志。在同一个运行环境检查该日志指定的实际组件库，例如 `liborbbec_camera.so`，用 `ldd -r` 定位其依赖和符号。补齐当前 ROS 发行版和架构对应的依赖，再启动组件。实际服务及示例的选择器以已安装版本为准。

若日志报 `Failed to open shared memory orbbec_device_lock`，检查 wrapper 的运行用户、`/dev/shm` 和已有进程。两台相机的节点应保留一致的设备锁作用域。为控制 `/dev/camsync` 调整运行环境时，核对当前驱动的访问授权及同组节点的共享锁。

在一个订阅进程中订阅各相机实际的 `Image` 和 `CameraInfo`，按 `frame_id` 和 header 时间戳逐流核对对应。保存可读的消息负载、消息数、共同窗口和主题所属序列号。可复用[现有订阅取证工具](../../examples/reused/ros2/subscribe_evidence.py)的重复 `--topic` 参数，用[数据验收方法](../data-validation.md)独立复查样本与时间窗。

采集前等待目标主题各有有效消息。采集后用实际首末到达时间核对公共窗口，并将发现和初始化所用时间保留在运行记录中。若窗口短于任务门槛，保留本轮数据并延长下一轮的采集时间。

在 FG12-16CH 的 Humble ARM64 实机上，wrapper 2.10.7 通过序列号和实时 GMSL UID 分别绑定两台 335Lg，并完成独立与并发 RGB-D 取流。该版 launch 的 `trigger_out_enabled` 默认值为 `true`。现场独立模式测试后，两台相机的该字段读回从 `false` 变为 `true`。恢复时读取并核对整份相机同步配置，包括输出使能和延迟字段。

现场双机使用 640×480、配置 30 fps 的 RGB8 与 16UC1，四条图像流的实测共同窗口为 13.418 秒。按各流实际首末到达时间计算为约 29.44–29.83 帧／秒。每条收到的图像在同一相机、同一流找到时间戳和 `frame_id` 一致的 `CameraInfo`。

<a id="gmsl-dual-bag"></a>

## 双机录包和回放 / Record and replay multiple GMSL cameras

按[ROS 2 录包流程](record-replay.md)显式选择两台相机的目标主题。保存包的 `info`、实际各主题计数和采集窗口。回放验收时退出相机采集节点，避免将现场新帧误记为回放帧。对 `Image` 和 `CameraInfo` 保留主题身份、header 时间戳、`frame_id` 和代表样本。反序列化后按字段与包内消息核对，重序列化的字节填充可随实现变化。

如果回放订阅计数小于包内计数，保留两组计数并检查 DDS 匹配、QoS、队列和回放速率。需要完整交付时重新验收每条主题的计数，并核对顺序及实际负载。回放计数和现场采集丢帧属于不同观测。

现场 SQLite3 包录下双机共八个 RGB-D 和 CameraInfo 主题、952 条消息。默认 best-effort 订阅的部分图像计数低于包内计数。独立订阅先启动，随后用匹配的 reliable QoS 和适合消费端的回放速率，八条主题的消息计数全部与包相等，各主题代表样本反序列化后与已存消息一致。

<a id="gmsl-capture-imu-point-cloud"></a>

## 红外、IMU 与单机 RGB-D 点云 / IR, IMU, and per-camera RGB-D point clouds

先核对实际传感器和 profile。请求双路红外时分别采集左／右 IR。IMU 分别验证加速度和角速度，保存实际采样配置、时间戳及单位。各流可以分批到达。使用 [SDK 传感器接口](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Sensor.hpp)、[Python 实机采样示例](../../examples/reused/python/sdk_capture.py)或原工程的接收入口，逐流核对有效负载和共同窗口。使用 `wait_for_frames()` 或 ROS 2 订阅时，逐路检查帧或消息是否存在。

在 FG12-16CH 的 L4T 36.4.3 / 驱动 1.2.16 / 双 335Lg 固件 1.6.00 上，两台相机分别验证了 RGB、深度、双路 IR、加速度和角速度。Python wheel `pyorbbecsdk2 2.1.3` 所加载的 SDK 报告版本为 2.10.6。两台并发时使用各自的序列号和输出目录，在同一个主机单调时钟上验证十二路共同窗口。采样覆盖与实际吞吐分别记录。

点云用一次同源 RGB-D 帧，保存实际的相机内参、深度比例、单机深度到彩色的外参和生成点云的坐标系。SDK 软件 D2C 使用 `AlignFilter` 对齐到彩色流，再由 `PointCloudFilter` 生成 `RGB_POINT`。软件对齐的 raw 点阵和有序导出 PLY 可以逐点核对 XYZ 与 RGB。现场两台分别检验了 274,977 和 289,026 个有效点，颜色还与同帧图像的有效像素逐点一致。要验物理几何精度或将两台点云叠加，再按[跨机空间标定](multi-camera.md#4-跨机空间标定)用独立标定和观察证据。
