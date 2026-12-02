# SDK 原始流诊断：从设备到应用逐层定位断流、丢帧与延迟

## 适用条件

直接使用 Orbbec SDK v2 的应用（C++/Python 均可）出现以下症状之一：

- 启动时找不到匹配的流档位；
- 开流后没有任何帧，或出几帧后停止；
- 帧率低于配置值、画面卡顿；
- 帧号连续但到达间隔忽大忽小，或端到端延迟逐渐变大；
- 程序异常退出。

本页关注的是 **SDK 原始帧**：只开一路流、不经过 ROS 封装、不做对齐/点云。如果问题只在 ROS 中复现而本页的最小程序正常，应转到 [ROS 数据诊断](ros-data-diagnostics.md)。

Python进程若在附加定时栈转储期间崩溃，先核对[解释器诊断线程与隔离对照](../tasks/python-build.md#定时诊断线程中的解释器崩溃)，不要仅凭故障模块名将其计作SDK故障。

## 分层模型与“第一处异常”

一帧从设备到应用要约依次经过：

| 层 | 这一层做什么 | 主要观测 |
|---|---|---|
| 设备 | 曝光成像、封包、打硬件帧号，按设备时钟打时间戳，经 USB 发送 | 硬件帧号、设备时间戳 |
| 主机控制器与驱动 | xHCI / V4L2 / LibUVC 接收 USB 数据放进内核缓冲 | 内核日志、链路速率、usbfs 缓冲 |
| SDK backend | 从内核取出原始帧，校验长度/格式后交给 pipeline | backend 回调帧率、长度不符日志 |
| SDK pipeline | 帧汇聚、同步、对齐、后处理，按应用取帧节奏排队 | SDK 帧序号、队列满迹象 |
| 应用 | 回调或 `waitForFrames` 循环 | 应用侧帧率、持帧时长 |

排查方法是在同一段时间里同时采各层证据，**从设备往应用找第一个出现异常的层**，再检验后续异常是否由它传播；同时存在多个问题时应分别验证。

## 第 0 步：固定复现配置

记录每路流的类型、分辨率、格式、FPS 以及是否开启同步/汇聚/对齐/点云，之后每次只改一个变量。最小化对照：

- 多设备 → 先只接一台；
- 多路流 → 先只开 Depth；
- 高分辨率 → 降到低分辨率、低 FPS 再跑同一时长；
- 自研程序异常 → 用 OrbbecViewer 或 SDK 自带示例同配置复现。

如果设备已打开但报 `No matched profile found`，先按[开流档位与实收格式](../tasks/stream-configuration.md#stream-profile-vs-output-format)核对明确的开流要求与设备枚举，并验证候选档位的真实输出。 If the SDK rejects a profile before streaming, resolve profile selection on that device before investigating first-frame timing.

## 第 1 步：打开 SDK DEBUG 日志并确认能采集

使用当前版本公开的日志接口，启动前配置到本任务的新目录：

```cpp
ob::Context::setLoggerToConsole(OB_LOG_SEVERITY_DEBUG);
ob::Context::setLoggerToFile(OB_LOG_SEVERITY_DEBUG, "./Log");
```

配置文件模式应使用该发行版交付的完整文件及结构，不把零散XML片段当作可直接替换的配置。先确认实际加载配置和日志文件位置，再检索与当前版本对应的接收、队列与帧率记录。日志关键词、打印周期和编译开关会随版本变化；没有某一行日志不能证明无数据或配置错误。debug日志会增加开销，应与同配置基线比较。

## 第 2 步：帧信息探针（仅 SDK，不经任何封装）

在帧回调中逐帧记录四类量：SDK 帧序号、硬件帧号、设备时间戳、主机收到时间。务必按流各维护一份状态。

```cpp
#include <libobsensor/ObSensor.hpp>
#include <chrono>
#include <cstdio>

void traceFrame(const char *stream, const std::shared_ptr<ob::Frame> &f) {
    if(!f) return;
    auto arrival = std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
    bool hasHw = f->hasMetadata(OB_FRAME_METADATA_TYPE_FRAME_NUMBER);
    long long hw = hasHw ? (long long)f->getMetadataValue(OB_FRAME_METADATA_TYPE_FRAME_NUMBER) : -1;
    std::printf("%s,%llu,%lld,%llu,%llu,%lld\n", stream,
        (unsigned long long)f->getIndex(), hw,
        (unsigned long long)f->getTimeStampUs(),
        (unsigned long long)f->getSystemTimeStampUs(), (long long)arrival);
}
```

列依次为流名、SDK帧号、硬件帧号（-1表示无元数据）、帧时间戳、SDK系统时间戳、应用单调到达时间。多线程写入时由调用者串行化输出；正式性能采样应使用有界日志缓冲，避免逐帧控制台输出改变被测负载。离线按流计算相邻差值，先检查倒退/重置/回绕；不要对unsigned差值直接相减后将下溢当成巨大延迟。

要点：

- `getTimeStampUs()` 是**设备时钟域**的采集时刻（部分设备不支持时退化为主机采样值）；`getSystemTimeStampUs()` 是SDK记录的主机采样时刻，具体采样点以对应版本实现为准。system/global可使用REALTIME或MONOTONIC，必须核对SDK选择，不能默认与system_clock同域。二者不能直接相减得到传输延迟，设备时间戳也不等于“到达时间”。
- 需要跨流或跨设备比较采集时刻时，先检查 `device->isGlobalTimestampSupported()`，支持则 `device->enableGlobalTimestamp(true)` 并使用 `getGlobalTimeStampUs()`；返回 0 表示该帧不可用，要剔除。详见 [timestamp.md](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md)。
- 时间戳代表的曝光阶段随设备而不同（曝光开始/中间/结束），比较不同设备的延迟前先确认口径一致。

Python 侧（pyorbbecsdk）同名接口为 `frame.get_index()`、`frame.get_timestamp_us()`、`frame.get_system_timestamp_us()`、`frame.has_metadata(ob.OBFrameMetadataType.FRAME_NUMBER)`与`frame.get_metadata_value(ob.OBFrameMetadataType.FRAME_NUMBER)`，以所用版本头文件/示例为准。

## 第 3 步：判读

### 帧间隔基准

处理时间或间隔判据先换算成帧间隔：30 FPS ≈ 33.3 ms，15 FPS ≈ 66.7 ms，10 FPS ≈ 100 ms。相邻间隔大于约1.5倍可用作可调的观测阈值；接近2倍只是候选缺帧迹象，还需核对帧号语义、触发、曝光和重同步事件。自动曝光使单次间隔偶然偏长时，要看是否存在持续的规律性跳变，而不是拿单次跳变定性。

### 判读表

| 观察 | 结论方向 | 下一步 |
|---|---|---|
| 硬件帧号跳号，且设备时间戳同步跳约 N 倍间隔 | 候选数据缺失或计数不连续，尚不能区分设备、驱动、SDK或采样程序 | 看内核日志/链路速率，降低配置验证，必要时记录设备侧心跳日志 |
| 硬件帧号连续，设备时间戳间隔稳定，但 “SDK系统采样到应用到达”的同域差值 逐帧增大 | 该观测流未见序号缺口；在时钟同域且SDK采样点明确时考虑SDK→应用积压 | 检查回调耗时、是否长时间持有 frame 对象、应用侧帧率 |
| backend 帧率 ≈ 配置 FPS，SDK 帧序号跳号 | 在backend统计确为同一流同一窗口时，检查pipeline/消费端丢弃 | 检查队列与回调、帧汇聚与同步设置 |
| backend 帧率明显低于配置 FPS | backend观测速率偏低；还需区分采样统计、主机调度与更上游因素 | 链路、带宽、CPU 调度、驱动 |
| 日志反复出现长度/格式不符导致的丢弃 | 帧不完整 | 线缆、带宽、链路稳定性 |
| 硬件帧号连续但到达间隔变大 | 未见该计数器缺口，优先检查延迟/调度；不外推其它流无丢帧 | CPU 负载与线程调度、链路 |

只有设备时间戳、硬件帧号、SDK 序号、应用帧率四者口径一致，才谈得上“确认某层根因”；单一日志关键字只能作为线索。

## 症状分支

### A. 开流后没有帧 / 出几帧就停

1. 通过日志区分三个阶段：下发开流命令、收到第一帧、之后的周期帧率。只有第一阶段记录说明命令已下发但首帧未到；第二阶段出现后没有周期记录说明中途断了。
2. 核对所选分辨率/格式/FPS 是否在设备支持的 profile 列表中（OrbbecViewer 可查看）。
3. 从实际枚举profile中选一个较低带宽的单流配置再做对照；不假设每台设备支持15 FPS。
4. 同时看内核日志是否有 USB disconnect/reset；有则先按 [USB 连接排查](usb-connection.md) 处理断连，同时保留SDK时间线，区分设备/主机复位与物理链路异常。
5. 多设备时改为逐台开流，观察是否只在某一台或某一时刻停。

**独立停流监测**：不要等“下一帧到达”才发现停流，也不要依赖固定延时的重试。在应用内用独立线程或定时器记录每路流最后一次收到帧的**单调时钟**，超过预设的无帧阈值即打印告警（连续流可从3～5个帧间隔开始评估；外触发按预期触发周期另定）并保存当时的日志位置。告警时刻与 SDK 日志、内核日志对齐后，才判断停在哪一层。

能证明恢复的证据：同一配置下按事先约定的时长、循环数与负载复验；报告实际窗口和仍未覆盖的长稳风险。固定的倍数不能替代可靠性验收。

### B. 反复指定某一时刻以后帧率下降

先分清是持续偏低还是骤降。两者都可能涉及配置、带宽、调度、温度或链路，需以同时间窗证据区分。对比“同一程序只改绑定到不同 CPU 的线程布局”或“降低流数量”前后的 backend 帧率与 “SDK系统采样到应用到达”的同域差值，变化明显者才纳入结论。

### C. 延迟大或抖动

- “SDK系统采样到应用到达”的同域差值 只反映从主机收到帧到应用取到帧的耗时，只有确认时钟同域和采样点后才适合辅助判断消费延迟，**不能**当作设备到主机的传输延迟。
- 判断传输段是否抖动，需要支持全局时间戳的设备使用 `system - global`（两者须使用相同已确认的主机时钟；global映射误差也应纳入），并剔除 global 为 0 的帧；否则只能依赖硬件帧号连续加上主机收到间隔的稳定性间接推断。
- 回调里做存盘、网络发送、推理等重活，会让该指标持续增大；把重活移出回调后该指标回落，即为应用侧处理变慢的证据。

### D. 异常退出或崩溃

先区分正常退出、未捕获异常、signal、OOM终止和设备掉线后的错误处理失败。保存目标进程的退出状态、SDK/系统时间线、实际加载库路径与构建版本，不能只凭一条“设备断连”日志断定崩溃根因。

若系统已保存core，先用`coredumpctl info <PID>`核对进程和时间；使用匹配的可执行文件、库及符号离线读取core，取得所有线程调用栈。缺少符号或库版本不一致时保留这一限制。分析前确认core属于本次目标进程；本页不要求修改全局core策略或附加到其他进程。

优先检查栈上的空指针/越界、Frame对象生命周期、异步回调与释放竞争、资源耗尽。错误处理路径需在相同触发条件下复验，正常取流短测不能覆盖退出或异常路径。线程栈和core可能包含运行数据，只保存在用户指定的分析目录。

## 图像数据本身的核对

收到帧后不要把“消息数”或“窗口里有画面”当作正确。独立保存并回读：

- 未压缩视频帧、且行布局明确时，有效字节数应满足 `data_size == height * step`，其中 `step` 为每行字节数（可能因对齐大于 `width * bytes_per_pixel`）；不能仅从width猜测stride；以实际格式的存储定义及帧API核对，用 `getWidth()/getHeight()/getDataSize()/getFormat()` 核对。
- 压缩格式（如 MJPG）的 `data_size` 是压缩后长度，不等于上面公式，需要用独立解码器解码后再核对宽高。
- 抽查保存文件的尺寸、行数、首末行内容与帧号是否一致；只统计回调次数无法发现内容截断。

## 优化类措施的适用条件

[USB 多机开流、URB、USBFS 缓存与丢帧](usb-stream-buffers.md)提供开流错误和逐层丢帧的取证流程，覆盖 C++、Python 和 ROS 2。

- 多 USB 设备、高分辨率、多路流同时出现长度不符丢帧时，可先记录 `cat /sys/module/usbcore/parameters/usbfs_memory_mb` 旧值，再评估调大内核 USB 缓冲（详见 [performance_tuning.md](../../upstream/OrbbecSDK_v2/docs/tutorial/performance_tuning.md)）。调大后无改善则恢复旧值，转查带宽/CPU/驱动。
- Linux 上 LibUVC 与 V4L2 backend 可切换，两者的CPU开销和元数据支持依型号、内核与SDK版本而定。按该版本的公开方法切换，必要时重启目标应用，再对比相同负载；不把一种backend宣称为所有平台更快。
- 改驱动、固件、系统参数只能在已有数据指出该层问题时进行，并保存改前改后的对照。

## 相关公开资料

- [FAQ.md](../../upstream/OrbbecSDK_v2/docs/FAQ.md)
- [performance_tuning.md](../../upstream/OrbbecSDK_v2/docs/tutorial/performance_tuning.md)
- [timestamp.md](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md)
- [安装与环境配置](../../upstream/OrbbecSDK_v2/docs/tutorial/installation_and_development_guide.md)

## 首次能取流、立即重开却无帧

先分清同对象、同一底层句柄、重建对象和新进程；再记录停止调用开始/返回、下次开流调用/返回、首个有效帧的单调时间。应用层`stop()`返回到`start()`的间隔不一定等于后端内部每次停开间隔，扩大首帧timeout也不会改变实际停开时序。日志与设备枚举本身会增加间隔；对照时保留其开关和开销，不将“多加诊断后成功”直接归因某个补丁。

若项目由父进程管理相机采集子进程，先确认上一轮实际退出，再从新进程打开同一设备。保留失败命令、首个打开错误、前一进程退出时间，以及重开的第一份新数据。Ubuntu 24.04、Gemini 335 USB、SDK 2.10.6 的一次受控复现中，首进程仍在输出 RGB-D 时，下一进程连续两次报 `uvc_open failed … Return Code: -6`。等待本项目的首进程完成正常退出后，相同采集命令取得了新的 RGB-D。仅凭这个错误码无法定位其它环境的占用者。

When a supervisor restarts a capture worker, wait for its own previous worker to close the device and exit before launching its replacement. Keep the first open error and check fresh RGB-D from the new worker. A fixed sleep does not establish that the previous owner exited.

排除旧线程/句柄残留、错误缓冲被当有效帧及[已匹配的xHCI问题](usb-connection.md)后，才沿匹配条件检查时序。已有有限验证条件为RK3588、`6.1.0-1025-rockchip`、335Lg FW1.8.10、USB3、MJPG 640×480@30、同fd/MMAP，且各组均使用当时针对该组合的xHCI修正：在`VIDIOC_STREAMOFF`返回至下一次`VIDIOC_STREAMON`调用之间等待约150ms，可作为这一组合的规避参考。它不是所有型号/后端的默认参数，也不是固件根因或长期稳定性结论；Windows DSHOW内部graph变化另按[LeRobot后端条件](../tasks/lerobot.md)处理。

适配客户工程时把确有依据的间隔放在实际停止完成之后、下一次启动之前，并记录实际测得间隔；不能只在程序外层增加sleep。另行保存启动到有效首帧的延迟，二者不能合并为“启动耗时”。所需帧率、次数、窗口和允许丢帧保持原任务要求；即使规避能开流，也须由原消费者重新取得身份匹配、非ERROR、有效的新负载，并完成退出和再次使用。存在持续总线错误或未释放资源时，不用加等待代替其处理。

### Windows原生SDK停开与彩色首帧

一个已知条件是Windows10 build19045、USB、335/335Lg FW1.8.10，C++ SDK2.10.6或Python wrapper2.1.2内嵌SDK2.9.3。立即停开时，335可能缺RGB，335Lg可能晚约5.8秒才收到彩色首帧；其它流仍有数据不代表完整重开成功。这是原生SDK路径，不能直接套用到DirectShow、ROS流服务或Linux内核问题。

| 应用间隔（从stop返回到下一次start） | 条件性参考 |
| --- | --- |
| 335：150ms | 两条原生路线曾在10轮中收齐目标流，可作为该组合的规避输入；不是通用最小阈值 |
| 335Lg：150ms | Python仍出现慢首帧，不能据C++同轮表现宣布完全解决 |
| 335Lg：500ms | 两条路线分别完成首次打开加10次实际重开；增加的0.5秒等待需计入客户启动成本 |

这些等待没有修改SDK/固件，不是正式产品修复。所用首帧观察上限为10秒，齐流后继续采至少3秒；它与固定3秒窗口、10次打开（首次加9次重开）是不同协议。只有成功轮次才有可统计的首帧延迟，缺帧轮次单列，不能被均值或最大值隐藏。当前客户任务仍按其允许的延迟、次数和全部目标流验收；预算不允许这项等待时，保留未满足条件并核对[WMF候选修复](../tasks/windows-wmf-startup.md)，不能默默放宽任务。

另一个Windows11 build26200、335 FW1.8.10批次并不支持“等待越长一定越可靠”的推断：C++ SDK2.10.6的500ms批次仍为10/11，后续150ms批次为11/11；Python wrapper2.1.2/SDK2.9.3在PnP恢复与500ms等待后为11/11，而150ms批次为10/11。批次还继承了环境和设备恢复，不是随机交叉的单变量实验。保留每轮失败及干预顺序；需要设备恢复时使用[单目标PnP流程](usb-connection.md#windows目标设备的pnp软件重启)，不把它悄悄并入“正常重连成功”。这些有限结果不能用来选定跨系统的通用等待值。

## Astra 2 请求 30 FPS 却只有 15 FPS / Astra 2 depth runs at half the requested rate

在同一深度 profile 下，先读回受支持的抗背景干扰开关 `OB_PROP_BRT_BOOL`，同时测量帧号与实际间隔。上游用户发现此前应用启用该开关后，连 Viewer 的深度也只有 15 FPS。若客户允许，记录原值、关掉该属性做同场景对照，再恢复原设置。When investigating this Astra 2 symptom, check the anti-background interference setting across application runs. Compare delivered FPS with the same profile and restore the original setting after the test. [Astra 2 用户实测](https://github.com/orbbec/OrbbecSDK_v2/issues/73) · [公版属性定义](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)
