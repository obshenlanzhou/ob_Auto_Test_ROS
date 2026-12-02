# Python SDK路线

本模块由统一相机Skill按任务加载，无需单独安装。

<a id="空工程--empty-project"></a>

## 空工程 / Empty project / 首次使用相机 / First camera setup

1. 按型号、固件和 wrapper 分支[选择发行包并核对导入 / select the wrapper and verify the import](../tasks/environment.md#python-binding)。适用 v2 时安装 `pyorbbecsdk2` 并用项目解释器导入 `pyorbbecsdk`。Choose the wrapper for the camera before [matching its wheel to Python, ABI and OS / 匹配 wheel](../tasks/platform-installation.md#python-wheel-compatibility)。原生 Windows 缺解释器时按[项目内安装流程 / bootstrap Python on Windows](../tasks/platform-installation.md#native-windows-python-bootstrap)处理并检查目标及临时盘空间。
2. [枚举相机 / enumerate cameras](../tasks/capture.md#discover-connected-devices)。记录解释器与绑定版本。用当前 `DeviceList` 的 `get_device_serial_number_by_index(i)` 读取序列号，按需核对型号、UID 和连接类型。用 `get_device_by_serial_number(serial)` 只打开授权的相机，再用 `get_device_info()` 核对实际序列号和固件。Read identities with the list accessors. `get_device_by_index(i)` acquires a device, so use it only when that device is the selected target. A list index applies to the current enumeration. [macOS 原生 USB 打开失败 / Native USB device-open checks](../tasks/platform-installation.md#macos-native-camera-open)
3. [选择配置 / select profiles](../tasks/stream-configuration.md#profile-switch-and-persistence)。用选中的设备构造 Pipeline，检查收到的每路真实帧，用其尺寸、格式、profile FPS 和负载对照请求。Compare the received frame profiles and payloads with the requested streams.
4. [停止与重开 / stop and reopen](../tasks/capture.md#verify-reopened-streams)。在 finally 中停止已启动的 pipeline，重开后取新帧。Stop the running pipeline during cleanup and check fresh frames on reopening.

按所需输出继续 / For the requested outputs

- **深度 / Depth** — 保存原始帧和同一帧的 `get_depth_scale()`，独立读回有效像素并用比例换算毫米。Save the raw frame and its scale. Independently decode a valid pixel and convert it with that scale. [SDK 帧格式与单位 / SDK frame layout and units](../tasks/capture.md#原始深度样本与本帧比例--read-raw-depth-units-from-the-active-frame) · [直接用 V4L2 时确认 Z16 单位 / verify units for direct V4L2 Z16](../tasks/capture.md#direct-v4l2-depth-scale)
- **标定与内外参 / Calibration, intrinsics and extrinsics** — [读取当前配置内参 / read active-profile intrinsics](../tasks/calibration.md#按当前流的分辨率读取相机内参--read-intrinsics-for-the-active-stream-profile)，保存畸变和外参方向。Record distortion and the direction of the extrinsics.
- **点云 / Point cloud** — [采集前确定投影、同帧取证和输出单位 / plan projection, source evidence and units before capture](../tasks/data-processing.md#point-cloud-source-evidence)，导出后[独立读回 / check the exported cloud](../tasks/developer-tools.md#verify-exported-cloud)。

## 离线依赖 / Offline dependencies

1. 确认[项目解释器和绑定 / project interpreter and SDK binding](../tasks/environment.md#python-binding)。需要实机验证时，在已有环境用项目入口[枚举并核对设备身份 / enumerate and identify the camera](../tasks/capture.md#discover-connected-devices)。Use the prepared environment to run the project with its locked dependencies.
2. 在新虚拟环境中验证[离线安装包 / offline package cache](../offline-use.md#offline-packages)。Install from the supplied wheel directory, run `pip check` and import the binding with that interpreter. Record missing packages before adding any.

需要验证相机数据时 / When checking camera output

- **运行相机程序 / Run the capture application** — [核对实际设备 / identify the connected camera](../tasks/capture.md#discover-connected-devices)，再[核对实际流配置 / verify received frame profiles](../tasks/stream-configuration.md#profile-switch-and-persistence)。
- **深度 / Depth** — [按深度帧比例核对原始数据 / check raw depth samples using the frame scale](../tasks/capture.md#原始深度样本与本帧比例--read-raw-depth-units-from-the-active-frame)。

## 多机并行取流 / Concurrent camera streaming

1. 从[设备列表读取身份 / identify devices in the list](../tasks/hotplug-recovery.md#device-list-identity)，再[按序列号打开 / open by serial](../tasks/capture.md#discover-connected-devices)。先用 `devices = ctx.query_devices()` 获取设备列表，再用 `devices.get_device_serial_number_by_index(i)` 读取序列号、用 `device = devices.get_device_by_serial_number(serial)` 打开选定相机。Both serial methods belong to the returned DeviceList. Keep the output path with the opened camera.
2. 每台设备单独持有采集对象，比较[请求配置与实际帧 / requested and received stream profiles](../tasks/stream-configuration.md#profile-switch-and-persistence)。Keep the device identity, profile and frame counter together when saving a sample.
3. [重开一路 / reopen one stream](../tasks/capture.md#verify-reopened-streams)时，记录其余相机在同一窗口的帧进度。Confirm that the reopened stream still belongs to the original camera.

## 多源回放 / Multi-source playback

1. 为每份文件创建[独立读取会话 / independent playback reader](../tasks/record-replay.md#playback-sessions)。Bind each reader and its output to the device identifier in the recording.
2. 分别保存每源的配置、计数和时间范围。Reopen one reader and verify that the others keep advancing.

## 外触发 / External trigger

1. 以[源事件和逐机收到的帧 / trigger events and received frames](../tasks/synchronization-measurement.md#log-evidence-layers)核对唯一关联。Keep unmatched and ambiguous rows when reporting event coverage.
2. 按[各类测量所需观测 / measurement requirements](../tasks/synchronization-measurement.md#define-the-measurement-before-collection)说明结果能支持的结论。Identify the observation used to measure exposure timing.

## Group Actions / 组播触发请求

1. 根据[型号、版本及发送结果 / supported devices and dispatch results](../tasks/action-command.md#action-request-review)核对发起方与目标配置。Keep the request and readback per device.
2. 对照[事件编号与实际帧 / event identity and delivered frames](../tasks/synchronization-measurement.md#log-evidence-layers)，保留无法唯一关联的请求。Match each recorded request to fresh frames per target where the evidence allows.

## 停止并重启采集 / Stop and restart capture

1. 检查[现有句柄与访问状态 / active owner and access](../tasks/stream-configuration.md#capture-owner)，保存首条失败信息。Preserve the first error and identify which instance owns the camera.
2. 根据[停止回调并释放对象 / stop and release the pipeline](../tasks/frame-lifetime.md#python-pipeline-restart)梳理停止与重开顺序，再[核对新帧 / verify fresh frames](../tasks/capture.md#verify-reopened-streams)。Verify the same device with new payloads after reopening.

## 深度置信度 / Depth confidence

1. 按设备支持项选同宽高、同帧率的[置信度与深度流 / confidence and depth profiles](../tasks/stream-configuration.md#confidence与imu附带数据)。从同一次 `wait_for_frames()` 返回的 `FrameSet` 分别读取 `get_depth_frame()` 和 `get_confidence_frame()`，缺一路就记录未配对。Check both frames in one returned frame set and verify correspondence using the device's timestamps or documented association. [Python 取帧 / Python capture example](../../upstream/pyorbbecsdk/examples/advanced/13_confidence.py#L83-L86)
2. 逐帧检查[曝光、增益与时间元数据 / exposure, gain and timing metadata](../tasks/frame-metadata.md)。Record available fields and their units for each matched sample.

## 网口 RGB-D 记录 / Recorded Ethernet RGB-D data

1. 从随附记录核对[设备与网络接口 / device and network interface](../tasks/network-camera.md#身份与可达性)，比对初次采集与重开时的身份。Use the serial, connection type and network snapshot saved for that capture.
2. [解码彩色并换算深度 / decode color and scale depth](../tasks/data-processing.md#decode-recorded-rgbd)，用每路的实际时间范围核对样本计数。Retain raw inputs, measured spans and invalid depth values.

## 断连记录 / Recorded disconnect

1. 用[记录内的数据进度 / recorded samples and per-stream progress](../tasks/record-replay.md#playback-sessions)对照 USB 在位观测。Keep the observed intervals and the original process identifier with the evidence.
2. 区分[原消费者恢复、重启后取得数据与未恢复 / original consumer or replacement process](../tasks/hotplug-recovery.md#original-ros-subscriber)。Read the saved observations without opening the live camera.

## 诊断包 / Diagnostic bundle

1. [复现原始失败 / reproduce the capture failure](../tasks/diagnostics-and-time.md#reproduce-capture-failure)，保存原命令、目标身份和第一条有效错误。
2. 收集[日志文件和实际配置 / log files and runtime settings](../tasks/diagnostics-and-time.md#sdk日志配置与异常字段)，以[逐流帧号、设备时间与主机到达时间 / per-stream frame and clock observations](../tasks/stream-evidence.md#单机每流吞吐的任务流程--measure-per-stream-throughput-and-frame-timing)定位数据何时停止。Preserve the observations around the first failure.

## 按任务查找指南 / Task guides

按任务渐进加载（原则见 [cpp-python](../../knowledge/cpp-python.md)，路线见 [routing](../../knowledge/routing.md)）：

| 任务 / Task | 指南 / Guide |
|---|---|
| 新建 Python 工程，选择解释器、wheel 与依赖 / Set up a Python project, interpreter and wheel dependencies | [选择已有或公开依赖](../../knowledge/tasks/environment.md#sdk-source-selection)；evdev headers 与安装脚本路径见 [platform-installation](../../knowledge/tasks/platform-installation.md) |
| 客户工程适配 / Integrate into an existing Python project | [cpp-python](../../knowledge/cpp-python.md#python)，沿用项目入口、依赖管理和原有数据路径 |
| 尺寸/格式/FPS选择、配置切换与重启恢复 / Select a stream profile by size, format and frame rate, switch profiles and restore after restart | [选择与启用各路实际 profile](../tasks/capture.md#enable-stream-combination)、[切换及恢复配置](../tasks/stream-configuration.md#profile-switch-and-persistence)，先处理当前请求，不默认扫全表或写硬件预设 |
| 枚举→指定序列号→采集→保存→回读→释放 / Enumerate, select by serial number, capture, save, read back and release | [capture](../../knowledge/tasks/capture.md)；无工程起点时可选用[sdk_capture.py](../../examples/reused/python/sdk_capture.py) |
| get_data副本、指针/字节缓冲、回调与stop收尾 / get_data copies, pointers, byte buffers, callbacks and shutdown | [帧的内存布局](../../knowledge/tasks/frame-lifetime.md)、[慢消费者的有界队列与所有权](../tasks/frame-lifetime.md#队列背压与正常收尾) |
| 只读查询设备固件版本并核对适用条件 / Read installed firmware and check model compatibility | [按打开的设备读回固件 / Read firmware from DeviceInfo](../tasks/parameters.md#read-device-firmware-version)、[核对型号与版本条件 / Check release applicability](../tasks/firmware-release-notes.md#firmware-applicability) |
| 参数读写/读回、预设/深度模式 / Set parameters, read back values, select presets and depth modes | [按 Python 实际属性类型读取范围与当前值](../tasks/parameters.md#按实际类型和范围使用) |
| 标定参数读取 vs 重新标定 / Read calibration parameters or recalibrate | [calibration](../../knowledge/tasks/calibration.md) |
| 中心像素深度与两点测距 / Read centre pixel depth in metres or measure the distance between two 3D points | [轴向深度与到光心的距离](../tasks/calibration.md#depth-axis-and-range)、 [帧标定与测距 / Frame calibration and distance](../tasks/calibration.md#3-像素投影与两点测距) |
| 按序列号选择并只打开目标相机 / Enumerate devices and open a selected camera by serial number | [设备列表与打开后的身份核对](../tasks/multi-camera.md#按序列号打开单台设备--open-one-camera-by-serial-number) |
| 原始深度的单位与每帧比例 / Read raw depth units and sample scale | [Python 深度帧比例](../tasks/capture.md#原始深度样本与本帧比例--read-raw-depth-units-from-the-active-frame) |
| 采集深度置信度与逐帧元数据 / Capture depth confidence and per-frame metadata | [配对 confidence 和 depth](../tasks/stream-configuration.md#confidence与imu附带数据)、[检查各帧支持的字段](../tasks/frame-metadata.md) |
| 录制与离线回放到原有消费者 / Record and replay streams through the existing consumer | [录制与回放](../tasks/record-replay.md)、[检查回放负载](../tasks/capture.md) |
| 对齐、点云、滤波 / Depth alignment, point clouds and filtering | [选择软硬件深度到彩色对齐 / Select software or hardware depth-to-color alignment](../tasks/data-processing.md#硬件d2c与滤波配置)、[导出与核对 XYZ/RGB 点云](../tasks/data-processing.md#点格式单位与颜色) |
| 深度和红外硬件抽降 / Configure hardware decimation for depth and IR | [枚举预设与选择硬件流配置 / Select the hardware decimation profile](../tasks/stream-configuration.md#python-hardware-decimation) |
| `.bag` 录制/回放 / Record and replay an SDK bag | [record-replay](../../knowledge/tasks/record-replay.md) |
| 无帧、重开失败、文件不可读 / Diagnose missing frames, reopen failures or unreadable files | [诊断与恢复](../../knowledge/diagnosis.md)，需要独立对照时读 [Viewer](../tasks/developer-tools.md#viewer) |
| 设备仍被占用、重开访问失败 / Camera busy or access denied after restarting capture | [核对原持有者、释放句柄 / Check the owner and release the handle](../tasks/stream-configuration.md#capture-owner)、[验证新进程重开后的帧 / Verify fresh frames after reopening](../tasks/capture.md#verify-reopened-streams) |
| 从已录制的对应点估计多机外参 / Estimate camera-to-camera extrinsics from recorded 3D observations | [变换方向、光学坐标系与独立验证 / Fit and verify the rigid transform](../tasks/spatial-alignment.md#recorded-rigid-transform) |
| 多机软件触发、复查采集的触发日志与帧 / Verify software triggers and match recorded events across cameras | [设置并读回同步模式](../tasks/multi-camera.md#software-trigger-readback)、[跨机事件身份与未配对记录](../tasks/synchronization-measurement.md#association-statistics-and-decision) |
| 测量每路实际帧率、帧号缺口与接收间隔 / Measure delivered frame rate, frame gaps and arrival intervals for each stream | [逐流采集与窗口计算](../tasks/stream-evidence.md#单机每流吞吐的任务流程--measure-per-stream-throughput-and-frame-timing) |
| 停止后重开或断线重连 / Restart capture, or recover the original camera after disconnect | [验证每轮新帧](../tasks/capture.md#验证停止与重开后的新帧--verify-capture-after-stop-restart-and-reopen)、[按设备身份重新枚举](../tasks/hotplug-recovery.md#入口对象与身份) |
| 保存和恢复相机预设或配置文件 / Save and restore device settings and application configuration | [枚举预设并读回深度模式](../tasks/parameters.md#预设与深度工作模式)、[设备预设 JSON 与重开后的读回](../tasks/advanced-configuration.md#save-restore-settings) |
| HDR 深度采集与合并 / HDR depth capture and merging | [曝光组和主机合并 / Exposure groups and host merge](../tasks/hdr.md) |
| 激光投射器随帧交替、识别帧序号与筛选深度和 IR / Interleave the laser projector and identify or filter depth and IR by frame sequence | [设备交替和帧选择 / Device mode and frame selection](../tasks/laser-interleave.md) |

## Python接口核对

按[检索说明](../retrieval.md)查询固定Python绑定。生成调用或判断接口是否存在时，用方法名、`group=python_member`、所属`parent`及目标commit筛选，再读取`get_api_entry`的完整声明；有`next_offset`时继续读取。`python_class`条目可展开同一条内联类绑定链（字段、属性转换和方法），有分页时读完；它不汇总其他位置追加的绑定。调用某个方法或构造重载时，仍按`python_member`、方法名（构造为`__init__`）和类名查询。同名方法可能属于不同类，不能用C++方法名或另一个类的签名替代。

例如查询`parent=PlaybackDevice, name=__init__`可取得`file`、`preset_path`及默认值；查询`parent=Config, name=enable_stream`后，要选择接收StreamProfile的重载。类名和方法名分别传入，不拼成`Config.enable_stream`作为精确名称。

解释原始缓冲或结构体字段时，另以`group=c_type`查询底层类型（如`OBColorPoint`或`ob_color_point`），不要从Python属性的返回类型猜内存布局。读取完整声明及返回的原始packing指令；指令保留行号但不计算预处理条件或目标ABI，实际字节数和设备输出仍需核对。

| 需要完成的操作 | 固定Python表达式 | 原始声明 |
| --- | --- | --- |
| 已打开设备的SN读回 | `device.get_device_info().get_serial_number()` | [Device与DeviceInfo](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp) |
| 使用已选profile配置流 | `config.enable_stream(profile)` | [Config](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp)；`enable_video_stream`另接收类型及尺寸或decimation配置 |
| 读取Pipeline启用配置 | `pipeline.get_config().get_enabled_stream_profile_list()` | 同一[绑定文件](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp)；仍须与真实帧和原请求对照 |

上述表达式按包内固定源码核对，实际安装版本与硬件效果仍需单独验证。一次搜索为空、类注册的两行文本或截断的文件片段，均不足以宣布“Python没有此接口”。检查所有同名重载、版本过滤与完整类绑定后，仍无证据时报告已检查范围和缺项；不要先写不存在的替代接口。

只读命中的条目，不加载全部manifest。手册接线/引脚/页图按需用`manual-page`、`render-page`。

沿用项目选定的解释器和wheel，记录可直接取得的版本，使用匹配的公开接口；实际库路径的专项核对按[环境诊断条件](../tasks/environment.md#sdk-source-selection)执行。验收见 [data-validation](../../knowledge/data-validation.md)。范围外：零拷贝、Isaac ROS、本地模型部署。

高级流配置/回调：[stream-configuration](../../knowledge/tasks/stream-configuration.md)；JSON/预设/ROI：[advanced-configuration](../../knowledge/tasks/advanced-configuration.md)；设备维护：[maintenance](../../knowledge/tasks/maintenance.md)。按当前任务选读，不一次加载全部。
