# 流状态、时间域与诊断

<a id="reproduce-capture-failure"></a>

## 复现采集失败并验证恢复 / Reproduce a capture failure and verify recovery

用出错的工程入口、目标和配置复现一次，确定首个失败阶段是枚举、打开、启动、等帧还是消费。保留原命令、首条有效错误和实际流配置。按该错误修正后，以同一请求重跑，确认目标设备的新帧到达原消费者。

Run the failing application with the same device and stream request. Record the original command, active profile if available, and the first error from enumeration, opening, starting, waiting for frames or consuming them. After correcting that cause, repeat the request and check a fresh frame in the application. For a failed serial selection, compare the configured identifier with the full serial numbers actually enumerated. If collecting health status, use one reader for the [read-to-clear pipeline counter / 读取清零的流状态](#pipeline-status-readback).

按序列号打开失败时，先把应用实际传入的选择器与本次 SDK 枚举的完整序列号对照。工位资产名、旧配置或设备索引可能指向另一台相机。保留原命令和首条 SDK 错误，只修正选择器再运行，以返回帧的设备身份和内容确认恢复。多机现场要先确认目标归属。参见 [DeviceList 的枚举和选择接口](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)。

如果首个错误发生在进程交接或再次打开相机时，保存旧采集进程退出和新进程首帧的记录，见[进程交接与重新取流 / Diagnose and verify process-level recovery](hotplug-recovery.md#process-recovery)。

<a id="pipeline-health"></a>

## Pipeline 与设备状态 / Pipeline health and device status

Keep pipeline health, device status, firmware logs and actual stream delivery as separate observations. 区分流健康状态、设备状态、固件日志和实收帧。

<a id="pipeline-status-readback"></a>

### 流状态读后清零 / Pipeline status readback resets the counters

[Pipeline.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp)的 `getStatus()` 返回从上次读取或起流以来的累积状态，**每次读取会清零**。不能让两个独立监控者抢读，再把其中一方的零值解释为没有错误。`enableHealthMonitor` 在内部线程报告异常；回调只保存必要字段并快速返回。

### 设备轮询与固件日志 / Device status polling and firmware logs

设备状态回调、heartbeat、固件日志及 monitor polling 接口见 [Device.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h)。各自检查支持性并保存原值，记录配置读回、状态时间窗、取流错误和恢复后真实帧。固件日志开启与日志已成功落盘不是同一结果。

监测轮询间隔由 [Device.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h)的 `ob_device_set_monitor_poll_interval` 设置、`ob_device_get_monitor_poll_interval` 读取，作用于 heartbeat 与固件日志取回，单位毫秒；默认3000ms，有效范围[1000, 10000]，越界值夹取到最近边界；设备不支持时通过 error 报错。C++ [Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)声明为 `setMonitorPollInterval`/`getMonitorPollInterval`，Python 2.1.3 绑定 [device.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)为 `set_monitor_poll_interval(interval_ms)`/`get_monitor_poll_interval()`，绑定参数为 `uint32_t`：负数不在该无符号参数的可表示范围内，不能期待它进入SDK后自动夹取到1000；传入符合声明范围的整数。设置后应 `get` 读回实际值，不以 set 无异常代替。

ROS 的 `monitor_poll_interval_sec`（launch默认`-1`）与此接口不是同一层：节点在 `getParameters()`中读取该参数时把非`-1`且超出[1, 10]的值夹取到该范围并告警；`setupDevices()`中仅当值不为`-1`时乘以1000调用`setMonitorPollInterval`，成功后用`getMonitorPollInterval`读回并记录日志，捕获到SDK `ob::Error`时只告警并跳过本项，不阻断其余配置。`-1`表示不下发设置，设备保持默认3000ms或先前设置，不读回、不随ROS参数自行改变。

ROS 诊断按 [公开工具页](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/diagnostic_tools.md)：丢帧日志、时间戳 CSV、topic statistics、帧延迟及文件描述符观察分别说明采集点和时间域。`frame_timestamp_csv_file` 生成的原生字段不能直接假装满足本仓库 CSV 合同；转换时明确各字段、单位和时钟身份，保留原文件。

SDK自带的timestamp tracker和benchmark见 [SDK工具指南](sdk-tools.md)。它们自动处理全部连接设备，并会改变对时/曝光等状态；不能当作只读诊断直接运行。默认CSV的时钟、配置范围和输出覆盖行为先核对。

`enableHealthMonitor` 用于报告取流异常。发生异常时保留设备和驱动状态；恢复判据取自每路预期帧重新持续到达且可由应用正常消费。等待回调报告所有字段归零，可能错过已经恢复的流。After a pipeline health warning, observe valid payloads on every requested stream. Diagnostic device and driver status is sampled when a problem occurs, so a recovery callback with all-zero status is not assured. [维护者澄清](https://github.com/orbbec/OrbbecSDK_v2/issues/182)

<a id="时间戳与时钟选择"></a>

## 视频与 IMU 的逐流时间戳、有效时长与速率 / Per-stream video and IMU timestamps, duration and rate

分别记录 device、system、global timestamp；host 接收时刻单独测量。SDK API中的微秒/毫秒、ROS sec/nanosec、检查工具纳秒必须显式换算，不凭数量级猜单位。

固定 C++ SDK 的 [Timestamp Types](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md#L11-L13) 列出 `getTimeStampUs()`、`getSystemTimeStampUs()`、`getGlobalTimeStampUs()` 的单位、事件和时钟域。[时钟回退与 Windows 元数据 / Clock fallback and Windows metadata](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md#L18-L19) 说明设备时钟不可用时的主机回退及已依赖元数据的流在元数据异常时的零值条件。

Global时间先检查 `isGlobalTimestampSupported()`，支持时才 `enableGlobalTimestamp(true)`；0表示该帧不可用，必须排除出延迟和捕获时刻比较。Global映射不要求先进行设备对时，但支持设备对时的型号可在开流前调用 `timerSyncWithHost()`；失败不会自动切换帧时间来源。`enableDeviceClockSync(60 * 1000)`的参数是毫秒，0表示请求一次同步，作用于SDK已创建的设备；运行中再次对时可能造成时间跳变，分段统计。

In the pinned Python binding, `get_timestamp()` and `get_system_timestamp()` return integer milliseconds. `get_timestamp_us()`, `get_system_timestamp_us()` and `get_global_timestamp_us()` return microseconds. The binding delegates to C++ and its two millisecond accessors divide by 1000. 保存原值、getter 名称及单位，再显式换算。 [Device and system frame bindings](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp#L60-L77) · [Global frame binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp#L78-L81) · [C++ accessors](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp#L472-L490)

In Python, check `is_global_timestamp_supported()` before calling `enable_global_timestamp(True)`. Read `get_global_timestamp_us()` on the frame. Keep unsupported or zero global values out of comparisons and start a new segment after a clock reset. [Device binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)

To measure delivered frame rate, timestamp arrivals on the host monotonic clock. Log the device, system and global frame timestamps separately with their units. Compute intervals within one clock domain.

视频的 device timestamp 全零而 IMU 的同名字段递增时，按各流分别核对 getter、单位、零值、重复、倒退和首末有效时间。视频设备时间不可用于计算有效时长或速率，不据此否定 IMU 的有效时间；IMU 时间递增也不能替视频证明设备计时有效。仅在同一流、同一时间域的连续有效分段计算首末跨度；至少需要两个可比较样本且跨度为正。接收计数除完整主机观察窗口与 `(N-1)/(t_last-t_first)` 是不同口径，分别标明来源。主机或系统时间用于接收观察，不能据此宣称曝光同步。记录与交付核对见[逐流时间字段有效性](../data-validation.md)和[计数与时间证据](stream-evidence.md)。

If video device timestamps are all zero while the IMU timestamp increases, validate each stream and clock domain independently. Retain raw values, getter names, units, zeros, repeats, reversals and the first/last valid timestamps. Do not compute a video device-time span from zeros or infer IMU timing from video. Use a valid continuous segment of one stream for span rates, requiring two comparable samples and positive elapsed time. Label host observation-window rates separately; host/system receive timestamps do not establish exposure synchronization.

[Context.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Context.h)注明所有 Context 共享 SDK runtime 的时钟类型；切换影响 system/global timestamp，应在流停止时选择并读回，之后按支持条件重新同步设备时间。它不是仅影响某个 Context 的局部开关。

设备时间重置、与主机对时、global timestamp、hardware PPS和PTP各自按 [MultipleDevices.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/MultipleDevices.h)及目标设备接口检查。重置会造成时间轴跳变；将重置前后分段报告，不能把倒退过滤后拼成连续验收。PPS输入接线、电平和实际同步状态需匹配型号手册。

验收输出时钟选择/读回、原始帧号和时间戳、同步前后变化、重置边界、丢失/重复统计。时间戳接近不等于曝光同步；物理证据见 [multi-camera](multi-camera.md)。

### 旧 benchmark 的 GlobalTimestamp 全零 / Zero global timestamp in legacy benchmark CSV

Astra 2 旧 benchmark 的全零列可能来自采集工具未显式启用 global timestamp。SDK v2.9.3 起可用发行包的 `ob_timestamp_tracker -t 30` 分流采集设备、全局、系统和应用收帧时间；工具在设备支持时启用全局时间。保存各列并按时间域比较。The Astra 2 legacy benchmark could emit zero global timestamps while the device supported the feature. Use the released timestamp tracker on a supported device before diagnosing clock hardware. [Issue 139](https://github.com/orbbec/OrbbecSDK_v2/issues/139) · [PR 138 的处理与替代工具](https://github.com/orbbec/OrbbecSDK_v2/pull/138) · [工具说明](../../upstream/OrbbecSDK_v2/tools/timestamp_tracker/README.md)

Astra 2 的另一种现象是 `hasMetadata()` 对可选帧元数据字段均返回 false，并提示 `Metadata phasers are not registered!`。上游最终确认所报 Astra 2 不支持这些字段；重新注册 Windows 元数据无法使其出现。先按机型查询支持性，再决定读取哪一项。普通帧时间戳与这些可选字段是不同的接口。For the reported Astra 2, use supported frame timestamp accessors and check optional metadata support before requesting a field. [Astra 2 最终答复](https://github.com/orbbec/OrbbecSDK_v2/issues/172)

### 时间戳重置配置与信号传播

`OBDeviceTimestampResetConfig`的三个字段见[ObTypes.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)：

| 字段 | 语义与使用条件 |
| --- | --- |
| `enable` | 是否接受重置命令/信号；启用时将输出帧计时器归零。部分型号始终启用，不能关闭 |
| `timestamp_reset_delay_us` | 收到命令/信号到执行归零的延迟，单位微秒；支持范围按实际型号核对 |
| `timestamp_reset_signal_output_enable` | 是否向同步端口输出重置信号；部分型号始终输出，不能关闭 |

先用`getTimestampResetConfig()`读取完整配置，再仅改变任务需要的字段并用`setTimestampResetConfig()`写入、重新读取。Python名称为`get_timestamp_reset_config()`/`set_timestamp_reset_config()`，字段同上，见[Device绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)与[结构绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp)。保留原三字段、请求值、读回及错误；不要用默认构造对象覆盖未了解的其他字段，也不据set返回推断关闭请求生效或重启后持久。

重置是可能传播到其他相机的设备操作。结构注释说明信号经`TIMER_SYNC_IN`输入、默认经`TIMER_SYNC_OUT`输出；根据目标型号、接线和级联范围决定是否允许传播，不能按“只调用一个设备”推断只影响一台。引脚与电平见[同步硬件指南](sync-hub.md)。时间戳归零与图像触发、PPS对时分别处理；恢复配置不会恢复已消耗的旧时间轴，重置前后必须分段。

固定 C++ `f5d59930` 的 [Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L818-L832) 同时描述启用条件并建议调用前禁用，[C 头文件](../../upstream/OrbbecSDK_v2/include/libobsensor/h/MultipleDevices.h#L95-L107) 只描述启用条件。本版 `Device::timestampReset()` 经 [C 实现](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/impl/MultipleDevices.cpp#L66-L72) 进入时钟同步组件。该[组件实际写入](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/component/timestamp/DeviceClockSynchronizer.cpp#L80-L84) 的是 `OB_PROP_TIMER_RESET_ENABLE_BOOL=true`。[官方 Pages 的属性路线](https://orbbec.github.io/docs/OrbbecSDKv2_API_User_Guide/source/3_Application_Guide/ApplicationGuide.html#timestamp-reset) 则以 `OB_PROP_TIMER_RESET_SIGNAL_BOOL` 发出命令，并给出 Gemini 330／Gemini 2 无需额外启用、Femto Mega 系列另需启用的说明。使用前查实际 SDK、目标型号及固件的属性权限，尤其不能仅凭系列名推断支持：固定 [Femto Mega](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/femtomega/FemtoMegaDevice.cpp#L400-L406) 注册启用属性，[Femto Mega I](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/femtomega/FemtoMegaIDevice.cpp#L414-L420) 没有启用该注册。

[配置实现](https://github.com/orbbec/OrbbecSDK_v2/blob/f5d59930ccb9a189f200e58fba4e2ae42664792d/src/device/component/timestamp/DeviceClockSynchronizer.cpp#L27-L77) 仅写支持的字段，随后缓存传入结构。首次读取时不可读的启用与输出字段可返回默认 `true`，后续可能只返回缓存。单独记录结构返回值及可读的设备属性值，遇到不可读标明原因。依赖重置的任务以受影响设备的同一时钟域连续帧检验实际跳变与传播；本版源码可以区分两条调用路径，目标设备行为仍按 [DIFF-005](../CONFLICTS.md) 保留未决。

`timerReset()`／Python `timer_reset()` 是 `timestampReset()`／`timestamp_reset()` 的别名。按实际加载的 SDK 及设备证据判断行为。头文件的60分钟重置建议不是通用精度保证或已运行的自动定时任务；按应用是否允许时间跳变制定操作计划。验收至少包括三字段读回、预期受影响设备、实际帧时间跳变及后续数据，并单独记录未验证的传播或恢复行为。

### 时间来源、曝光参考点与延迟

固定 [SDK时间戳指南](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md)中，`getTimeStampUs()`、`getSystemTimeStampUs()`、`getGlobalTimeStampUs()`均返回微秒，但分别代表帧时间、主机接收时间及映射到主机时钟的帧时间。设备不支持硬件时间戳时，帧时间可来自主机采样回退；不能根据非零值或数值接近system时间推断它来自曝光。依赖metadata的设备若返回0，先核对metadata及Windows注册条件。

同一时钟域且global有效时，`system - global`表示所标记曝光时刻到SDK主机接收的间隔，包含处理和传输并受映射误差影响。原教程区分330长基线默认曝光结束、短基线默认曝光中点，以及支持可配置参考点的设备；global只换时钟域，不改变曝光参考点。比较设备或配置时保留该设置，不能把不同曝光起点的差值直接当作传输性能差异。

REALTIME为默认wall clock。MONOTONIC在Linux/Android使用 `CLOCK_MONOTONIC_RAW`；其他平台使用 `std::chrono::steady_clock`。Linux应用的 `steady_clock`不能未经确认就与SDK RAW值相减。应用事件若要关联帧，必须同源时钟并显式换单位；SDK system时间也不是应用callback/GUI显示时刻。上述均为固定版本文档语义，实际设备时间戳来源及物理曝光同步仍需证据。

<a id="per-stream-timestamp-validity"></a>

### 逐流核对设备时间戳、时长与帧率 / Check per-stream device timestamps, duration and frame rate

视频（彩色、深度、红外）和 IMU（加速度计、陀螺仪）分别核对设备时间戳字段的来源和单位，并记录各流有效样本数、零值、重复、倒退及首末有效值。某一路的设备时间戳全是零时，该路的设备时长和跨度速率记为不可用，即使另一流的时间戳持续递增。有单调接收日志时，按该流的主机接收记录报告持续时间和交付速率，明确采集点与时钟。

Check the origin and units of the device timestamp field separately for video (color, depth, infrared) and IMU (accelerometer, gyroscope) streams. Record each stream's valid sample count, zeros, repeats, reversals and first and last valid times. A stream whose device clock reads zero throughout has no usable device-clock duration or span rate, even when another stream's clock advances. If a host monotonic receive log is available, report duration and delivery rate for that stream from those arrivals and label the measurement point and clock.

在实际启用的彩色、深度等每一路分别记录 SDK 帧序号 `getIndex()`、原始帧时间 `getTimeStampUs()` 和应用消费者的主机单调时钟。若另存 SDK 接收时间 `getSystemTimeStampUs()`，独立标明采集点和时钟域。预热后以消费者接收帧数除以主机单调时钟的实际观察窗口，作为逐流窗口速率，另计序号缺口、重复和异常。对同一路连续、有效、可比较的 N 个样本，设备时间跨度和主机接收跨度分别以 `(N - 1) / (t_last - t_first)` 计算，跨度统一换算为秒。帧时间可能回退为主机采样，来源未确认时标为未确认，不能报告为已验证的设备时钟速率。

For each active stream, record the SDK frame index `getIndex()`, raw frame timestamp `getTimeStampUs()` and the application's monotonic host receive time. Label SDK receive time `getSystemTimeStampUs()` separately if logged. After warm-up, divide each consumer's received count by the actual monotonic observation window and report SDK sequence gaps, duplicates and errors independently. For N valid comparable samples from a continuous segment of one stream, report device-span and host receive-span rates separately as `(N - 1) / (t_last - t_first)`, using seconds for each span. The SDK frame timestamp can fall back to host sampling. Mark an unconfirmed clock source explicitly.

时间戳倒退、重复、重置或不可用时保留原样和事件边界，仅对连续有效分段计算跨度速率。无法取得两个可比较样本或跨度不为正时标记不可计算。FrameSet 配对时间差可用于检查配对情况，物理曝光同步须用独立测量确认。采样字段和窗口记录见[流证据指南](stream-evidence.md)，帧接口见[固定 Frame.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)。

Preserve raw timestamp reversals, repeats, resets and unavailable samples with event boundaries. Calculate span rates only on valid continuous segments and report them as unavailable if fewer than two comparable samples or no positive span is available. Record FrameSet pairing deltas separately and use independent measurements for physical exposure synchronization. See the [stream evidence guide](stream-evidence.md) and the [pinned frame API](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp).

<a id="sdk日志配置与异常字段"></a>

## 交付诊断包、配置日志路径 / Capture a diagnostic bundle and configure log output

先保存出错的配置、原命令、目标设备、系统和连接信息。让工程接受日志目录参数，并记录实际生成的应用、SDK 和固件日志各自的来源、路径和覆盖时段。无法取得固件日志就记录原因。需要图形对照时先释放设备，在可用的图形会话中用[Viewer](developer-tools.md#viewer)检查同一目标；仅有 SSH 且无可用显示时记录该限制。修正后用原命令重跑并保存新帧。

Keep the failing configuration, command, device identity and system/connection details. Make the log directory configurable. Identify each available log as application, SDK or firmware output and record its actual path. Report unavailable firmware logs and the reason. If a Viewer comparison is needed, release the device first. Record a missing graphical session when working over SSH. After the fix rerun the original command and verify new data from the target camera.

[C++日志指南](../../upstream/OrbbecSDK_v2/examples/4.misc.logger/README.md)区分API设置与XML默认值，API显式设置会覆盖XML。`OutputDir`、`MaxFileSize`（MB）、`MaxFileNum`和 `Async`按当前配置文件记录；异步日志异常退出时可能丢失尾部，不能据没有日志认定没有发生错误。验证实际输出文件、级别及轮转，不只检查配置文本。

[Python日志配置](../../upstream/pyorbbecsdk/examples/beginner/LOG_CONFIGURATION.md)用 `pip show pyorbbecsdk2`定位安装位置与OrbbecSDKConfig.xml；在当前隔离环境核对实际文件，不改其他项目共享安装。C++配置路径以发行包/可执行文件的真实加载规则为准，显式记录使用的路径。禁止把“某个XML已修改”当作正在运行的程序已读到新值。

捕获 `ob::Error`时保留 `getFunction()`、`getArgs()`、`what()`、`getStatus()`及 `getExceptionType()`，结合设备身份和操作阶段区分不支持、权限、无设备与超时。SDK异常与普通C++异常分别捕获；错误码只能按相应版本解释，不用字符串包含“timeout”就直接重启或重复升级。

需要独立对照时，用[同一设备与配置在 Viewer 中复查 / Compare the failing application with Viewer](developer-tools.md#viewer)记录图像结果，注明图形会话是否可用。

## Linux USB资源与后端对照

[固定性能教程](../../upstream/OrbbecSDK_v2/docs/tutorial/performance_tuning.md)提出LibUVC/V4L2后端和usbfs缓冲调整；先记录当前后端、实际配置文件、内核、设备/拓扑与同一流组合的基线，再一次改变一项。V4L2的兼容条件须按设备和内核核对，教程称330以外设备要求至少4.16内核，不能据此保证所有新内核均兼容。配置变更后按该流程重启目标应用、重新连接目标设备并读回；不影响其他相机任务。

usbfs限制的真实参数名为`usbfs_memory_mb`，目标路径是`/sys/module/usbcore/parameters/usbfs_memory_mb`；教程正文的`usbfs_buffer_size`不是该sysfs文件名。先读原值，明确需要及系统修改授权后才调整，保存恢复值；128MB是教程示例，不是所有设备的统一最优值。写sysfs是运行时更改，不能通过“写入后重启”自动变成持久配置。持久方式需按目标系统的启动/模块配置设置`usbcore.usbfs_memory_mb`，参见[Linux内核参数文档](https://docs.kernel.org/6.9/admin-guide/kernel-parameters.html)，并在获准重启后重新读取实际值。缓冲读回或丢帧减少不能代替同配置的持续取流、延迟与资源对照。

## WSL中ROS时间戳倒退：核对校时来源

先排除`use_sim_time`、bag回放、设备对时/重启和混合时钟域，再将每个话题的header倒退/重复与宿主、来宾的wall clock相对monotonic变化关联。每批保存WSL版本、发行版、内核、boot_id、开始/结束时刻和实际观察窗口；WSL空闲退出后的新boot不能拼成上一批连续记录。header统计逐话题进行，不把主机墙钟稳定当作全部消息已单调。

在目标发行版只读检查`timedatectl status`、`systemctl is-active systemd-timesyncd chrony`与`systemctl is-enabled systemd-timesyncd chrony`，同时保存对应时间窗的服务日志、实际进程和配置。未安装服务的非零退出应单列，不等于系统无校时。Windows/Hyper-V、WSL系统环境和来宾发行版可能参与不同层的同步；来宾`ps`没有看到进程不能证明没有其它写入者，磁盘配置文件也不能代替进程实际加载配置的证据。

[Ubuntu WSL官方说明](https://ubuntu.com/wsl/docs/stable/explanation/time-sync/)区分24.04及此前的timesyncd与25.10后的chrony默认行为；在WSL中运行的chrony是否允许调时还取决于实际配置。因此先查目标版本与运行状态，不对所有WSL版本套用“关掉timesyncd”。客户要求由Hyper-V同步且本任务明确覆盖专用来宾配置时，可在保存enabled/active状态后隔离冲突的来宾校时服务，按相同任务重新观察；宿主和共享WSL服务不随来宾操作被修改。恢复时按保存的原状态分别恢复启用和运行状态，不能无条件enable/start原先未启用的服务。

变更前后保持相机软件、流配置和观察指标不变，分别报告时钟阶跃、逐话题倒退/重复及实际连续数据。没有再次重现原故障时，只记录条件变化后的结果，不能宣称完整因果反转；短时无跳变也不等于长期稳定、PTP锁定或精确曝光同步。性能测试的宿主持续时间仍用适合该任务的单调时钟，消息原时间戳保留，不通过排序/改写掩盖倒退。
