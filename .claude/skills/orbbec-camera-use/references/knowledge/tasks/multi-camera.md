# 多机：吞吐、物理同步、单机 D2C、跨机空间标定

先读 [connections-multicamera.md](../connections-multicamera.md) 的“多机合同”。四项分别验收，任何一项通过都不替代其他项。

Read the "multi-camera contract" in [connections-multicamera.md](../connections-multicamera.md) first. The four items are accepted separately; passing any one does not replace the others.

<a id="按序列号打开单台设备--open-one-camera-by-serial-number"></a>

## C++ 或 Python 按序列号只打开指定相机 / Open only the selected camera by serial number in C++ or Python

指定目标时先从设备列表读取标识，再只打开该设备。C++ 用 `getSerialNumber(i)` 和 `getDeviceBySN(serial)`；Python 用 `get_device_serial_number_by_index(i)` 和 `get_device_by_serial_number(serial)`。逐个打开设备再比较序列号会占用无关设备，也可能在到达目标前就遇到另一台设备的错误。打开后核对返回设备的身份。见 [C++ DeviceList](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp) 和 [Python 声明](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)。

In C++, call `Context::queryDeviceList()` to obtain a `DeviceList`. Read serial numbers from the list with `getSerialNumber(index)` before opening. Use `getDeviceBySN(serial)` once, for the requested serial, and verify the opened identity before starting streams. In Python use `get_device_serial_number_by_index(index)` followed by `get_device_by_serial_number(serial)`. Checking `DeviceInfo` by opening each camera can tie up another application’s device.

## Gemini 330 的接线与能力边界 / Gemini 330 connections and supported modes

Gemini 330 USB 英文 V1.6 的[物理42页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0042.md)把固定帧率与被动触发上限分开：90/60/30fps 对应的被动频率上限为45/30/15Hz，最小间隔分别为22.3/33.4/66.7ms；其它行读取原表。不能直接用采集FPS作为触发频率，亦不把这张USB手册表外推到GMSL型号。较新固件的FPS boost条件见下节，不能用旧表直接否定可达到的任务。实际模式、固件、profile和新增帧仍须验证。

同版脉宽原文有待澄清：[物理43页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0043.md)要求100µs正脉冲，[物理44页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0044.md)的Pin6 VSYNC_IN写1ms，未解释适用条件区别。保留双方来源，不能自行选一个通用值。Pin5 RESET_IN是另一种带20Hz/50%占空比/连续周期条件的复位输入；同步接线按Pin6及原连接器朝向图核对。页43的≤5ms说明附有关闭AE的条件，不能替代客户约定的物理曝光同步指标。

## 任务合同（开始前固定）

机型与台数；端口/网络拓扑；每台序列号；共同 profile（编码、分辨率、帧率）；持续时间；同步模式；最低可接受吞吐；同步误差条件；是否要求跨机空间对齐及其误差条件。

Fix these before starting: models and camera count; port/network topology; serial number of each unit; common profile (encoding, resolution, frame rate); duration; sync mode; minimum acceptable throughput; synchronization-error condition; whether cross-camera spatial alignment is required and its error condition.

## 1. 每机真实吞吐

For each stream, measure host arrival intervals on a monotonic clock. Keep SDK frame timestamps in separate columns with their own units and clock domains. [Timestamp domains and clock selection](diagnostics-and-time.md#时间戳与时钟选择).

Identify each requested camera from the device list before opening it, and verify its identity after opening. Measure each camera’s actual stream payload and rate against the original common-profile requirement; a lower-profile experiment is a separate result, not a pass for the original request.

- **入口**：逐机启动（SDK 复用程序按序列号，或 ROS 2 每机独立命名空间）。
- **执行**：所有目标流同时运行合同时长，逐机记录帧数与相邻帧间隔。以主机单调时钟记录接收时刻，并分列保留 SDK 帧时间戳。选择时基和换算单位见[时间戳与时钟选择](diagnostics-and-time.md#时间戳与时钟选择)。
- **证据**：每流实际 rate/帧计数/最大间隔；不是只看“开了几个进程”。带宽（USB/以太网）为共同瓶颈时记录总线实际速率。
- **失败分支**：部分机帧率不足/丢帧 → **先报告原目标未达合同**（写明各机实际值）；另设实验可调低共同 profile 或排查带宽，但该实验结果不能作为原目标通过；修改项须单变量对照。

## 2. 物理同步

Check the target models, wiring, firmware, trigger modes and actual timing before claiming physical synchronization. Matching timestamps or a complete FrameSet does not by itself prove simultaneous exposure; evaluate the requested synchronization error with an appropriate independent measurement.

先按[同步取证与误差测量](synchronization-measurement.md)固定事件、共同参考、关联方法、窗口、误差公式与不确定度。指南包含PTP配置/状态区别、已有LinuxPTP主机的只读取证及电气/光学测量步骤；具体相机状态来源和仪器条件仍须按目标组合确认。

使用外接同步集线器时，先按[Sync Hub Dev/Pro接线与版本说明](sync-hub.md)核对Hub版本、线缆间距、两端针序和电平。下载名含Sync Hub 2的固定PDF正文实际为Dev/Pro v1.0；不能从文件名推断其他硬件适用性。

When using an external sync hub, first check the hub version, cable spacing, pin order at both ends, and voltage levels in the [Sync Hub Dev/Pro wiring and version note](sync-hub.md). The pinned PDF whose download name contains "Sync Hub 2" is actually Dev/Pro v1.0 in its body; do not infer applicability to other hardware from the file name.

USB 星型同步想确认每台真的收到了硬触发，或某台拔插后能再次收触发时，按[USB 星型触发验收](sync-hub.md#usb-star-trigger-validation)对比开关输出和静默、单发窗口。连续出帧的 `SECONDARY_SYNCED` 需要另外验证触发传递。 For a USB star hub, use the [pulse delivery check](sync-hub.md#usb-star-trigger-validation) before treating continuous frames or a recovered stream as evidence of synchronization.

通过GMSL同轴链路由主机发送触发时，按[GMSL同步指南](gmsl-synchronization.md)选择模式、端口和唯一控制者。相机都可为从机；`gmsl_trigger_fps=3000`在所核驱动中是名义30fps设置，并含实际周期偏移，不能当作3000fps或精确30Hz的测量结果。

- **入口**：官方示例 [multi_camera_synced_verification_tool](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_synced_verification_tool/multi_camera_synced_verify.launch.py)、[multi_camera_time_sync](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_time_sync/image_sync_example_node.cpp)、[action_command](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/action_command/README.md)（网口 Gemini 335Le 组）；硬件触发接线按型号码手册。
- **证据**：触发/曝光事件的独立测量：**电信号测量**（触发/频闪输出接示波器或逻辑分析仪）、**闪光靶**（闪烁目标同时出现在各机图像中）或**运动靶**（同一事件在各机图像中的位置/时刻）才是物理曝光/触发证据。官方同步验证工具的配对误差统计只是**时间戳级**统计，不能当作物理曝光/触发证据；仅“时间戳接近”不算物理同步；主从模式配置读回也不是最终证据。
- **失败分支**：时间戳域不同 → 先统一时间域（驱动 `time_domain` 实际支持性需验证）；无同步硬件 → 明确报告“软件时间戳级同步”，不称硬件同步。

### 触发帧率提升与曝光上限（FPS boost）

固定[330固件记录物理第1页](../../upstream/manuals/manual-b4d4f28e398833fe/page-0001.md)在V1.8.10条目中说明：USB 3.0或GMSL2连接、配置帧率30fps及以下时，可选择FPS boost，把支持的最大触发频率从配置帧率的一半提升到全帧率；同时最大曝光时间约减少50%。该行列出的产品为335/336/330、335L/336L/330L及335Lg，未列335Le；默认关闭。不要把这个条件外推到Ethernet、USB2或未列出的型号，也不把开关解释为提高自由运行帧率。

The pinned 330 firmware record (physical page 1) states under V1.8.10: with a USB 3.0 or GMSL2 connection and a configured frame rate of 30 fps or lower, FPS boost may be enabled to raise the supported maximum trigger frequency from half the configured rate to the full rate, while the maximum exposure time is reduced by about 50%. The listed products are 335/336/330, 335L/336L/330L, and 335Lg, not 335Le; the feature is off by default. Do not extrapolate this condition to Ethernet, USB 2, or unlisted models, and do not interpret the switch as raising the free-run frame rate.

原表30fps行由关闭时0–15Hz、间隔>66.7ms，变为开启时0–30Hz、间隔>33.4ms；60/90fps两行的限制没有随开关提高。频率列与间隔列的取整均保留，执行时依目标实际周期、曝光及独立计数确定可用速率，不仅凭开关读回宣称达到名义30Hz。更高触发频率与原来较长曝光不一定能同时满足；客户同时要求两者时保留两项验收，不静默降低曝光目标。

1. 保存每台设备的实际连接、固件、profile、同步模式、曝光/AE配置和原boost值。按[属性指南](parameters.md)检查`OB_PROP_FPS_BOOST_BOOL`的读写支持性；[固定Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)另明确USB2及更低连接不生效。335/336的列名不等于本机已支持，仍以匹配版本及实际设备为准。
2. 停流后配置适用的同步模式、boost和曝光，再重新启动。C++用`setBoolProperty`/`getBoolProperty`，Python用`set_bool_property`/`get_bool_property`及`OBPropertyID.OB_PROP_FPS_BOOST_BOOL`；具体签名见[Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)及[Python声明](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)。查询并读回调整后的实际曝光范围与值，不把约50%写成所有profile的精确上限。
3. ROS 2固定[330 launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_330_series.launch.py)提供`enable_fps_boost`，默认false；[节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)在launch配置生效且设备支持读写时写入并读回。仅传`enable_fps_boost:=true`不证明设备已采用；SDK JSON的优先级和当前模式也须核对。没有读回或实际流证据时不能将跳过设置当成功。
4. 根据新的周期/曝光条件安排触发，逐流核对新增帧、实际间隔、丢失和物理曝光关系。软触发FAQ的估算式、旧手册表与新boost条件分别保留版本，不机械套用一个通用周期。任务结束恢复原设置并复查可再次取流；恢复失败单独报告。

### 触发模式下的彩色流不一定跟随触发

同一V1.8.10条目的[物理第2页](../../upstream/manuals/manual-b4d4f28e398833fe/page-0002.md)明确：335/336/330的rolling-shutter彩色传感器在触发模式下仍按配置帧率连续输出，不与触发信号同步。不要把深度触发成功、FrameSet配对或D2C当作这一路彩色曝光已经同步。先确认客户要求的是时间戳配对还是物理曝光；确需后者时，检查目标型号/传感器的实际支持条件，并用[独立测量](synchronization-measurement.md)验收，不能静默改变原要求或外推到未列出的型号。

The same V1.8.10 entry (physical page 2) states that the rolling-shutter color sensor in 335/336/330 keeps streaming continuously at the configured frame rate in triggering modes and is not synchronized to the trigger signal. Do not treat a successful depth trigger, FrameSet pairing, or D2C as proof that this color exposure is synchronized. First determine whether the customer requires timestamp pairing or physical exposure; for the latter, check the actual support conditions of the target model/sensor and accept with [independent measurement](synchronization-measurement.md). Do not silently change the requirement or extrapolate to unlisted models.

## 3. 单机 D2C（深度→彩色对齐）

Ethernet组触发的专门步骤见本文末尾；触发成功和D2C是独立检查。

- 复用 [data-processing.md](data-processing.md)：FrameSet + Align（或硬件 D2C）。
- **证据**：对齐后深度与彩色同尺寸；边缘/不连续处无严重错位（记录检查方法）；每台分别验证，不因一台通过推断其他台。
- **失败分支**：某台对齐异常 → 重新读取该台标定参数（[calibration.md](calibration.md)）并比较。

- Reuse [data-processing.md](data-processing.md): FrameSet + Align (or hardware D2C).
- **Evidence**: after alignment, depth and color have the same size; no severe misalignment at edges or discontinuities (record the check method); verify each camera separately, and do not infer the others from one pass.
- **Failure branch**: an alignment fault on one camera → re-read that camera's calibration data ([calibration.md](calibration.md)) and compare.

## 4. 跨机空间标定

- **先确定任务**：CAD标称几何可按已知原点、轴向和单位计算变换，结果保留“标称”身份；它不等于实测标定。实测任务再确定观测方法、精度要求和独立验证数据。统一的[位置、旋转与平移关系](calibration.md#positions-displacement-and-extrinsic-translation)适用于两者。

- **Define the task first**: CAD nominal geometry can be used to compute a transform from a known origin, axes, and units, but the result keeps "nominal" status and is not a measured calibration. A measured task must then define the observation method, accuracy requirement, and independent validation data. The shared [position, rotation, and translation relations](calibration.md#positions-displacement-and-extrinsic-translation) apply to both.
- **按方法准备输入**：公共视场内的对应点是[一种可执行方法](spatial-alignment.md)，不是所有跨机变换的必要条件。若两台相机的光学坐标系已分别通过测量确定在共同参考系M中的位姿，可按 `T_B_from_A = inverse(T_M_from_B) * T_M_from_A` 合成；每段须有真实来源、方向、单位与不确定度，机械外壳或安装孔的位置本身不足以确定光学位姿。涉及深度与彩色之间的转换时才需要相应设备/profile的D2C外参。
- **执行与证据**：对应点路线按其观测条件采集、拟合和留出验证；共同参考系路线核对每段测量及变换链。参数写入实际消费系统后重新读取，并以未参与求解的观测检查约定的几何误差。装置和目标固定时不强制同时采集；运动场景须满足所需时间对应条件。
- **失败分支**：缺少所选方法需要的观测或位姿、方向/单位未知、独立误差超限时保留原始数据并报告未通过。公共视场不足只阻塞依赖它的观测路线；无外参依据时不能用单位矩阵冒充空间对齐。

## 记录格式

逐设备、逐流：序列号、实际 profile、计数、时间窗、配对数与误差；host 接收时间、SDK 时间、设备捕获时间分开列。报告区分“设置/读回成功”“数据计数”“物理同步测量”“空间误差”四个层级。

Record per device and per stream: serial number, actual profile, counts, time window, pair count and error; list host receive time, SDK time, and device capture time separately. The report distinguishes four levels: "setting/readback success," "data counts," "physical synchronization measurement," and "spatial error."

## 离线证据检查工具

- [时间线合同与检查](stream-evidence.md)：每机每流窗口速率、计数丢失、时间戳与一对一配对；阈值由任务预先约定。
- [三维对应点刚体外参](spatial-alignment.md)：有明确单位和对应关系的实测点可求解变换，以未参与拟合的点单独验证；不能从无证据场景生成外参。
- [ROS多机保存与配对](ros-tools.md)：按真实目标流保存、检查配对目录重叠和重复使用问题；配对输出不代表物理曝光同步。

- [Timeline contract and checks](stream-evidence.md): per-camera, per-stream window rate, count loss, timestamps, and one-to-one pairing; thresholds are agreed in advance by the task.
- [3D corresponding-point rigid extrinsics](spatial-alignment.md): measured points with explicit units and correspondences can solve a transform, validated separately on points not used in the fit; do not generate extrinsics from a scene without evidence.
- [ROS multi-camera recording and pairing](ros-tools.md): record the real target streams and check pairing-directory overlap and reuse; paired output does not mean physical exposure synchronization.

用 [SDK 多机同步示例](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/README.md)的 [analyze_sync.py](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/scripts/analyze_sync.py) 或[独立示例的同版分析器](../../upstream/Multi-Device-Synchronization-Example/scripts/analyze_sync.py)读取 `sync_<depth|color>_devN_SN.csv`。保留原始 CSV，每次采集使用独立工作目录。分析时把同一采集会话的输入副本放在一个目录，逐台核对 `devN`、序列号和流，显式传入该目录及指向全新目录的 `--output`。即使两次采集的序列号相同，也分别分析。分析器拒绝同一 `devN` 对应多个序列号的输入。输入检查通过后，分析器会清理输出目录中已有的分析 CSV，以免零配对的新运行留下旧结果。省略 `--output` 时会清理输入目录下的分析子目录。保存每次命令、日志和产物，分别指定本次的 `--fps`、`--threshold`（微秒）、`--ts-source` 和 `--frame-num-source`。[输入检查](../../upstream/Multi-Device-Synchronization-Example/scripts/analyze_sync.py#L216) · [输出清理](../../upstream/Multi-Device-Synchronization-Example/scripts/analyze_sync.py#L653)

Keep the raw CSVs and analyze one capture session at a time. Check each `devN`, serial number, and stream before analysis, then pass the input directory and a new `--output` directory for every run. The analyzer rejects a device index that maps to multiple serials. It cleans previous analysis CSVs after input validation, including when the new run produces zero pairs. Its default output location is under the input directory.

<a id="sync-analyzer-time-base"></a>

### analyze_sync.py 的全局时间与 RGB–D 配对 / Check global time in per-device RGB–D pairing

独立示例 `4423e8e6ea96dcfaab004619ca720da5eac6efdc` 和固定 C++ SDK `f5d59930ccb9a189f200e58fba4e2ae42664792d` 的分析脚本字节一致，SHA-256 为 `d5df9156ecb93ff458338dc4c2bf78721c7781706ee3e4113971490743205c4d`。这版脚本在深度和彩色的全局列均被判有效时，显式 `--ts-source global` 仍会用设备时间做单机 RGB–D 配对。跨设备匹配使用全局列。单机 CSV 里的 `diffGlobalUs` 是对已选配对的差值，出现该列或主报告打印 `Time base: global` 都不足以确认实际配对时钟。[单机时钟选择](../../upstream/Multi-Device-Synchronization-Example/scripts/analyze_sync.py#L455) · [SDK 同版实现](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/scripts/analyze_sync.py#L455)

若任务要求用全局时间做单机 RGB–D 配对，对上述脚本使用 `--ts-source auto`。先从原始 CSV 核对每个所需流的 `global_ts_us` 在验收窗口完整、有效并与采集时记录的时钟域相符。脚本仅用列内是否出现非零值做初筛。逐设备检查分析日志中的 `ts source: global`，再将单机输出中的深度和彩色帧号、时间戳和配对结果与输入复算。任一所需流缺少可用全局时间，或日志显示回退到 `device`，就记录全局配对未满足；检查采集时钟并重新取证。若更换分析器版本，先用已知配对的小样本确认选项和输出。

For these byte-identical pinned analyzers, explicit `global` uses device timestamps for per-camera RGB–D pairing when both global columns are available, even though cross-device pairing uses global timestamps. Use `--ts-source auto` after validating the captured global timestamps. Require `ts source: global` for each required camera and verify the depth/color pairs against the raw CSVs. If `auto` falls back or the capture does not have a valid global time base, record the missing evidence and check the capture clock before recapturing.

输出包括 `analysis_multi_device/sync_matched_<sensor>.csv`、`sync_failed_<sensor>.csv`，以及 `analysis_per_device/per_device_devN_SN.csv`、`per_device_drops.csv`。未配对帧已经被采集，不能算作丢帧。帧号分析以步长1为基础，重复/回退会改变统计基线，先核对实际计数器及HDR语义；`auto` 回退到设备时钟不证明不同相机时钟已对齐。记录最终采用的时间域与帧号字段，再用独立检查核验，不把默认阈值或脚本成功退出写成物理同步通过。

## ROS多机绑定、启动和软触发

参考 [四机配置](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/multi_camera/multi_camera_synced_verification_tool.md)，按实际设备替换每台序列号/端口及型号launch，使用独立 `camera_name` 与对应的配置文件。每个 IncludeLaunchDescription 放在独立 GroupAction 中，防止参数在不同相机间相互影响。要求相同FPS时，逐机查询并选择真正共有的profile，不能只把同一个数字写进YAML。

Use the [four-camera configuration](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/multi_camera/multi_camera_synced_verification_tool.md), replacing each serial/port and model launch with the real device, and use a distinct `camera_name` with its matching configuration file. Put each IncludeLaunchDescription in its own GroupAction so parameters do not leak between cameras. When the same FPS is required, query each camera and select a profile that all actually share; do not just write the same number into YAML.

Primary/Secondary Synced接线和模式按型号手册执行，先启动secondary、primary最后启动；四机示例的0/2/4/6秒是参考安排，不是设备已就绪的测量证据。先确认各secondary配置/链路和目标流状态，再启用primary，记录真实启动与首帧时刻。无流或低帧率时，逐一核对端口/序列号映射、供电、总线共享、profile、QoS及消费端负载；降低profile只能作为定位实验，不能替原合同验收。系统USB缓冲/DDS调整按 [资源指南](ros-advanced.md)保存原值并做相同条件对照，不自动全局套用教程数值。

[软触发FAQ](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/8_FAQ/FAQ.md)给出的周期估算使用微秒：`T_us >= 1000000/fps * N + 2*exposure_us`，其中N是每次触发的帧数。实际ROS [参数定义](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/launch_parameters.md)和 [节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)中的 `software_trigger_period` 使用整数毫秒；应先换算并向上取整。例如10 FPS、N=1、曝光5000 us时，此公式给出110000 us，即110 ms，不能直接填110000当作毫秒。该公式不是所有固件的保证值；核对实际模式、曝光单位、支持范围和新增帧统计。

软触发下需要多流聚合时，按 [聚合模式](stream-configuration.md)使用 `frame_aggregate_mode=full_frame` 并检查每个请求流是否存在；聚合后的共同输出不证明曝光同步。单次服务的 `data=false` 成功返回也不代表实际触发，详见 [工具指南](ros-tools.md)。

软触发接口的固定注释还有一处差异：C++ [Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)的`triggerCapture()`正文说明SOFTWARE_TRIGGERING，但一条attention写成非HARDWARE_TRIGGERING会忽略命令；其转发的C接口[MultipleDevices.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/MultipleDevices.h)两处均说明SOFTWARE_TRIGGERING。见[DIFF-006](../CONFLICTS.md)。本任务按C接口声明及公开软触发流程选择软件触发模式，仍须查询支持性并验证实际新增帧；不因该C++注意项而改为硬件模式，也不将命令返回视为曝光证据。

## SDK firmware-timed capture

[固定Python应用指南的Timed Capture](../../upstream/pyorbbecsdk/docs/_sources/source/5_Application_Guide/ApplicationGuide.md.txt)区分两条周期触发路径：Gemini 2/2 L及早期Gemini 330固件由应用周期调用`trigger_capture()`；Gemini 330系列从固件 **v1.5.10**、OrbbecSDK **v2.2.12**起，文档提供固件内置定时采集。这个SDK最低版本不是Python wrapper版本；仍需核对实际加载的SDK、固件、绑定以及目标设备支持性。

| 固件定时控制 | 属性 | 类型与含义 |
| --- | --- | --- |
| 自动触发开关 | `OB_DEVICE_AUTO_CAPTURE_ENABLE_BOOL`（216） | bool；true启用，false切回手动触发 |
| 自动触发间隔 | `OB_DEVICE_AUTO_CAPTURE_INTERVAL_TIME_INT`（217） | int，单位毫秒；原示例67只是配置示例 |

Table: firmware-timed capture properties. Auto-capture enable (216) is a bool: true enables, false returns to manual triggering. Auto-capture interval (217) is an int in milliseconds; the original example value 67 is only a configuration example.

上述名称在固定[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp)和[SDK头文件](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)中均存在。按[属性流程](parameters.md)分别查询权限、当前值及间隔范围；保存原同步配置、自动触发状态和间隔，设置顺序如下：

The names above exist in the pinned [Python bindings](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp) and [SDK header](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h). Use the [property workflow](parameters.md) to query permissions, current values, and the interval range separately; save the original sync configuration, auto-trigger state, and interval, then apply this order:

<a id="software-trigger-readback"></a>

### 软件触发模式的设置、读回与帧核对 / Set and verify software triggering

For host-triggered capture, read the whole sync configuration, change the mode, write it and read it back. Once the requested streams are running, send the software trigger and check which new frames each device actually delivered. [C++ sync configuration](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L772) · [C++ trigger](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp#L790) · [Python binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp).

1. 读取完整同步配置，仅把`mode`改为`SOFTWARE_TRIGGERING`，再写入并读回。Python使用`get_multi_device_sync_config()`/`set_multi_device_sync_config()`；不新建空配置覆盖已有延迟及每次触发帧数。
2. **仅选固件定时捕获时**，用`set_int_property`设置217的目标毫秒间隔，再用`set_bool_property`把216设为true，并分别读回。C++使用相同属性及`setIntProperty`/`setBoolProperty`。`67`、表格默认范围或主机定时器周期不替代当前设备允许值。
3. 按[采集流程](capture.md)取得所需流的新数据，记录实际profile、每次触发帧数、帧计数与时间戳。配置片段没有完成取流和数据验收；同时启用Color/Depth时，固定[同步模式定义](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)要求两者相同profile FPS。实际输出频率须测量，不由`1000/interval_ms`直接宣称达标。

复查软件触发日志时，按请求保存目标序列号、本地请求标识（如有）、时间戳及返回或异常；再按序列号和流核对新帧、帧号及时间戳来源。若日志没有可贯穿请求与帧的事件标识，最近时间只能产生候选配对。分别统计请求数、可确认的匹配、未匹配请求及未匹配帧。

When reviewing software-trigger logs, record the target serial, local request ID if available, timestamp and return or exception. Check newly delivered frame numbers and timestamp sources per serial and stream. If the records provide no event identity across the request and frame, treat nearest-time matches as candidates. Report request totals, confirmed matches, unmatched requests and unmatched frames. [Trigger log and frame association](synchronization-measurement.md#log-evidence-layers).

明确由谁产生周期触发：上面的ROS `software_trigger_period`由主机定时调用`triggerCapture()`，不会自动配置216/217。使用固件定时路径时，不再叠加本任务的主机周期触发循环；客户明确要求固件触发而当前组合不支持时，应报告具体缺项，不能用主机线程替代后宣称满足。只需周期采集且允许主机路线时，使用已有软件触发流程。

结束时按任务最终目标关闭或恢复自动触发、间隔和同步配置，并记录读回及正常停流；不假定`Pipeline.stop()`已经恢复设备定时设置。头文件另有134/135/136捕获间隔属性，但固定资料未说明它们与216/217的替代或依赖关系，135/136也没有明确单位，不能因名称相近混用。主机`triggerCapture()`的频率限制仍按原接口解释，不外推为固件定时周期的保证。

## Ethernet Group Actions

完整配置步骤见[Action Command指引](action-command.md)，包括逐机 Action block、ROS配置服务的副作用、失败后的部分写入和三种触发时间编码。C++、Python与ROS 2共用设备/时间语义，分别使用对应发送接口。

Full configuration steps are in the [Action Command guide](action-command.md), including per-camera Action blocks, side effects of the ROS configuration service, partial writes after failure, and the three trigger-time encodings. C++, Python, and ROS 2 share device/time semantics but use their respective send interfaces.

当前公开 [Action Command示例](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/action_command/README.md)明确要求 Gemini 335Le 固件至少1.8.24、SDK至少2.10.2；其他型号不据此推断支持。主机和目标设备处于可达网络，按真实设备地址修改 [双机launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/action_command/multi_action_command.launch.py)的两个 `net_device_ip` 和相机名称，使用 `sync_mode=group_actions`、`enable_ptp_config=true`。样例地址只是占位示例。

先读取设备的 Action device key、group key、group mask 支持性及值，确保发送参数与目标组一致，再启动该launch。使用 `ros2 service type` 和 `ros2 interface show`核对实际 `~/send_action_command` 服务；定义见 [SendActionCommand.srv](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/srv/SendActionCommand.srv)。即刻模式其余时间字段为0；延迟模式要求正 `delay_ms` 且 `scheduled_time=0`；绝对模式要求 `delay_ms=0`，时间编码为 `(seconds << 32) | nanoseconds`，不是普通微秒整数。秒与纳秒范围按服务实现核对。

[节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/action_command_node.cpp)的相对延迟基于主机 `system_clock` 转为PTP编码；先核对主机/设备时钟关系和同步状态，不能只看到PTP开关为true便认定目标时间正确。保留响应的 `encoded_scheduled_time`、逐机帧序号、时间戳域和实际数据。服务 `success` 仅表示SDK发出了命令，协议没有设备ACK；是否触发、是否所有设备收到及曝光同步仍按实际帧和独立物理测量判断，不因缺帧自动连续重发。

## 独立多机同步示例（SDK v2）

[官方独立仓库固定快照](../../upstream/Multi-Device-Synchronization-Example/README.md)及[330 系列说明](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md)提供 USB、Ethernet 和 GMSL 的分型号入口。固定提交是 `4423e8e6ea96dcfaab004619ca720da5eac6efdc`（v2-main）；仓库旧 main 基于 SDK v1，仅演示 Femto Mega，不能把两条分支的 SDK/API 与适用型号混用。上游将 SDK v2 主仓库示例列为权威更新来源；本地快照未包含预编译 SDK 和构建依赖，不能直接作为完整可构建发行包。仓库 LICENSE 为 MIT，cJSON 自带独立 MIT 版权声明；未收录依赖的许可另行确认。

The pinned [official standalone snapshot](../../upstream/Multi-Device-Synchronization-Example/README.md) and the [Gemini 330 series notes](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md) provide per-model entry points for USB, Ethernet, and GMSL. The pinned commit is `4423e8e6ea96dcfaab004619ca720da5eac6efdc` (v2-main); the repository's legacy main is based on SDK v1 and demonstrates Femto Mega only, so do not mix SDK/API or supported models between the two branches. Upstream names the SDK v2 main-repository samples as the authoritative update source; the local snapshot does not include a prebuilt SDK or build dependencies and is not a complete buildable distribution as-is. The repository LICENSE is MIT; bundled cJSON carries its own MIT notice; licenses for dependencies not collected here must be confirmed separately.

### GMSL 触发程序和采集程序 / GMSL trigger and capture programs

在 Jetson AGX Orin 或 Orin NX 上使用 GMSL PWM 触发时，`MultiDeviceSync` 负责设备同步配置、采集和预览，`MultiDeviceSyncGmslTrigger` 提供 PWM 信号。先启动所需数据流，再开启触发信号。触发程序不采集或预览图像，职责说明见[上游运行注意事项](../../upstream/Multi-Device-Synchronization-Example/README.md#notes)。USB 和以太网相机使用 `MultiDeviceSync`。见[GMSL 多机同步的采集程序、触发程序与支持平台](../../upstream/Multi-Device-Synchronization-Example/README.md#program-overview)和[GMSL 触发程序的启动与退出](../../upstream/Multi-Device-Synchronization-Example/README.md#4-run-multidevicesyncgmsltrigger)。

The [capture and trigger applications](../../upstream/Multi-Device-Synchronization-Example/README.md#program-overview) lists two executables: `MultiDeviceSync` (USB/Ethernet/GMSL; Windows, Linux x64, Linux ARM64) and `MultiDeviceSyncGmslTrigger` (GMSL PWM trigger source; Linux ARM64 on Jetson AGX Orin / Orin NX). For GMSL2/FAKRA PWM testing, run both applications. The PWM generator supplies the hardware trigger while acquisition and preview run in the main application. [Runtime notes](../../upstream/Multi-Device-Synchronization-Example/README.md#notes). USB and Ethernet use `MultiDeviceSync`. Follow the standalone README's CMake build steps in a checkout with the required SDK and build dependencies. It places build artifacts under `build/bin/`.

### USB 同步盒主从接线 / Wire primary and secondary USB cameras to the sync hub

For Gemini 335 USB cameras, connect the 8-pin hardware sync ports to a sync hub. In a star topology enable trigger output on the primary camera only. For a daisy chain enable the outputs used to forward the signal. Start the secondary streams before the primary. Check the [USB star wiring and I/O voltage](sync-hub.md#gemini-330-usb-star-wiring) and the [Gemini 330 series mode table](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md) for the actual model and interface.

以 Gemini 335 USB 为例，多机同步时将相机的 8 针同步口接到同步盒。星形接线时主相机接 `Primary In`，从相机接各编号的 `Secondary Cam`；[核对接线图与 I/O 电压](sync-hub.md#gemini-330-usb-star-wiring)，并[按序列号确认主相机](sync-hub.md#identify-primary-in-camera)。使用主从相机的星形接线时由主相机输出触发，菊花链中负责转发的从机也要启用输出。[330 系列上游支持表](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md)将 335Lg 列在 GMSL 行。335Lg 经 USB 取流并使用 AUX 同步时，按 USB 实际连接读支持位、设置读回和验证帧响应。

多路 USB 并发出现 `UVC_ERROR_NO_MEM`、URB 提交失败或开流后帧数过少时，按[USBFS、URB 与队列诊断](../troubleshooting/usb-stream-buffers.md)复跑自由运行与相同 profile。

[示例 SDK 配置 XML](../../upstream/Multi-Device-Synchronization-Example/config/OrbbecSDKConfig.xml)是 SDK 环境配置，与逐设备同步 JSON 分开；固定 CMake 在配置阶段仅对 Windows 复制该 XML，而两个目标的构建后步骤又复制捆绑 SDK 的 bin/lib 内容到输出目录，可能覆盖同名文件。上游捆绑 Linux SDK XML 与该示例 XML 不同：前者含 `ClockSource` 和 `Gemini309g` 等配置，后者没有；不能假定两者字节或运行效果相同。使用与目标 SDK 匹配的 XML，检查最终输出文件、实际加载路径和配置生效情况，勿直接跨版本覆盖。

<a id="synchronization-delay-fields"></a>

<a id="sync-delay-and-threshold"></a>

### 同步延迟字段的单位 / Synchronization delay units

逐设备 JSON 中的 `depthDelayUs` 和 `colorDelayUs` 分别控制深度与彩色触发输入延迟，`trigger2ImageDelayUs` 控制输入触发到采图的延迟，`triggerOutDelayUs` 控制输出触发的延迟。四项均以微秒计，选值须结合型号、同步角色及接线。[触发延迟字段与微秒单位](../../upstream/Multi-Device-Synchronization-Example/README.md#L168-L172)

The per-device JSON uses microseconds for all four delays. `depthDelayUs` and `colorDelayUs` refer to the depth and color trigger inputs. `trigger2ImageDelayUs` runs from incoming trigger to image capture. `triggerOutDelayUs` delays the outgoing trigger. Choose values for the actual device series, synchronization role and wiring. [Trigger delay fields and their units](../../upstream/Multi-Device-Synchronization-Example/README.md#L168-L172)

### 同步分析脚本阈值 / Timestamp analysis threshold

同步精度分析中的 `--threshold` 以微秒计，默认 5000。它用于判定匹配组内的最大与最小时间戳之差，达到阈值即标记异常。The analysis threshold sets the allowed timestamp range within a matched group, in microseconds. [阈值选项原文 / Threshold option](../../upstream/Multi-Device-Synchronization-Example/README.md#L288) · [分析程序 / Analysis script](../../upstream/Multi-Device-Synchronization-Example/scripts/analyze_sync.py)。

现场先确认独占目标设备、接线及支持的模式，再在程序工作目录准备 [MultiDeviceSyncConfig.json](../../upstream/Multi-Device-Synchronization-Example/config/MultiDeviceSyncConfig.json)。逐台填写 `sn`，核对 `syncConfig` 的 `syncMode`、延迟（`depthDelayUs`、`colorDelayUs`、`trigger2ImageDelayUs`、`triggerOutDelayUs`）、`triggerOutEnable`、`framesPerTrigger`，以及 `streamConfig` 的深度/彩色宽、高、fps、format。选择 `0` 读取 JSON 并写入同步配置。源码先 `setMultiDeviceSyncConfig()` 再打印 `getMultiDeviceSyncConfig()`，要逐项比较读回。开流时按载入的主从角色先启动 secondary，再启动 primary。它在匹配 SN 前用 `getDevice(i)` 打开所有枚举设备，共享环境应隔离授权设备或改为按序列号打开。

GMSL 由独立触发程序控制时，先让相机流就绪，再由唯一控制者启动触发，具体权限、频率编码、关闭句柄影响与验收见[GMSL 指南](gmsl-synchronization.md)。330 系列说明列出的 335Lg 模式与 USB/Ethernet 不完全相同；按目标型号、固件及连接核验，不能将其中一个型号的接线/频率泛化。示例日志和 CSV 仅作配置与时间戳数据来源，物理曝光同步仍按本节测量合同独立验收。

For the pinned SDK v2 standalone example, set the real `sn`, `syncConfig`, and optional per-sensor `streamConfig` in the working-directory [MultiDeviceSyncConfig.json](../../upstream/Multi-Device-Synchronization-Example/config/MultiDeviceSyncConfig.json). Use a common FPS for each stream type across all cameras. Menu option `0` loads the JSON, writes sync settings and starts secondaries before the primary. Compare the printed sync settings with the requested values. On GMSL2/FAKRA, have the streams ready before starting the separate PWM trigger.

The sample opens every enumerated device before filtering, so isolate the authorized devices or adapt it for serial-targeted opens. GMSL triggering and physical exposure measurement remain separate acceptance steps.

<a id="standalone-sync-headless"></a>

### 无窗口运行与软件触发 / Headless operation and software triggering

固定独立示例的 `./MultiDeviceSync --headless` 仍从标准输入读菜单。新进程直接选 `1` 会跳过载入 JSON 和写入同步模式，打开所有枚举设备，以默认参数和 `OB_FORMAT_ANY` 请求深度、彩色，并按枚举顺序启动。需要明确档位或按主从顺序启动时，使用已核对的 `0` 路线或应用自己的启动流程。两种选项都会为支持的设备启用全局时间戳、设置 heartbeat 并尝试逐台 `timerSyncWithHost()`。新进程直接选 `1` 时 heartbeat 默认关闭。保留这些设置的前后读回，按任务确定是否允许改变状态。[启动菜单](../../upstream/Multi-Device-Synchronization-Example/MultiDeviceSync/MultiDeviceSync.cpp#L85-L119) · [开流前的设备设置](../../upstream/Multi-Device-Synchronization-Example/MultiDeviceSync/MultiDeviceSync.cpp#L349-L415) · [深度和彩色档位选择](../../upstream/Multi-Device-Synchronization-Example/common/PipelineHolder.cpp#L74-L92)

选 `0` 失败后，进程内可能已写入部分设备并保留设备列表。先退出，按序列号核对每台设备实际状态，按任务确认或恢复配置，再用新进程继续。[逐设备配置及失败路径](../../upstream/Multi-Device-Synchronization-Example/MultiDeviceSync/MultiDeviceSync.cpp#L155-L193)

进入无窗口轮询后可记录时间戳，按 Ctrl+C 收尾。GUI 的 `T` 为当前软件触发模式的设备逐台调用 `triggerCapture()`，`S` 是手动对时入口。SSH 下需要软件触发时，可使用可访问的 GUI，或按[软件触发及帧读回流程](#software-trigger-readback)用应用主动请求并保存逐机帧证据。GMSL2/FAKRA 硬件触发由单独触发源控制。[无窗口循环](../../upstream/Multi-Device-Synchronization-Example/MultiDeviceSync/MultiDeviceSync.cpp#L520) · [按键处理](../../upstream/Multi-Device-Synchronization-Example/MultiDeviceSync/MultiDeviceSync.cpp#L211)

The pinned example still needs menu input in headless mode. On a fresh process, option `1` skips loading JSON and writing sync modes, opens all enumerated devices and requests default depth/color profiles without ordering cameras by sync role. Both options enable supported global timestamps, set heartbeat and attempt clock sync. Heartbeat defaults to off when starting directly with `1`. After a partial failure in `0`, reconcile each device's actual settings and start a fresh process. The GUI supplies `T` for software capture and `S` for manual clock sync. For headless software triggering, request captures from your application and verify delivered frames. Ctrl+C stops recording. A separate controller supplies GMSL2/FAKRA hardware pulses.

<a id="sync-model-modes-persistence"></a>

### 多机同步设置与掉电保留 / Synchronization settings and power-cycle persistence

以下条件来自同一固定版本的分型号页。先按实际型号、固件和传输方式读取支持位及现有配置，再选择模式及接线。根 README 将 Gemini 2 系列概括为掉电保留，具体型号按 Gemini2Series 页分为 2/2L 和 215/210。掉电后读回确认，需重配时再写入；对写入 Flash 的型号避免在无需变更时重复写入。[根 README 的版本说明](../../upstream/Multi-Device-Synchronization-Example/README.md#notes)

| 型号 / Model | 接口与分型号页 / Interface and model source | 文档列出的同步模式 / Sync modes | 掉电保留 / Retained |
| --- | --- | --- | --- |
| Gemini 2 / 2L | USB，[Gemini2Series](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini2Series.md#L3) | Primary、Secondary-synced、Software Triggering、Hardware Triggering | 是 / Yes |
| Gemini 215 / 210 | USB，[Gemini2Series](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini2Series.md#L3) | Primary、Secondary-synced | 否 / No |
| Astra 2 | USB 8 针同步口，[Astra2](../../upstream/Multi-Device-Synchronization-Example/docs/Astra2.md#L3) · [Hub 线束](sync-hub.md#sync-hub-wiring) | Primary、Secondary-synced | 是 / Yes |
| Femto Bolt、Mega、Mega I | Bolt USB、Mega USB/Ethernet、Mega I Ethernet，[FemtoSeries](../../upstream/Multi-Device-Synchronization-Example/docs/FemtoSeries.md#L3) | Primary、Secondary。Mega/Mega I 另支持 Software Triggering | 是，写入 Flash / Yes, stored in Flash |
| Gemini 305、305g、309g | [305 和 305g 支持 USB 连接，305g 和 309g 另有 GMSL2/FAKRA 同步路线](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini301Series.md#L6) | 305 为 Primary、Secondary-synced、Software Triggering、Hardware Triggering。305g/309g 型号表列 Secondary-synced、Hardware Triggering。该页的 USB Type-C 同步引脚图对应 305。305g 的 USB 线序及适用模式按本型号资料核对。 | 否 / No |
| Gemini 330 系列 USB 型号、Gemini 335Le | [USB 或 Ethernet 取流，按各型号的同步口接线](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md#L7) | Primary、Secondary-synced、Software Triggering、Hardware Triggering | 否 / No |
| Gemini 335Lg | [GMSL2 取流，独立 8 针同步口接同步盒](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md#L46) | 型号页为此接法列出与 USB 设备相同的同步模式。按目标固件和线束读回支持位。 | 否 / No |
| Gemini 335Lg | [GMSL2 取流，通过 FAKRA 同步](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md#L53) | Secondary-synced、Hardware Triggering，以单独 PWM 触发。 | 否 / No |
| Gemini 435Le | Ethernet，[Gemini435Le](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini435Le.md#L7) · [M8 VSYNC 接线](sync-hub.md#gemini-435le-m8-sync) | Primary、Secondary-synced、Software Triggering、Hardware Triggering | 型号页未说明，按目标读回 / Verify on target |

Select the exact model row before applying settings. Gemini 2 and 2L retain sync settings, while Gemini 215 and 210 require configuration again after power cycling and list only Primary and Secondary-synced. Recheck the actual mode and settings after power cycling.

### 彩色格式与曝光时刻 / Color format and exposure timing

在这个 SDK v2 示例中，若从 USB 配置切换到 GMSL，按设备枚举结果重新选彩色格式。GMSL 彩色不支持 MJPG，可在支持时选择 `OB_FORMAT_YUYV`。同步采集还应核对时间戳相对曝光的参考点。`OB_PROP_INTRA_CAMERA_SYNC_REFERENCE_INT` 可选曝光开始、中间或结束，示例推荐多机采用开始时刻。[彩色格式和曝光参考的上游说明](../../upstream/Multi-Device-Synchronization-Example/README.md#notes)

When moving a color configuration to GMSL, enumerate the device's supported formats and replace MJPG with a supported choice such as YUYV. Compare timestamps using a consistent exposure reference across cameras. [Official format and timing notes](../../upstream/Multi-Device-Synchronization-Example/README.md#notes) · [GMSL trigger application](../../upstream/Multi-Device-Synchronization-Example/README.md#4-run-multidevicesyncgmsltrigger)
