# C++ / Python 采集、保存、回读、释放

**入口**：[cpp-python.md](../cpp-python.md) 原则；官方示例 [pyorbbecsdk beginner/01_hello_camera.py](../../upstream/pyorbbecsdk/examples/beginner/01_hello_camera.py)、[05_point_cloud.py](../../upstream/pyorbbecsdk/examples/beginner/05_point_cloud.py)、[06_multi_streams.py](../../upstream/pyorbbecsdk/examples/beginner/06_multi_streams.py)、[07_imu.py](../../upstream/pyorbbecsdk/examples/beginner/07_imu.py)；复用程序 [examples/reused/python/sdk_capture.py](../../examples/reused/python/sdk_capture.py)、[examples/reused/cpp/CMakeLists.txt](../../examples/reused/cpp/CMakeLists.txt)。

复用采集程序的参数为 `--serial`、`--out`、`--seconds` 和采集模式。开发者未指定相机时，先[枚举当前设备并核对身份 / Discover the connected devices](#discover-connected-devices)，再按任务范围为每台目标相机传入实测序列号。

Linux USB 设备打开报权限错误时，先按[设备节点与官方 udev 规则](environment.md#linux-usb-permissions)检查，并在规则生效后以原用户重试同一采集程序。

macOS 原生 Orbbec SDK 已识别目标但打开报 `uvc_open -3` 时，转到[统一的设备打开检查](platform-installation.md#macos-native-camera-open)，适用于 C/C++ 和 Python 采集入口。

按数据类型补读[彩色/IR格式](image-formats.md)、[IMU](imu.md)或[逐帧metadata](frame-metadata.md)，避免把压缩图像、IR亮度和深度值用同一公式解释。

接入回调、队列或客户处理线程时，先确认[Frame与像素缓冲的所有权](frame-lifetime.md)。固定Python `get_data()`返回副本；C/C++原始地址及Python指针胶囊需要另保留Frame。复制、修改应用帧和修改设备配置分开，退出不能仅依赖对象析构或未抛异常。

<a id="verify-reopened-streams"></a>

## 验证停止与重开后的新帧 / Verify capture after stop, restart and reopen

主采集、同对象重开和独立进程重开各用单独的运行目录或唯一文件名。交付前用样本时间戳或帧标识对照所属轮次；同名文件在最后一次运行中可读，仍可能是前一轮样本被覆盖。Python 参考入口每次调用使用新的 `--out`，枚举、打开指定设备或读取身份失败时查看该轮的 `report.json`。

回调取流时先由[控制线程停止采集](frame-lifetime.md#callback-shutdown)。Python 用`try/finally`保证停止本任务启动的Pipeline，记录停止异常；同对象再次`start(config)`与新进程重开分别验证，清理旧消费者/缓存，重新确认本轮身份、profile和新负载。所需停启次数和采集时长沿用客户任务，不从短历史记录推导通用稳定性。某旧组合使用过停开等待，不代表所有设备都需要该等待，也不证明原Sensor切换缺陷消失。 参见[Python 停止与错误处理 / Check Python Pipeline stop](frame-lifetime.md#python-pipeline-restart)。

Keep samples from the initial capture, a stop/start on the same object, and a fresh process in distinct run directories when those paths are exercised. Verify the target camera and save a newly received frame for each requested stream. Record time to the first valid frame for that run. Match each saved sample to its own run’s timestamp or frame ID before reporting success.

多流任务开流前列出各轮必需流，按要求分别检查左右 IR、加速度计和陀螺仪。验证同对象停启时，确认 `stop` 和下一次 `start` 作用于原实例。在每个要求的采集窗口内逐路核对有效负载和首末有效帧跨度，按[观察窗口与负载条件](../data-validation.md#观察窗口与负载条件)判定缺流或时长不足。

Identify the streams required in each round before starting. Check left IR, right IR, accelerometer and gyroscope as separate streams when required. For a same-object restart, confirm that `stop` and the next `start` use the original instance. Check the payload and first-to-last valid-frame span for every required stream and round using the [observation window rules](../data-validation.md#观察窗口与负载条件).

帧号、设备时钟可在重开后重新计数。用本轮启动后的接收时间和本轮内的新样本证明恢复，保存每轮实际帧号与时钟域。 / Frame counters and device clocks can restart with a capture session. Establish freshness within the new run and retain its time domain and received frame identifiers.

## USB 相机设备断线后的恢复取流

旧相机移除后，让采集线程退出，清理旧帧队列，停止并释放旧 Pipeline。收到添加事件或重新枚举到原设备后，按设备身份新建 Pipeline，重新选择所需流和 profile。收到重连后的新帧，再检查时间推进与实际像素。回调只登记事件，由[控制线程收尾 / Stop callback capture](frame-lifetime.md#callback-shutdown)。应用仍在运行时，按[热插拔控制流程](hotplug-recovery.md#控制流程)重新打开。需要通过重启恢复时，按[进程交接与新帧检查 / Resume capture in a new process](hotplug-recovery.md#process-recovery)确认原进程已退出。

<a id="discover-connected-devices"></a>
<a id="发现与选定设备"></a>

## 发现与选定设备 / Enumerate connected cameras and select by identity

When capture targets a particular camera, enumerate the current device list, select the requested serial number, and verify the opened device identity. Select each stream by its full profile, including format and frame rate, then verify actual frames; do not silently substitute the first device or a default profile.

先按请求确定范围：列出当前可枚举设备、确认指定相机身份，或打开并使用目标设备。这三类结果分开；枚举不需要为了“检查成功”而额外启动图像流，列到设备也不证明当前可打开或能完成取流。

用当前 Context 的设备列表读取可枚举的型号、序列号、UID 和连接类型，保留本次环境和查询方式。固定版 Python 的 [DeviceList 枚举接口](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp#L818-L843)可读取这四项；固件通过选中且已授权打开的设备的 `DeviceInfo.get_firmware_version()` 读取。未打开的设备保留其固件为未知。 / Read model, serial, UID and connection type from the current Python DeviceList. Read firmware from DeviceInfo after opening the authorized target. Leave firmware unknown for cameras the task does not authorize opening.

参照[Python 枚举和按序列号打开 / Python example](#python-select-device-by-serial)或客户既有发现流程。物理清单已知时逐目标比较，缺失项保留具体原因或未知状态。没有物理清单时只报告本次枚举快照。网络发现开关、权限、驱动、占用与 SDK 支持范围均会影响后续判断。

客户指定序列号时从最新列表匹配，再打开目标并读取DeviceInfo确认；旧索引、`/dev/videoN`或到达顺序不能代替持久身份。目标不存在或打不开时明确失败，不回退索引0或自动换另一台。Ethernet身份/地址按[网络指引](network-camera.md)，ROS节点选机与命名空间按[启动配置](ros-launch-configuration.md)。只管理本任务打开的对象。

选择profile时保留流类型、宽、高、格式和FPS的完整组合；同一尺寸可能同时有多个格式和帧率，不能用只含`(width, height)`的字典覆盖其它候选，再把最后一项当成唯一能力。按客户约束筛选完整列表，向`get_video_stream_profile`显式传递需要的`format`和`fps`，或直接启用选中的profile对象；随后核对真实帧。IMU同样启用实际选中的profile并记录其采样率；仅查询了100 Hz候选、随后调用无参数的默认启用，不证明生效的是100 Hz。

<a id="python-select-device-by-serial"></a>

### Python 枚举日志与按序列号打开 / Log Python discovery and open the current serial

用项目解释器执行，`target_serial` 由调用者提供。The function returns only the selected device. Keep the context alive for capture and find the target in a fresh list whenever opening again.

```python
import sys
import pyorbbecsdk as ob

def open_camera(ctx, target_serial):
    devices = ctx.query_devices()
    print(sys.executable, sys.version.split()[0], ob.__file__, ob.get_version())
    serials = []
    for i in range(devices.get_count()):
        serial = devices.get_device_serial_number_by_index(i)
        serials.append(serial)
        print(i, devices.get_device_name_by_index(i), serial,
              devices.get_device_uid_by_index(i),
              devices.get_device_connection_type_by_index(i))
    if serials.count(target_serial) != 1:
        raise RuntimeError(f"Expected one camera with serial {target_serial}")
    device = devices.get_device_by_serial_number(target_serial)
    info = device.get_device_info()
    if info.get_serial_number() != target_serial:
        raise RuntimeError(f"Opened camera serial {info.get_serial_number()} differs from {target_serial}")
    print(info.get_serial_number(), info.get_firmware_version())
    return device
```

后续用 `ob.Pipeline(device)`，每路分别[核对请求与实收帧 profile / compare requested and received profiles](stream-configuration.md#python-compare-received-profile)。The list getters read metadata; firmware comes from the opened target's `DeviceInfo`. [固定 DeviceList、DeviceInfo 接口 / Pinned declarations](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)

## 在客户工程中用同一 Pipeline 采图并生成彩色点云

客户要求在一个进程中持续取得彩色、深度、左右IR并生成彩色点云时，可让同一个`Pipeline(device)`持有这组图像流，再从本轮FrameSet派生点云；不必先用`Sensor.start`采图、停流后再切换成另一套Pipeline。下面的独立示例只是可选起点，其分进程用法不是客户工程必须遵守的架构。如果客户任务本身就是验证Sensor→Pipeline切换，则仍须保留并验证那条路径，不能用此集成方式代替切换成功。

依据固定[多流示例](../../upstream/pyorbbecsdk/examples/beginner/06_multi_streams.py)、[点云示例](../../upstream/pyorbbecsdk/examples/beginner/05_point_cloud.py)及[绑定API](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)，按客户现有采集循环适配：

<a id="enable-stream-combination"></a>

### 为彩色、深度和 IR 选择实际可用的配置 / Choose and enable a supported stream combination

From the selected device's pipeline, enumerate the profiles for each requested sensor. Enable each selected profile on the same configuration and start the combination. Compare the actual frames with the requested streams. In C++ use [getStreamProfileList and enableStream](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp). The following sequence uses the Python binding.

1. 按目标身份取得`device`，创建一个`Pipeline(device)`和`Config()`。从该Pipeline的`get_stream_profile_list(sensor_type)`选择每个必需图像流的合法profile，并逐个`config.enable_stream(profile)`；客户指定的四路中缺任何一路或组合不能启动，都不能静默省略。默认项、示例的忽略异常分支或其它型号的禁流分支不能直接抄成成功条件。
2. 按[帧聚合与同步](stream-configuration.md#默认配置帧聚合与同步)设置所需聚合条件，必要时启用帧同步，然后只对此Pipeline执行一次`start(config)`。同一图像流不要同时由另一套Sensor/Pipeline重复持有。FrameSet完整与实际曝光同步分别判定。
3. 每次`wait_for_frames(timeout_ms)`后，检查本轮必需帧，按类型取得彩色、深度、左右IR，记录实际profile、帧号、时间戳和深度scale，将原始负载交给客户现有消费者。不能用缓存帧补齐本轮缺流；需要跨回调/循环持有数据时遵守帧所有权或复制规则。
4. 保留原始深度及所需IR，再将同一轮的彩色/深度送入`AlignFilter(align_to_stream=OBStreamType.COLOR_STREAM)`，将成功的对齐结果送入配置为`OBFormat.RGB_POINT`的`PointCloudFilter`。在循环外创建可复用滤波对象，检查每级输出；从当前Pipeline取得数据，不另开相机生成点云。点云单位、畸变、颜色转换和输出布局遵循[处理指南](data-processing.md)，对齐输出不能冒充原始深度。
5. 每路原始流和点云分别计数、保存代表负载并独立读回。点云处理/写盘耗时不能掩盖原始流丢帧；需要异步消费时给队列设置上限并记录丢弃，不无界堆帧。只有RGB/深度到达不能算四路全部可用，只有无色XYZ也不能算彩色点云完成。
6. 停止已启动的 Pipeline，按[停止与重开后的新帧](#verify-reopened-streams)分别验证同对象和新进程。

这一路径吸收的是同一采集会话复用帧的工程方法。目标设备仍须实际支持所请求的流组合；源码和指南完整不等于当前候选已在对应系统、SDK与固件上通过采集或重连。

### 同一Pipeline替代路径的已知条件

Jetson AGX Orin的Ubuntu24.04容器、305 FW1.0.70、Python wrapper2.1.2/SDK2.9.3有一条有限的替代路径：同一Pipeline启用彩色RGB、深度Y16、左右IR Y8，四路均为640×480@30；配置`FULL_FRAME_REQUIRE`并调用`enable_frame_sync()`。首次启动及同对象再次启动前都等待2秒，随后分别请求30秒和3秒采集。两轮均保存四流负载，并从该Pipeline的FrameSet生成带颜色的点云。30秒是程序请求窗口：该记录每流880帧的首末设备时间差约29.345秒，第二轮72帧约2.398秒，不能填成逐流有效30秒/3秒；两轮也不是长期重连试验。

复用此路径时保留这些组合条件和正常`stop()`/再次`start(config)`的顺序；不能只抄“换成Pipeline”，遗漏启动等待、聚合或profile后仍引用原结果。多个条件共同改变，不能声称已确定唯一原因或最小等待。上面的通用集成流程不强制所有平台等待2秒；客户的profile或启动延迟要求不允许该组合时，保留差异并按其要求处理。此结果没有修复或验证原来的Sensor→Pipeline切换链，也不证明物理曝光同步。

### 单Sensor与Pipeline分组的适用差异

枚举到一个Sensor及profile不保证它可在目标组合中独立启动。已知macOS、305 FW1.0.70、wrapper2.1.2实验搭配SDK2.10.6时，左IR单Sensor路径未收到帧，而Pipeline左右IR分组可收两路数据。遇到对应现象，保留单Sensor的profile、错误和零帧结果；若客户需要的是IR数据，可在客户采集循环中采用上面的Pipeline分组路径，再逐路确认新负载。若任务明确要求单Sensor独立取流，分组成功不能替代它。

这条条件不能外推其他固件、平台或正式wheel，也不建议通过覆盖包内SDK动态库获得“修复”。版本错配先按[环境指南](environment.md)核对。切换API前停止并释放本任务原持有者，同一路图像不能同时交给Sensor和Pipeline；分组帧齐全也不自动证明曝光同步。

### 原始Sensor采集切换到点云Pipeline

如果客户原有工程必须先用Sensor采原始流、再另建Pipeline取点云，完整停止全部原Sensor、收齐退出状态后再建立下一条流水线。Jetson AGX Orin、L4T36.4.7/内核5.15.148-tegra、305 FW1.0.70、C++ SDK2.10.6的有限对照中，在两段之间加入2秒等待后取得点云与再次启动数据，可作为这一明确组合的应用规避输入；它增加切换时间，不证明SDK/固件根因修复。

同一宿主的Ubuntu24.04容器、Python wrapper2.1.2/SDK2.9.3原切换链曾在等待后仍有首次无帧；短重试成功没有闭环原要求。不要把C++的等待写成Python通用修复。客户仅要求持续四流和彩点时，优先采用本页同一Pipeline的数据路径；明确要求原接口切换的任务则保留原失败，按版本和生命周期继续处理。

Ubuntu26.04容器下同版本Python另有条件性结果：全部原始Sensor停止后等待2秒，再创建彩色/深度Pipeline，设置`FULL_FRAME_REQUIRE`及帧同步。保存程序的点云阶段最多尝试300次、每次等待1000ms，有效输出即退出；两轮成功记录均在第一次点云尝试获得结果，不据此要求客户等待300秒。实际适配应设置符合客户预算的整体期限，记录缺帧、滤波空输出和无有效点的不同阶段。该组合两轮均取得原始四流及彩点，但默认路径曾分别出现“有四流无彩点”和“有彩点但原始四流为零”；不能跨轮拼成一次完整成功。此结果不能覆盖Ubuntu24.04的失败，也不证明2秒为最小等待或同进程长期重连已稳定。

## 复用采集起点

**执行（Python，复用示例）**

```bash
cd examples/reused
python3 python/sdk_capture.py --serial <SERIAL> --out /tmp/ob-run --seconds 10 --mode groups
```

示例默认只执行原始流采集：`Context().query_devices()` → 按序列号选设备 → 枚举profile → `sensor.start(profile, callback)` → 保存代表负载与时间戳 → 逐项stop并记录错误。

C++/Python参考起点的`count`/`valid_count`只累计通过负载检查的帧，另存`received`、`invalid`及按原因汇总的无效计数。有效窗口和`rate_hz`使用每流有效帧的首末host单调时间，速率为`(count-1)/valid_span_s`；请求秒数不是直接把sleep时长填成结果。每组有15秒额外启动/等待余量，超时、启动或停止失败返回失败；Python需取得第10个有效样本以保存代表文件。帧检查目前覆盖紧排RGB/Y16/Y8和有限IMU XYZ，其他布局须适配后再计为有效，不能把参考代码缺少解码支持解释为设备不支持。

点云使用独立调用 `python3 python/sdk_capture.py --serial <SERIAL> --out /tmp/ob-cloud --pointcloud-only`。此模式直接使用Pipeline；不会先执行raw Sensor采集再转Pipeline。生命周期问题按[诊断指南](../diagnosis.md)查对应版本，不重复试探。C++同样以最后一个参数`pointcloud`单独执行点云；`group/single/groups`只做流采集。

<a id="cpp-capture-build"></a>

### 构建独立 C++ 采集工程 / Build and run an independent C++ capture project

The [reference project](../../examples/reused/cpp/capture_main.cpp) uses the SDK selected by CMake. Verify the SDK package configuration, exported headers and native library for the target architecture before building outside the SDK tree.

```bash
cmake -S examples/reused/cpp -B /tmp/ob-build -DOrbbecSDK_DIR=<包含OrbbecSDKConfig.cmake的目录>
cmake --build /tmp/ob-build -j4
/tmp/ob-build/gemini_capture <SERIAL> /tmp/ob-run 10 group
```

该工程在SDK源码树之外，直接依赖安装包导出的 `ob::OrbbecSDK`、`nlohmann_json::nlohmann_json`和Threads。先确认CMake配置文件、公开头文件（含生成的Export.h）与对应架构的链接库完整；配置目录随发行包布局变化，不固定假设为lib。构建后可用 `--help` 检查入口，再执行明确目标设备的采集。实际库路径/版本检查用于指定版本验收或冲突诊断，见[环境指南](environment.md#sdk-source-selection)。编译/链接与帮助输出可离线检查，真实采流和释放要另取证。

<a id="identify-saved-samples"></a>

### 按采集报告标识原始样本 / Identify saved samples from capture reports

在现有报告中查找设备序列号、流、profile、采样时刻和样本路径。以录制内的标识区分相机，再按每条流的帧号或记录位置追踪输出。交换输入文件的顺序后，对照报告检查每台的样本仍属原设备。Match the recorded device and stream to each sample. If the report lacks a stable identifier, report the missing association.

**输出（区分实现，以源码为准）**

| 文件 | Python `sdk_capture.py` | C++ `capture_main.cpp` |
|---|---|---|
| 原始 payload | 每流 `*_f10.bin`；RGB `color_f10.png` | 每流原始帧字节；IMU 数据写入 CSV |
| 报告 | `report.json`：枚举/选中 profile、内参、每流计数、全部时间戳、`depth_scale`、深度统计 | `capture.json`：同类统计 |
| 点云 | `xyzrgb_f90.npy`、`rgb_cloud_f90.ply`（第一个有效 FrameSet） | `colored.ply`（SDK binary写出） |

`_f10`/`_f90` 是**采样槽位**，不是帧序号：`_f90` 是 90 次等待中第一次成功，可能远早于第 90 帧；不同流文件之间不能据此声称同帧。

<a id="原始深度样本与本帧比例--read-raw-depth-units-from-the-active-frame"></a>

### SDK 深度样本与逐帧比例 / SDK raw depth units and per-frame scale in Python and C++

本示例只对Y16按uint16解读；其他深度存储格式必须使用对应解码器，见 `knowledge/data-validation.md`；`depth_scale_mm` 从帧 `get_depth_scale()` 读回，**不假设**所有型号为 1 mm。
Read the SDK raw depth units from the received frame. In Python, multiply the Y16 sample by this frame's `get_depth_scale()` to obtain millimetres. For ROS 2 Image and PointCloud2, check the [publisher's separate units](ros2-consumer.md#cloud-units).
C++ 从同一深度帧读取 `ob::DepthFrame::getValueScale()`。将已解码的原始像素乘本帧比例得到毫米；中心像素处的数值表示轴向深度，测距还须明确参考坐标系。

从文件输入扩展到实时相机输入时，让两路数据复用现有消费者，保留原有文件入口。C++ 用[现有工程的 CMake 目标链接 SDK / Link the SDK in the existing CMake target](../cpp-python.md#cpp-sdk-linking)。

对照采集数据及导出文件时，深度有效比例、min/max 与 `depth_scale` 一起检查；PLY 用独立解析器（如 Open3D）读 XYZ/(RGB)。保存原始样本，说明统计是否剔除了无效值。此处 Y16 示例将非零像素数除以总像素数；[Python 采集程序](../../examples/reused/python/sdk_capture.py)对整帧做 min/max，[独立读回程序](../../runtime/verify_data.py)则只对非零像素计算范围。含零样本时，两者的最小值可以不同。

For this Y16 check, report the nonzero fraction and the frame scale alongside the range. The capture script includes zero in its minimum. The independent reader excludes zero and reports no valid depth if every sample is zero.

For raw Y16 depth, multiply the decoded sample by this depth frame’s scale to get millimetres. Use [`ob::DepthFrame::getValueScale()`](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp) in C++ and `get_depth_scale()` in Python. Keep the scale with the frame. When reporting the centre pixel in metres, distinguish its axial depth from [distance to the optical centre](calibration.md#depth-axis-and-range). Check the corresponding profile and intrinsics after a resolution change. [DepthFrame binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp)

<a id="direct-v4l2-depth-scale"></a>

### 直接用 V4L2 采集 Z16 深度 / Verify units for direct V4L2 Z16 capture

Linux 直接读取 V4L2 的 `Z16` 时，按小端无符号 16 位解码，并按协商的行步长读像素。距离单位须另行从设备确认，或用已核对的发布者对该流的明确单位约定。仅见到 FourCC、设备出厂默认值，或本轮未写过单位设置，都不足以确认当前比例。要交付毫米或米时，保留同次采集的原始值和实际比例依据。若直接采集无法确认单位，可改用能从同一帧读回比例的匹配 SDK 路径。若仍缺单位依据，只交付具备实际布局说明的原始计数，并标明物理深度未验证。 [Linux 6.12 Z16 格式依据](../../upstream/official-guides/frame-geometry/v4l2-z16.md)

For direct Linux V4L2 `Z16` capture, decode unsigned 16-bit little-endian samples using the negotiated row stride. Confirm the unit independently for the active device stream, or use the verified convention of its actual publisher. A FourCC, a factory default or the absence of writes in the current run is insufficient evidence. If the unit is unavailable, use a compatible SDK path that reports the scale from the same captured frame, or keep the raw counts and mark metric depth as unverified.

### 采集时间与文件核对 / Check capture timestamps and saved payloads

- 时间戳保留SDK原值；参考代码用host单调时钟计算有效负载窗口，SDK时间用于独立核对其时间域、重复和倒退。SDK时间为零或重复不直接说明负载无效。
- **独立回读**：复用程序只负责保存，随后用[保存数据检查器](../../runtime/verify_data.py)或另一实现读取。按格式核对：
  - 未压缩且无 padding 的紧排原始帧：长度 = width×height×bpp（bpp 依 format，如 Y16=2、Y8=1、RGB=3）。
  - 有行步长/stride 的图像：按 stride×height 核对，不能再用 width×bpp。
  - 压缩格式（如 MJPEG/H.264）：只核对 payload 长度合理，并用独立解码器实际解码，不能按像素尺寸推算。
  - 若导出点云，将解码后的顶点与同次保存的深度帧核对，参见[文件读回与颜色检查](developer-tools.md#verify-exported-cloud)。
  - 回读后停止/重开设备收到真实数据，才算释放成功。
- 点云按[实际 XYZ 输出路径核对单位](data-processing.md#point-cloud-source-evidence)。SDK 点帧的坐标比例和输入深度帧的比例分别读取。

**失败分支**

- 序列号不存在：立即报错，不退回第一台设备。
- 某流 `start_failed`：记录错误，其他流继续，不把部分成功当全部通过。
- 0 帧/慢首帧：查触发源、profile、带宽（[diagnosis.md](../diagnosis.md)），不改超时碰运气。
- PLY 生成但通用读取器失败：检查SDK ASCII写出器是否把XYZ/RGB分行；客户允许binary时可用该版本支持的binary输出，否则按要求的ASCII PLY格式修正写出，再用独立读取器核对。不能悄悄更换客户指定格式，也不能把文件扩展名或保存成功当作格式正确。
- 再次打开失败：若工程由后台进程采集，按进程分别记录启动、首帧、最后一帧和退出。先确认本工程的旧采集进程已经释放相机，再启动接替进程，用新帧验证交接。见[按进程核对相机恢复 / Verify process-level recovery](hotplug-recovery.md#process-recovery)。并发打开同一相机时，有的后端会拒绝第二次开流，有的会使原进程断流；两份日志及数据可区分这两种现象。

## 独立检查命令

```bash
# 参数来自采集报告的实际帧，不能直接抄用请求profile；scale取SDK帧值。
python3 runtime/verify_data.py depth.bin --kind y16 --width 640 --height 480 --stride 1280 --byteorder little --scale-mm 0.1 --output depth-check.json
python3 runtime/verify_data.py colored.ply --kind ply --require-color --output cloud-check.json
python3 runtime/verify_data.py color.png --kind image --width 640 --height 480 --output image-check.json
```

上面的PLY命令检查文件结构。需要确认XYZ/RGB与同源输入一致时，按[同源点云检查](../data-validation.md#same-source-aligned-cloud-check)保存实际对齐深度和彩色元数据，使用`--kind aligned-cloud --reference reference.json`；先核对投影模型和点序，不能把结构通过记为颜色或几何链路通过。

上面数值只是命令示例。检查器的通过只表示保存负载在给定布局下可读，不能证明标定精度、物理曝光同步或未实测的性能。Y16全零、错误长度、PLY顶点跨行/截断、RGB超范围会失败。原图解码需Pillow；Y16/PLY不依赖SDK或第三方Python库。
