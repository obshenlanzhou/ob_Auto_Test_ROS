# C++ SDK路线

本模块由统一相机Skill按任务加载，无需单独安装。

## 空工程 / Empty project

1. [选择 SDK 依赖 / select the SDK](../tasks/environment.md#sdk-source-selection)。按实际型号、协议、固件及目标架构选 SDK。`1.x`/`2.x` 的 OpenNI/UVC 规则只适用于[迁移指南列出的型号 / listed migration models](../tasks/environment.md#sdk-firmware-compatibility)，Gemini 330 的受支持 `1.8.x` 固件使用 SDK v2。[独立 CMake 工程 / out-of-tree CMake app](../cpp-python.md#cpp-sdk-linking)使用同一安装的公开头文件（含生成的 `Export.h`）、`OrbbecSDKConfig.cmake` 与目标架构库。Use the public headers, generated `Export.h`, CMake config and library for the target architecture from the same SDK installation. [核对编译输入和运行库 / verify the installed build inputs and loaded library](../tasks/capture.md#cpp-capture-build) · [固定版平台 / Pinned platforms](../../upstream/OrbbecSDK_v2/README.md#13-supported-platforms) · [安装包 / Release assets when required](https://github.com/orbbec/OrbbecSDK_v2/releases)
2. [枚举相机 / enumerate cameras](../tasks/capture.md#discover-connected-devices)。按任务范围选定序列号，打开目标设备并核对身份。需要一台相机时选择符合要求的授权设备。Open the camera or cameras required by the task and verify their identities. 在 macOS 原生 USB 上遇到 `uvc_open -3` 时，按[已构建 C++ 程序的权限对照](../tasks/platform-installation.md#macos-native-camera-open)检查占用，在已有授权下执行同一绝对路径的采集程序并读回保存的帧。
3. [选择配置 / select profiles](../tasks/stream-configuration.md#profile-switch-and-persistence)。按流类型从设备支持列表启用完整 profile。取到 FrameSet 后逐路核对收到帧的宽、高、格式、profile FPS 和有效负载，并记录超时或缺帧。Compare each received frame’s actual profile and payload with the request. Report a missing stream or timeout explicitly.
4. [停止与重开 / stop and reopen](../tasks/capture.md#verify-reopened-streams)。验证重开时，分开保存首次采集、同一 Pipeline `stop()` 后再次 `start(config)`、原进程退出后新进程重开的新帧和日志。Keep distinct evidence for initial capture, restart on the same pipeline object, and reopening in a fresh process. A second object in the same process exercises a separate lifecycle.

按所需输出继续 / For the requested outputs

- **标定与内外参 / Calibration, intrinsics and extrinsics** — [读取当前配置内参 / read active-profile intrinsics](../tasks/calibration.md#按当前流的分辨率读取相机内参--read-intrinsics-for-the-active-stream-profile)，保存畸变和外参方向。Record distortion and the direction of the extrinsics.
- **深度 / Depth** — 保存深度帧和[本帧比例 / frame scale](../tasks/capture.md#原始深度样本与本帧比例--read-raw-depth-units-from-the-active-frame)。直接用 Linux V4L2 时[单独确认 Z16 的单位 / verify units for direct V4L2 Z16](../tasks/capture.md#direct-v4l2-depth-scale)。
- **点云 / Point cloud** — [采集前确定投影、同帧取证和输出单位 / plan projection, source evidence and units before capture](../tasks/data-processing.md#point-cloud-source-evidence)，导出后[独立读回 / check the exported cloud](../tasks/developer-tools.md#verify-exported-cloud)。

## 实时相机输入 / Live camera input

1. 保留已有工程的文件或订阅输入和调用方式，在需要实时输入的既有 CMake 目标上[链接工程选定的 SDK / link the project SDK with CMake](../cpp-python.md#cpp-sdk-linking)。
2. [枚举目标设备 / select the connected camera](../tasks/capture.md#discover-connected-devices)，[选择所需的彩色和深度流 / select color and depth profiles](../tasks/capture.md#enable-stream-combination)，把有效帧送到已有消费者。
3. [读取原始深度和本帧比例 / read the raw depth and frame scale](../tasks/capture.md#原始深度样本与本帧比例--read-raw-depth-units-from-the-active-frame)，验证原有入口和[重新取流 / reopen and validate fresh frames](../tasks/capture.md#verify-reopened-streams)。

- **深度处理与点云 / Depth processing and point clouds** — 有几何输出时[采集前确定同帧数据、投影依据和比例 / plan source evidence, projection and scales before capture](../tasks/data-processing.md#point-cloud-source-evidence)。

## 选择和验证流配置 / Select stream profiles / Switch stream profiles

1. 每种传感器分别用 `Pipeline::getStreamProfileList(sensorType)` 读取支持列表，按请求的宽、高、格式和 FPS 选项。逐项用 `Config::enableStream(profile)` 启用所需流。Use the actual sensor type and enable each selected profile. [C++ 配置及 Pipeline 声明 / Config and Pipeline declarations](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp)
2. 启动后用 `waitForFrameset(timeoutMs)` 取帧，逐路比较收到的宽、高、格式和 profile FPS 与请求值，并核对非空负载。Record a timeout, a missing frame or a mismatched profile as a separate outcome. Keep the requested, configured and received profiles together. [实际配置与切换 / Applied profiles and reconfiguration](../tasks/stream-configuration.md#profile-switch-and-persistence)

## 离线依赖 / Offline dependencies

1. 按[目标平台与架构 / target platform and architecture](../language-platform.md#select-the-execution-environment)核对[本机依赖缓存 / local dependency cache](../offline-use.md#offline-packages)，用项目选定的 SDK 和工具链[构建已有目标 / build the existing target](../cpp-python.md#在客户工程中链接公开sdk)。Keep the prepared build available.
2. 在新构建目录用相同输入重新配置并编译。Configure, build and run from a fresh build directory. Record the first missing dependency if the supplied cache is incomplete.

需要验证相机数据时 / When checking camera output

- **深度 / Depth** — [按实际格式读回彩色和深度原始样本 / read the captured color and raw depth samples back with their recorded layouts](../tasks/data-processing.md#decode-recorded-rgbd)，按[本帧的深度比例核对单位 / check units using the captured frame scale](../tasks/capture.md#原始深度样本与本帧比例--read-raw-depth-units-from-the-active-frame)。
- **运行相机程序 / Run the capture application** — [核对实际设备 / identify the connected camera](../tasks/capture.md#discover-connected-devices)，再[核对实际流配置 / verify received frame profiles](../tasks/stream-configuration.md#profile-switch-and-persistence)。

## 多机并行取流 / Concurrent camera streaming

1. 从[设备列表读取身份 / identify devices in the list](../tasks/hotplug-recovery.md#device-list-identity)，再[按序列号打开 / open by serial](../tasks/capture.md#discover-connected-devices)。Use `getSerialNumber(i)` / `getDeviceBySN(serial)` and keep the output path with the opened camera.
2. 每台设备单独持有采集对象，比较[请求配置与实际帧 / requested and received stream profiles](../tasks/stream-configuration.md#profile-switch-and-persistence)。Keep the device identity, profile and frame counter together when saving a sample.
3. [重开一路 / reopen one stream](../tasks/capture.md#verify-reopened-streams)时，记录其余相机在同一窗口的帧进度。Confirm that the reopened stream still belongs to the original camera.

## 多源回放 / Multi-source playback

1. 为每份文件创建[独立读取会话 / independent playback reader](../tasks/record-replay.md#playback-sessions)。Bind each reader and its output to the device identifier in the recording.
2. 分别保存每源的配置、计数和时间范围。Reopen one reader and verify that the others keep advancing.

## 吞吐测量 / Throughput measurement

1. 从收到的帧计算[逐流速率和帧号缺口 / per-stream rate and frame-number gaps](../tasks/stream-evidence.md#单机每流吞吐的任务流程--measure-per-stream-throughput-and-frame-timing)。Record the active profiles and count accepted frames in a fixed measurement window.
2. 分别记录[设备时间与主机时间 / device and host clock domains](../tasks/diagnostics-and-time.md#时间戳与时钟选择)。Keep resets in the trace and calculate rates within each clock domain.

## 停止并重启采集 / Stop and restart capture

1. 检查[现有句柄与访问状态 / active owner and access](../tasks/stream-configuration.md#capture-owner)，保存首条失败信息。Preserve the first error and identify which instance owns the camera.
2. 根据[停止回调并释放对象 / stop and release the pipeline](../tasks/frame-lifetime.md#callback-shutdown)梳理停止与重开顺序，再[核对新帧 / verify fresh frames](../tasks/capture.md#verify-reopened-streams)。Verify the same device with new payloads after reopening.

## 连接中断 / Connection interruption

1. 保存[首条错误、流状态及真实帧 / first error and actual frame evidence](../tasks/diagnostics-and-time.md#reproduce-capture-failure)，记录最后正常与首次异常观测。
2. 从[设备变化列表 / device-change lists](../tasks/hotplug-recovery.md#device-list-identity)匹配返回的相机，按[原进程或新进程 / process-level recovery](../tasks/hotplug-recovery.md#original-ros-subscriber)核对恢复后的负载。

## 诊断包 / Diagnostic bundle

1. [复现原始失败 / reproduce the capture failure](../tasks/diagnostics-and-time.md#reproduce-capture-failure)，保存原命令、目标身份和第一条有效错误。
2. 收集[日志文件和实际配置 / log files and runtime settings](../tasks/diagnostics-and-time.md#sdk日志配置与异常字段)，以[逐流帧号、设备时间与主机到达时间 / per-stream frame and clock observations](../tasks/stream-evidence.md#单机每流吞吐的任务流程--measure-per-stream-throughput-and-frame-timing)定位数据何时停止。Preserve the observations around the first failure.

## 按任务查找指南 / Task guides

按任务渐进加载（原则见 [cpp-python](../../knowledge/cpp-python.md)）：

| 任务 / Task | 指南 / Guide |
|---|---|
| 新建独立 C++ 工程，选择 SDK、CMake 和运行时库 / Start a C++ project and select SDK and build dependencies | [选择已有或公开依赖](../../knowledge/tasks/environment.md#sdk-source-selection)；发行包目录与平台工具链 / release layout and platform toolchain 见[platform-installation](../../knowledge/tasks/platform-installation.md) |
| 现有 C 程序取流、读取中心深度、回收对象 / Capture depth in a C application, check errors and release objects | [公开 C API 工程](../tasks/developer-tools.md#c-api-工程) |
| 客户工程接入、构建与运行依赖 / Integrate an existing application and resolve build and runtime dependencies | [CMake 选择并链接已安装的 SDK](../cpp-python.md#在客户工程中链接公开sdk)；无工程起点时可选用[CMakeLists](../../examples/reused/cpp/CMakeLists.txt) |
| 尺寸/格式/FPS选择、配置切换与重启恢复 / Select a stream profile by size, format and frame rate, switch profiles and restore after restart | [选择与启用各路实际 profile](../tasks/capture.md#enable-stream-combination)、[切换及恢复配置](../tasks/stream-configuration.md#profile-switch-and-persistence)，先处理当前请求，不默认扫全表或写硬件预设 |
| 采集、保存、释放 / Capture, save and release resources | [capture](../../knowledge/tasks/capture.md)，将所需流程接入客户实际消费者 |
| 帧引用、像素地址、回调队列与退出 / Frame ownership, pixel buffers, callback queues and shutdown | [帧的内存布局](../../knowledge/tasks/frame-lifetime.md)、[慢消费者的有界队列与所有权](../tasks/frame-lifetime.md#队列背压与正常收尾) |
| 参数读写/读回 / Set parameters and read back actual values | [parameters](../../knowledge/tasks/parameters.md) |
| 标定参数读取 vs 重新标定 / Read calibration parameters or recalibrate | [calibration](../../knowledge/tasks/calibration.md) |
| 中心像素深度与两点测距 / Read centre pixel depth in metres or measure the distance between two 3D points | [轴向深度与到光心的距离](../tasks/calibration.md#depth-axis-and-range)、 [帧标定与测距 / Frame calibration and distance](../tasks/calibration.md#3-像素投影与两点测距) |
| 按序列号选择并只打开目标相机 / Enumerate devices and open a selected camera by serial number | [设备列表与打开后的身份核对](../tasks/multi-camera.md#按序列号打开单台设备--open-one-camera-by-serial-number) |
| 采集深度置信度与逐帧元数据 / Capture depth confidence and per-frame metadata | [配对 confidence 和 depth](../tasks/stream-configuration.md#confidence与imu附带数据)、[检查各帧支持的字段](../tasks/frame-metadata.md) |
| 录制与离线回放到原有消费者 / Record and replay streams through the existing consumer | [录制与回放](../tasks/record-replay.md)、[检查回放负载](../tasks/capture.md) |
| 对齐、点云 / Depth alignment and point clouds | [选择软硬件深度到彩色对齐 / Select software or hardware depth-to-color alignment](../tasks/data-processing.md#硬件d2c与滤波配置)、[导出与核对 XYZ/RGB 点云](../tasks/data-processing.md#点格式单位与颜色) |
| 构建/运行/重开失败 / Diagnose build, runtime and reopen failures | [诊断与恢复](../../knowledge/diagnosis.md)，需要独立对照时读 [Viewer](../tasks/developer-tools.md#viewer) |
| 设备仍被占用、重开访问失败 / Camera busy or access denied after restarting capture | [核对原持有者、释放句柄 / Check the owner and release the handle](../tasks/stream-configuration.md#capture-owner)、[验证新进程重开后的帧 / Verify fresh frames after reopening](../tasks/capture.md#verify-reopened-streams) |
| 从已录制的对应点估计多机外参 / Estimate camera-to-camera extrinsics from recorded 3D observations | [变换方向、光学坐标系与独立验证 / Fit and verify the rigid transform](../tasks/spatial-alignment.md#recorded-rigid-transform) |
| 多机软件触发、复查采集的触发日志与帧 / Verify software triggers and match recorded events across cameras | [设置并读回同步模式](../tasks/multi-camera.md#software-trigger-readback)、[跨机事件身份与未配对记录](../tasks/synchronization-measurement.md#association-statistics-and-decision) |
| 测量每路实际帧率、帧号缺口与接收间隔 / Measure delivered frame rate, frame gaps and arrival intervals for each stream | [逐流采集与窗口计算](../tasks/stream-evidence.md#单机每流吞吐的任务流程--measure-per-stream-throughput-and-frame-timing) |
| 停止后重开或断线重连 / Restart capture, or recover the original camera after disconnect | [验证每轮新帧](../tasks/capture.md#验证停止与重开后的新帧--verify-capture-after-stop-restart-and-reopen)、[按设备身份重新枚举](../tasks/hotplug-recovery.md#入口对象与身份) |
| 保存和恢复相机预设或配置文件 / Save and restore device settings and application configuration | [枚举预设并读回深度模式](../tasks/parameters.md#预设与深度工作模式)、[设备预设 JSON 与重开后的读回](../tasks/advanced-configuration.md#save-restore-settings) |
| HDR 深度采集与合并 / HDR depth capture and merging | [曝光组和主机合并 / Exposure groups and host merge](../tasks/hdr.md) |
| 激光投射器随帧交替、识别帧序号与筛选深度和 IR / Interleave the laser projector and identify or filter depth and IR by frame sequence | [设备交替和帧选择 / Device mode and frame selection](../tasks/laser-interleave.md) |

精确 API 声明或手册接线/引脚/页图：按需用 [retrieval](../../retrieval/run.py) 指南（`lookup-api --name <符号>` / `render-page <manual_id> <page>`），只读命中的条目，不加载全部 manifest。

独立 CMake 工程只依赖公开头文件与库；复制官方示例需要 `utils.hpp` 等示例辅助文件时一并交付或改成公开 API。编译成功不等于运行时库正确；验收见 [data-validation](../../knowledge/data-validation.md)。范围外：零拷贝、Isaac ROS。

高级流配置/回调：[stream-configuration](../../knowledge/tasks/stream-configuration.md)；JSON/预设/ROI：[advanced-configuration](../../knowledge/tasks/advanced-configuration.md)；设备维护：[maintenance](../../knowledge/tasks/maintenance.md)。按当前任务选读，不一次加载全部。
