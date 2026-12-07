# 连接权限、流配置与回调

基础枚举见 [capture](capture.md)。先固定型号、接口、SDK/wrapper、设备标识与请求 profile；下面的分支只在目标设备声明支持时使用。

## ROS 2 双彩色流 / Both color streams on Gemini 305

先核对[官方双彩配置](../../upstream/OrbbecSDK_ROS2/orbbec_camera/config/gemini305_dual_color.yaml)的 `device_preset: Dual Color Streams`、`enable_left_color` 和 `enable_right_color`，以及两侧各自的 profile/QoS。通过项目使用的[301 系列 launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_301_series.launch.py)加载所需配置后，分别从左右彩色话题接收图像并核对尺寸、编码和帧数。

<a id="profile-switch-and-persistence"></a>

## 普通配置选择、切换与持久化 / Profile selection, switching and persistence

对用户明确指定的开流档位逐项匹配尺寸、格式和FPS；单流profile存在不证明组合可同时取流。按匹配版本的公开接口查询所选设备，保留支持列表和候选依据；SDK的AUTO/ANY有独立语义，不能把明确请求悄悄改为默认。普通配置文件任务先走本节，只有涉及硬件抽降、预设或访问模式时再读后续分支。

从实际profile选择配置A，接入原消费者，保存请求、启用profile和收到帧的实际profile及代表负载。三者分别记录；找到候选或`start`返回均不能替代数据。

Default stream profiles vary by device and SDK, so compare the requested settings with the profiles of received frames. For each requested color, depth or IR stream, record the request, the enabled profile, and the actual frame profile and sample. Verify new frames after starting each configuration.

首次接入只指定了流类型时，从当前设备返回的列表中选择满足处理需求的 profile。彩色结合实际编码与可用解码路径，深度结合实际样本格式与单位；记录所选尺寸、格式和帧率，用收到的帧核对。在示例代码中也按这个方法选择，尺寸或帧率常量只有在设备列表已核实时才适用。 For first capture with unspecified dimensions or FPS, select a suitable profile from the opened camera's list and validate the frame it delivers. Use the received color format to choose decoding, and read the depth format and scale from the depth frame.

在目标传感器的列表上使用 C++ `getVideoStreamProfile(width, height, format, fps)` 或 Python `get_video_stream_profile(width, height, format, fps)`。省略的字段默认取 `ANY`，有多个匹配时返回列表第一项，无匹配则抛异常。要报告可用备选，直接枚举同一列表并写清哪些字段不同。只有请求留有选择空间或用户同意时才应用某个备选，再核对整组流实际收到的帧。

Look up a video profile on the target sensor's profile list. Both C++ and Python take width, height, format and FPS in that order. Omitted fields are wildcards, lookup returns the first match, and no match raises an exception. Enumerate that same list to show what differs in the available alternatives. Use an alternative only when the request permits it, then verify received frames for the whole stream combination. [C++ declaration](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/StreamProfile.hpp) · [Python binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/stream_profile.cpp)

<a id="stream-profile-vs-output-format"></a>

### 开流档位与实收格式 / Match stream profiles and verify the delivered format

1. **明确要求 / Identify the constraint.** 分开记录任务明确指定的开流档位和交付数据要求。开流档位由目标传感器枚举的类型、尺寸、帧率和格式决定。输出要求用 SDK 实收帧格式或 ROS Image 编码表达。规格书中的格式、SDK profile 和应用收到的像素格式分别核对。 A requirement to deliver 16-bit depth pixels can be satisfied by a supported capture profile that delivers those pixels. An explicit capture-format requirement must match an enumerated profile.
2. **匹配失败后查同一台设备 / Recover from a profile mismatch.** 设备能打开而 `No matched profile found`、`Failed to get depth profile` 或其他不支持档位的错误发生时，用实际运行的 SDK 或 wrapper 在同一台相机上枚举目标传感器，记录型号、固件、版本、完整档位和原始错误。明确指定的开流档位缺失时报告所缺字段和可用档位。若格式是输出要求，保留指定尺寸、帧率等约束，从枚举结果选择支持的组合开流。需要隔离多流故障时，先验证能独立运行的流，再验证任务要求的组合。 An empty list or absent sensor needs device and SDK compatibility checks. When format is specified only for delivery, try a supported capture profile and check the output before ruling out that format. Keep all explicit capture constraints on each attempt.
3. **用新帧验收 / Verify real frames.** 保存已启用的档位和实际帧的格式、尺寸、负载及深度单位。按所收的数据解释字节，按任务验证持续接收和有效样本。收到的帧所属 profile 可另行记录，像素格式用帧自身的 `getFormat()` / `get_format()` 读取。ROS 用户同时记录实际生效的 launch 参数与收到的 `sensor_msgs/Image.encoding`、行步长和负载。 If a candidate delivers the wrong format, keep that evidence and try an applicable alternative only within the request.

C++ 示例仅约束开流尺寸和帧率。`OB_FORMAT_ANY` 适用于开流格式未指定的情况。`required_output_format` 是任务要求的帧格式。以下两段分别置于启动前及收到有效深度帧后。 [C++ 档位查询 / Profile lookup](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/StreamProfile.hpp) · [深度帧 / Depth frame access](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)

```cpp
auto profiles = pipeline.getStreamProfileList(OB_SENSOR_DEPTH);
auto selected = profiles->getVideoStreamProfile(width, height, OB_FORMAT_ANY, fps);
config->enableStream(selected);
```

```cpp
if (depth_frame->getFormat() != required_output_format) {
    throw std::runtime_error("Delivered depth frame has an unexpected pixel format");
}
auto depth_scale = depth_frame->getValueScale();
```

ROS 对照见 [ROS 1 选档与编码](../workflows/ros1.md#ros1-profile-and-image-encoding) 和 [ROS 2 启动参数与消息编码](ros-launch-configuration.md#stream-launch-parameters)。

### USB 多路带宽与组合验证 / USB bandwidth and simultaneous stream validation

逐路 profile 都存在时，仍要验证整组彩色、深度和红外同时运行。先核对相机实际协商的 USB 速率，选择该型号、速率和深度模式对应的规格表，连同脚注读取。启动后逐路检查实际帧格式、尺寸、有效载荷和可持续帧率。联合采集失败时，先对照同样配置的单流结果，再逐路加回，定位触发失败的组合。对明确指定的配置保留原请求和错误，并单列备选。

<a id="python-compare-received-profile"></a>

### 实收帧的 Python profile / Check the selected profile and delivered Python frame

对同一路保存启用档位、收到的帧所属档位和帧像素格式。`get_fps()` 是 profile 的配置值，实际交付速率另按接收计数和经过时间测量。以下示例把交付尺寸和像素格式作为独立的可选验收条件。 Inspect the delivered frame with the requested output constraints. Check any explicit capture requirement against the enabled profile before starting.

```python
def video_profile_fields(profile):
    return (profile.get_width(), profile.get_height(),
            profile.get_format(), profile.get_fps())


def check_received_frame(enabled_profile, frame, *, output_size=None, output_format=None):
    video = frame.as_video_frame()
    received_size = (video.get_width(), video.get_height())
    received_format = video.get_format()
    if output_size is not None and received_size != output_size:
        raise RuntimeError(f"Received size {received_size}, required {output_size}")
    if output_format is not None and received_format != output_format:
        raise RuntimeError(f"Received format {received_format}, required {output_format}")
    frame_profile = video.get_stream_profile().as_video_stream_profile()
    return {
        "enabled_profile": video_profile_fields(enabled_profile),
        "received_profile": video_profile_fields(frame_profile),
        "frame_size": received_size,
        "frame_format": received_format,
    }
```

Call this check on a received frame from each required stream. Also validate a representative payload using its received format. Decode a color sample or check the depth frame layout, valid values and per-frame scale. Record missing streams and timeouts. 启动后逐路保存请求档位、启用档位、实收格式和一份可复核的代表负载。 [Payload checks](../data-validation.md)

[固定 Python 帧与流配置绑定 / Pinned frame and stream profile APIs](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)。

[DeviceInfo::getConnectionType](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L1198) 也可返回无速率的 `USB`。此时按同一设备核对宿主的 USB 拓扑及协商速率。降帧或减少流后恢复只能缩小排查范围。用同一请求对照链路、SDK 日志、各路帧计数和应用队列，再判断是带宽、帧聚合还是消费端问题。 If the SDK only reports `USB`, check the negotiated speed in the host's USB device topology. If reducing load restores capture, compare link, per-stream frame counts and queue behavior before attributing the failure to bandwidth.

Check the negotiated USB speed and verify the whole combination with frames from every requested stream. If individual profiles work and the combination fails, add streams back one at a time to isolate it. The Gemini 2 datasheet specifically says USB 2.0 bandwidth and host performance can limit simultaneous depth and color combinations. Its marked 60 fps depth figure is conditional on Binned Sparse Default mode. [English combination footnote, physical page 27](../../upstream/manuals/manual-0bad4b85c9243b59/page-0027.md) · [中文规格书组合说明，物理第 29 页](../../upstream/manuals/manual-47e51f2f09d91230/page-0029.md) · [Depth mode footnote, physical page 8](../../upstream/manuals/manual-0bad4b85c9243b59/page-0008.md)

### 切换采集配置并在重开后恢复 / Switch profiles and restore the saved capture configuration

改造已有工程时，先记录受影响的原实时和离线入口、兼容参数、原有前提、输出及退出行为。新增配置文件或持久化状态时，保留旧调用的行为。若原调用可以在没有状态文件时启动，须在无新增状态的工作目录用原命令复验。原实时入口若分别输出彩色和深度 CSV，检查两份输出的字段、单位、有效记录和退出状态。分别验证旧实时、旧离线和新配置路径中适用的部分。

Before changing an existing project, record the affected live and offline entry points, their arguments, prerequisites, outputs and exit behavior. Retain those behaviors when adding configuration or persisted state. If the original live command worked without that state, rerun it in a fresh working directory without the new state file. When the original live path delivers separate color and depth CSVs, check both for their original fields, units and valid records, and verify the exit status. Exercise each affected legacy path as well as the new configuration path.

1. 按[配置选择与帧核对](#profile-switch-and-persistence)接入配置 A 并保存三层 profile 与代表负载。
2. 切换到配置B时，按当前SDK允许的更新/停开方式执行；停开路线须先结束本次流和在途回调。重新取得目标配置相关profile、内参和scale，不能沿用A的缓存。组合不成立时报告该组合及实际错误，不能因每路单独存在就宣布支持。
3. 把验证成功的B保存为可重启的应用配置；新请求先完成形状/支持性检查，再尝试应用。让新请求先作为待验证配置；必需流收到与请求匹配的有效负载、满足工程成功条件后，再替换上一次有效配置。即使启动成功，首帧超时或必需流缺失也要保留旧配置。调查恢复失败时，对照切换前后的实际持久化文件和新进程读取结果。文件替换沿用工程已有的可靠持久化方式，不要求特定文件名或目录结构。
4. 新进程从已保存配置恢复B，并取得匹配的新数据。配置读回相同只证明文件一致；设备、流配置与新负载仍须核对。非法请求按任务要求明确报错；随后恢复已确认的合法配置并采集，不用失败前的旧帧充数。

A→B→restart B is a normal workflow: only the agreed persisted configuration needs a fresh-process reload unless the user asks to restart every configuration. A saved application configuration is separate from a device preset or nonvolatile device setting. Commit the new configuration after the required streams deliver matching payloads and the application’s success conditions are met. If startup succeeds but no usable frames arrive, keep the last working configuration. Compare the actual saved state before and after a failed switch. For a task requiring one camera, choose and identify that camera from enumeration; discovering more devices does not require opening all of them or sweeping every profile. Keep capture duration, sample count and recovery scope tied to the user's request.

接口依据：[C++ Config与Pipeline](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp)、[Python Config/Pipeline绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp)。持久化与成功状态是客户工程的集成责任，不宣称SDK自动保存应用配置；ROS参数/launch沿用[ROS配置入口](../ros2.md)，不要套用原生SDK对象启停语义。

Gemini 330 USB 英文 V1.6 的资料查询按型号和实际协商接口分别读取：[335/336 USB3](../../upstream/manuals/manual-d8013fc4df34fb98/page-0025.md)、[335/336 USB2](../../upstream/manuals/manual-d8013fc4df34fb98/page-0026.md)、[335L/336L USB3](../../upstream/manuals/manual-d8013fc4df34fb98/page-0027.md)、[335L/336L USB2](../../upstream/manuals/manual-d8013fc4df34fb98/page-0028.md)。表列单流参考，不保证所有行可同时启用；设备原始格式与 SDK 转换后的格式也分别记录。

其中 USB2 的 335/336 深度表把一行写为 **4:3、640×360**，同页 IR 对应行写 **640×480**。保留原文，配置时从实际 SDK profile 列表选择，不能用比例推算或静默换成另一行。软件 D2C 矩阵中的目标尺寸也不自动成为设备可采集的 RGB profile，见[对齐指南](data-processing.md)。

近距离需求需同时查询[物理37页最小Z表](../../upstream/manuals/manual-d8013fc4df34fb98/page-0037.md)的分辨率、型号和视差搜索范围列。例如 1280×800 下，335/336 的 search128 列为 0.26m；335L/336L 的 search256/128/64 列分别为 0.25/0.5/1m。原表 N/A 不表示任意模式都可用；功耗/温度与搜索范围的取舍连同页末说明读取。切换搜索配置按[手册控制指引](manual-controls.md)核对属性语义、支持性和实际数据，不把产品宣传量程当作所有 profile 的最短距离。

<a id="访问模式与后端"></a>

## 设备能枚举但无法打开 / Diagnose camera access state and selection of the backend

If restarting the project cannot open the camera or returns no new frames, first confirm the serial number and whether the previous capture still owns a handle. On a supported Ethernet camera the [C++ DeviceList query for Ethernet camera access state by serial number](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L1663) provides `queryDeviceAccessStateBySN(serialNumber)` for a device-side GVCP control-state query. It cannot identify the process holding an OS handle. For USB, investigate the selected backend, permissions and existing capture handles. Distinguish an unreachable device, an unsupported query and an access conflict before selecting the access mode. Preserve the first open error and verify fresh frames after releasing the previous owner.

UVC 后端、网络枚举及 GVCP 端口方案按 [Context.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Context.h)设置，并记录该选择。设备枚举失败不能通过切换到列表第一个设备掩盖。

在支持 GVCP 的网口设备上，使用 [C++ DeviceList 按序列号查询以太网相机的访问状态](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L1663)，调用 `queryDeviceAccessStateBySN` 或 C 的 `ob_device_list_query_device_access_state_by_serial_number`；以下不带序列号后缀的接口按本次枚举的索引查询。结果只代表查询时的设备状态。

依据 [Device.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h) 和 [ObTypes.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)，先查询 `queryDeviceAccessState` 或 C 的 `ob_device_list_query_device_access_state`，保留 UNKNOWN、UNSUPPORTED、UNREACHABLE、FW_NOT_SUPPORTED 的区别。支持查询不等于已经获得控制权。

- monitor 是只读；control 允许其他监视者；exclusive 可排斥其他应用，不能用来抢占未获授权的设备。
- 使用按序列号/UID的 `*_ex` 接口明确请求模式，打开后核对设备身份、实际可读写项与取流结果。不要用返回的 DENIED 作为请求模式。

验收保存访问状态、请求模式、打开结果及最终身份。版本/固件不支持该模式时保留具体条件，不改写成所有型号不支持。

<a id="capture-owner"></a>

### 首次采集结束后设备仍忙 / Camera busy after a capture process stops

先记录[原命令、返回的首条错误与失败阶段 / Reproduce the failing request](diagnostics-and-time.md#reproduce-capture-failure)。核对持有句柄的是哪个进程；项目内由[控制线程停止取流](frame-lifetime.md#callback-shutdown)，等待自己启动的消费者退出并释放句柄。用原序列号和配置重新打开，[检查本轮首帧与时间戳](capture.md#verify-reopened-streams)。若打开成功但没有新数据，继续检查是否有帧到达和原消费者是否收到。

When restarting capture, record whether opening, starting, receiving a new frame or delivering it to the application failed. Retain the original error and identity, release the previous owner's handle and retry the same request. For a ROS disconnect, first [check the original subscriber](hotplug-recovery.md#original-ros-subscriber) before restarting it.

## 硬件抽降和预设分辨率

按 [硬件 decimation 样例](../../upstream/OrbbecSDK_v2/examples/1.stream.decimation/README.md)枚举 `getAvailablePresetResolutionConfigList`，选择原始分辨率和可用因子。**Gemini 305 与其他设备路径不同**：305 使用 `OBHardwareDecimationConfig` 加 `enableVideoStream`；其他支持型号按样例设置 `OB_STRUCT_PRESET_RESOLUTION_CONFIG` 并选择对应 profile。不能把软件 DecimationFilter 当硬件抽降。

样例可能让 SDK 自动选择格式和 FPS；这不是满足用户指定格式/FPS的证据。输出记录原始分辨率、因子、实际 profile 和各流帧尺寸，验证输出尺寸、格式及帧率是否满足原请求。变换后的标定参数从实际 profile 重新读取。失败时恢复原配置，并记录不匹配项。

固定[实现decimation.cpp](../../upstream/OrbbecSDK_v2/examples/1.stream.decimation/decimation.cpp)先查询`OB_STRUCT_PRESET_RESOLUTION_CONFIG`的READ_WRITE支持，再按原始宽高筛选预设，选择其中一组depth/IR因子；305也经过该支持查询。原例默认Pipeline选设备，移植时先绑定明确身份。README中的选择辅助函数片段与实际bool返回/输出参数签名不同，生成代码以实现和当前头文件为准。

**区分两个factor**：`presetConfig.depthDecimationFactor/irDecimationFactor`是选择的抽降因子；`videoProfile->getDecimationConfig().factor`是候选profile元信息。后者为0是下面的匹配分支条件，不能用作计算除数，也不能泛化成所有型号“禁用抽降”的产品含义。

| 固定示例路径 | 使用因子与匹配行为 |
| --- | --- |
| Gemini 305 | 不写预设结构；创建`OBHardwareDecimationConfig`，**深度和左右IR都使用`depthDecimationFactor`**调用`enableVideoStream`。原例没有为IR换用所选`irDecimationFactor`，不能声称已经分别应用两个因子。 |
| 其他支持设备 | 先写所选预设；depth使用`depthDecimationFactor`，左右IR使用`irDecimationFactor`调用`findProfile`。 |
| 候选profile元信息factor > 0 | 只比较`originWidth/originHeight`，返回首个匹配项；该分支没有比较所选factor，也没有检查格式/FPS。 |
| 候选profile元信息factor == 0 | 比较profile输出宽高与`originWidth / selectedFactor`、`originHeight / selectedFactor`的整数除法结果；同样返回首个匹配项。 |

该表描述固定示例行为，不是所有型号的支持规则。所选原始尺寸和实际除数须为有效正值、来自枚举列表；不要自行凑造预设或把0传入除法。对用户指定的格式/FPS及逐流因子，额外约束完整候选并核对输出；元信息分支得到首个profile不能代替这些条件。预设已写入后若某流找不到匹配项，原例仅打印`no matching profile`并跳过该流，仍可能启动其余流；客户任务应将请求缺流判为失败，保留原值及恢复记录。

<a id="python-hardware-decimation"></a>

### Python 硬件抽降与预设流配置 / Select and apply hardware decimation in Python

Read supported resolution presets from the selected device. For Gemini 305, use the hardware decimation configuration with the original width, height and selected factor. Check the delivered depth and IR frame dimensions after starting. The [Python configuration overload](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp#L260) accepts the frame rate before the pixel format.

Python固定绑定提供`Device.get_available_preset_resolution_config_list()`、列表`get_count()/get_preset_resolution_ratio_config(i)`以及`Device.set_preset_resolution_config(config)`；预设字段为`width/height/depth_decimation_factor/ir_decimation_factor`。305路线可创建`OBHardwareDecimationConfig`并设置`origin_width/origin_height/factor`，通过`Config.enable_video_stream(sensor_type, decimation_config, fps=..., format=...)`起流。注意profile查询重载是`get_video_stream_profile(decimation_config, format=..., fps=...)`，后两个参数次序不同，优先使用具名参数。依据：[设备绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)、[类型字段](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp)、[Config重载](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp)、[profile重载](../../upstream/pyorbbecsdk/src/pyorbbecsdk/stream_profile.cpp)。绑定存在不证明当前设备支持或已实测。

435Le 的预设分支允许 profile 报告 `factor == 0`，此时按输出尺寸找档。Compare the selected factor only where the profile reports it. [分支依据 / Preset matching source](../../upstream/OrbbecSDK_v2/examples/1.stream.decimation/decimation.cpp#L126-L131)

**分支身份有本地源码可查**：示例调用`ob_smpl::isGemini305Device`，经[utils.cpp](../../upstream/OrbbecSDK_v2/examples/utils/utils.cpp)进入[utils_c.c](../../upstream/OrbbecSDK_v2/examples/utils/utils_c.c)的`ob_smpl_is_gemini305_device`。固定实现判断VID为`0x2bc5`、PID为`0x0840/0x0841/0x0842/0x0843/0x0845`之一，常量见[utils_types.h](../../upstream/OrbbecSDK_v2/examples/utils/utils_types.h)。这是固定示例的家族分支判据，不能仅凭函数名或型号字符串替代完整身份核对，也不等于所有这些设备支持任意组合。先按匹配版本的判据选择路线，再查询支持性；不要轮流写两种机制，凭“能解析出profile”决定路线。

**所选因子与元信息因子分别命名**：`selected_factor`来自用户选择的实际预设组合，必须是正数；`profile_factor`是候选profile报告的元信息。`profile_factor == 0`不表示`selected_factor == 0`，不能把无效的所选因子解释成“不抽降”或默默换候选。在元信息可用的分支中，除原始宽高外还要核对`profile_factor == selected_factor`、格式、FPS与流类型；只补FPS/格式仍会漏掉错误因子。305原例对三路使用同一个深度因子；要求独立IR因子时，需匹配版本的直接支持证据及独立验证，否则报告该请求尚未得到支持，不能静默套用深度因子。

**输出尺寸不要从一般除法臆造**：[305英文V1.0第21页](../../upstream/manuals/manual-a202253914350914/page-0021.md)给出1280×800、因子3对应424×266；而`1280 // 3`是426，不是424。该规格不能用“普通向下取整”解释，也不能据一行表反推出所有型号的对齐规则。305分支通过SDK的decimation配置接口选择profile；非305的固定`findProfile`才使用上述输出整数除法匹配。记录所选预设、profile元信息与实际负载宽高，不拿305表格去替换另一个分支的规则。

**写入与恢复须保留真实原状态**：查询支持性/列表是只读阶段，`set_preset_resolution_config`已进入配置更改。若必须先写预设才能重新枚举相应profile，应在写入前取得可验证的原配置并定义失败恢复步骤。预设列表第一项、所谓默认项、未核对的旧sidecar或`ApplicationConfig.reset()`不能冒充当前原值。固定Python绑定没有通用`getStructuredData`读接口；C/C++的[ob_device_get_structured_data](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h)和[getStructuredData](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)提供对应读取入口，但仍需匹配设备权限、结构大小和SDK版本。无法取得原状态时，明确恢复条件缺失；不能承诺恢复原配置或擅自改成恢复默认。三流必须成功的任务，任何缺流、错误因子/格式/FPS或恢复失败都单独记录为失败。

采用预设写入的路线按以下阶段执行。写前筛选和写后最终profile确认是不同步骤，不能因旧列表没有目标项就断言另一个预设不支持。

| 阶段 | 进入下一阶段的条件 |
| --- | --- |
| 只读规划 | 目标身份、READ_WRITE权限、实际预设列表、正宽高/因子及用户逐流格式/FPS已核对；当前profile列表仅作当前配置证据。 |
| 准备恢复 | 已取得可验证的原预设及受影响配置，并具备匹配版本的恢复方法。任务要求恢复原状态而无法取得原值时，停在写入前，保持阻塞；不能只记录“缺失”后继续。 |
| 写入并重新枚举 | 写入所选预设后，从各传感器重新取得profile列表，逐流检查原始尺寸、适用因子分支、格式/FPS与流类型；任一请求流缺项进入恢复。写入抛错也可能已部分改变状态，保留实际错误并核对。 |
| 配置与数据确认 | 全部请求流匹配后启动，读回启用profile及当前profile标定，再逐流检查真实负载、depth scale与实际速率。 |
| 失败恢复 | 停止本次拥有的流与对象，恢复已保存原值并读回核对；恢复失败保持未完成，不改用默认项或降低请求规格。 |

固定Python已提供`Pipeline.get_config()`与`Config.get_enabled_stream_profile_list()`，见[绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp)。这与缺少“当前预设结构”的Python getter是两个问题；启用profile列表不能代替完整原预设快照，存在接口也不证明数据已经按该配置到达。切换抽降后重新读取[标定参数](calibration.md)，不要沿用旧分辨率的内参或据一般整数除法缩放内参。

左右IR的帧号/时间可以相同，均匀场景下内容也可能相同；不能靠“帧号或hash必须不同”证明通道正确。核对左右传感器、profile与frame类型的绑定，并分别读取负载。需要确认物理左右对应时，在后续实机阶段使用可区分的受控场景检查响应，而不是把自然出现的相同内容判成复用一路。

<a id="callback-capture"></a>

## 回调取流与队列 / Callback capture and bounded queues

Capture the frame number, device timestamp and host arrival time in the callback. Hand off an owning frame reference or a copy to a bounded queue. Save or render on the consumer thread. Record the overflow policy and separate callback arrivals, queue drops and frames consumed.

参考 [C++ callback](../../upstream/OrbbecSDK_v2/examples/1.stream.callback/README.md) 和 [Python 高性能 pipeline](../../upstream/pyorbbecsdk/examples/advanced/15_high_performance_pipeline.py)。选择回调式 `start` 后，由回调记录设备帧号、设备时间和到达时间，再交给有界队列；耗时保存/渲染放在消费端。明确队列满时阻塞、丢最旧或丢最新策略，并分别统计 SDK、回调、队列丢弃与消费数量。

跨回调使用原始buffer时保留其拥有者；需要独立数据时选择明确的复制入口。固定Python `get_data()`已经复制像素，而指针胶囊不自动持有Frame；C/C++引用释放、Python写入长度和同步等待/回调模式的区别见[帧所有权](frame-lifetime.md)。停止时先协调生产与在途回调，再收尾消费者和文件；回调线程内不调用会等待自身退出的stop/join。

验收需要真实数据、独立读回及计数守恒，而不只是回调次数。用 [时间线检查](stream-evidence.md)统计约定窗口吞吐；它不验证像素内容或曝光同步。本阶段不承诺零拷贝或性能提升比例。

## 默认配置、帧聚合与同步

`ALL_TYPE` waits for all enabled frame types; `COLOR_FRAME_REQUIRE` can leave other types absent, `ANY_SITUATION` permits missing types, and `DISABLE` outputs types independently. Check enabled streams and timeouts when a FrameSet is incomplete; aggregation and frame synchronization do not prove exposure synchronization.

默认 `Pipeline.start()`可以作为最小起点，但默认profile随设备与SDK变化。依据 [Pipeline.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp)读取实际配置和启用流列表，并以收到帧的profile核对尺寸、格式及FPS；不能把示例“默认RGB-D”当作所有型号保证。明确请求模式则逐项比较请求与实际值，缺流单列。

`setFrameAggregateOutputMode`的含义以 [ObTypes.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)为准：ALL_TYPE要求所有已启用类型；COLOR_FRAME_REQUIRE围绕彩色输出、其他帧可能为空；ANY_SITUATION允许缺项；DISABLE使各类型独立输出。双流点云/对齐需要实际包含color和depth的FrameSet，使用ALL_TYPE时仍要检查启动失败的流与超时；不能用ANY返回的空字段补成零帧。

C++ [公版帧聚合 §3.6](https://orbbec.github.io/docs/OrbbecSDKv2_API_User_Guide/source/3_Application_Guide/ApplicationGuide.html#frame-aggregate) 的示例在等待后引用了未声明的 `frame`，并写成 `OB_FRAME_RIGHT_LEFT`。按固定 [ObTypes.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h#L236) 使用 `OB_FRAME_IR_RIGHT`。先检查本轮 `waitForFrameset(...)` 的返回值，再调用 `frameSet->getFrame(OB_FRAME_IR_RIGHT)`，并按目标聚合模式处理缺项。单纯聚合无需创建 Align；[需要软件 C2D 时读取对齐输出](data-processing.md#software-c2d)。

Pipeline帧同步开关、聚合模式和相机曝光同步是不同设置。记录模式、FrameSet内各流实际帧号/时间域/缺项；改变软件配对策略不会产生硬件触发或证明曝光同步。未知枚举名称先查固定API，不从其他SDK套用模式。

<a id="confidence与imu附带数据"></a>

## 深度置信度与附带 IMU 数据 / Capture depth confidence and accompanying IMU data

[Confidence示例](../../upstream/OrbbecSDK_v2/examples/1.stream.confidence/README.md)要求同时启用depth，confidence与depth的分辨率/FPS一致，并在start之前完成配置。配对时从同一个 `FrameSet` 取深度和置信度，缺帧时记录缺项；保存各自的实际 profile、原始负载和时间信息，按同一时钟域或设备文档定义的帧关联核对。相同尺寸、帧率或跨流帧号相等并不能证明逐帧对应。In Python use `get_depth_frame()` and `get_confidence_frame()` on the same returned frame set. [Python 取帧 / Python capture example](../../upstream/pyorbbecsdk/examples/advanced/13_confidence.py#L83-L86)

阈值筛选须读取实际支持性、范围和语义，记录筛选前后有效像素，不能把confidence数值按depth scale转换成距离。

IMU除向量和时间戳外，[Frame.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)还提供accel/gyro采样温度，单位摄氏度。需要该字段的任务保存实际返回值及流身份，缺失或不可用时显式记缺项，不填成0℃，也不把它当环境温度。
