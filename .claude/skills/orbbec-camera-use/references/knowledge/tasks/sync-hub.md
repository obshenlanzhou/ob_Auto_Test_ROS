# 多相机同步集线器：型号、拓扑、线缆与读回

先确认相机型号/接口、Hub硬件版本、线缆料号和所需同步模式。本文依据本地[Multi-Camera Sync Hub Dev/Pro Datasheet v1.0](<https://d1cd332k3pgc17.cloudfront.net/wp-content/uploads/2023/08/ORBBEC_Datasheet_Multi-Camera-Sync-Hub-2.pdf>)：下载文件名含`Sync-Hub-2`，但物理页1的封面及各页页眉均为**Dev/Pro v1.0**。不能把文件名当作另一款Hub的适用性证明，也不从系列名称推断所有后续型号/接口都兼容。

下列页码均为PDF物理页。表格、连接器观察方向与线缆必须同时看原图；仅有文字层不够。本文没有实测Hub、电平、接线或曝光时序。

<a id="sync-hub-wiring"></a>

## 选择拓扑和线缆

| 条件 | 固定手册中的说明 | 使用时核对 |
| --- | --- | --- |
| Dev | 页2–4：Star与Daisy Chain为专用版本，1个Primary、最多4个Secondary；菊花链仅列在Dev | 确认实物版本，不能只改变软件就当作改变内部接线 |
| Pro | 页2–3：Star，1个Primary及最多8个Secondary，RJ45/CAT5或更高等级线缆 | 区分Primary In、各Secondary与Hub to Hub端口 |
| Pro连接相机 | 页6：GH1.25 8针转RJ45配Femto Mega系列；SH1.0 8针转RJ45配Gemini 2/330系列、Astra 2 | 间距1.25mm与1.0mm不同；系列表不能证明M8、Type-C或其他连接器可直接替换 |
| Dev连接相机 | 页6：GH1.25-8P至SH1.0-8P，以及GH1.25-8P至GH1.25-8P，分别对应上面两组 | 读清线缆两端类型及实际相机同步口，不按线色猜接口 |
| Hub扩展 | 页7：Pro使用T568B直连线；Dev扩展线有交叉端，接后级Primary In，另一端接前级最后一个Secondary | Dev扩展线与相机线不是同一针序；此页扩展表也不能代替页6的相机转接表 |

Pro的RJ45用于本手册的同步链路。相机Ethernet/PoE数据链路另按对应相机说明连接；接口外形相同不表示信号相同。Hub端口容量也不等于主机USB/网络能承载所有相机的目标流，吞吐按[多机合同](multi-camera.md)独立验证。

## 相机侧与RJ45侧针序

以下对应关系来自物理页6的两张表。左列号码指该页的**相机8针同步接口**，右列指**RJ45母座**，不是同一组物理编号；观察方向以该页照片标出的Pin1/Pin8为准。

| 信号 | 相机8针 | RJ45母座 | 含义（页5） |
| --- | --- | --- | --- |
| SYNC_VCC | 1 | 4 | 同步I/O电平信号 |
| GPIO_OUT | 2 | 5 | IR曝光同步输出，可用于外部补光；不等同于VSYNC触发 |
| VSYNC_OUT | 3 | 2 | 给后续设备的触发输出 |
| TIMER_SYNC_OUT | 4 | 1 | 给后续设备的硬件时间戳复位输出 |
| RESET_IN | 5 | 7 | 相机硬复位输入 |
| VSYNC_IN | 6 | 6 | 来自前级的采集触发输入 |
| TIMER_SYNC_IN | 7 | 3 | 来自前级的硬件时间戳复位输入 |
| GND | 8 | 8 | 地 |

TIMER_SYNC的时间戳复位与VSYNC的曝光/采集触发是不同信号。不能用时间戳变为接近零替代同步曝光证据，也不能把RESET_IN当作只读检测。

页5写I/O默认1.8V，在Hub接入5V供电后可选择3.3V或5V。页8给Dev的外部供电入口：USB Type-C 5V或独立DC 5V、XH2.54mm两针端子。**I/O电平选择、Hub供电、相机主供电分别核对**；按相机同步口允许电平设置，不因Hub有5V档就推断相机可承受5V。页8的Reset In会触发所连相机的电源复位，使用前确认影响范围和本次任务要求。

<a id="gemini-330-usb-star-wiring"></a>

## Gemini 330 USB 星型接线与 IO 电压 / Gemini 330 USB star wiring and I/O voltage

这里的 USB 机型是 Gemini 335、336、335L、336L。使用原厂 Dev Star 或 Pro 时，主相机的 SH1.0 8 针同步口接 `Primary In`，从机分别接 `Secondary Cam 1`、`Cam 2` 等口。Dev Star 使用 GH1.25 8 针至 SH1.0 8 针的相机线，Pro 使用 SH1.0 8 针转 RJ45 适配线和 T568B 直通线。每台相机的 USB-C 另接 USB 3.0 主机或供电充足的 USB 3.0 Hub。同步盒的 5 V 电源接 `5 V IN`。 [Hub 面板原图](../../upstream/manuals/manual-f475b572a761fbd6/page-0003.md) · [配套线束](../../upstream/manuals/manual-f475b572a761fbd6/page-0006.md)

双机短线首次验证可从 **1.8 V** 默认档开始。要改用 **3.3 V**，确认 Hub 使用 5 V 电源，线束将 Hub 所选电平引到每台相机同步口的 `Pin 1 (SYNC_VCC)`。断电后按实际 Hub 的丝印拨档。相机电气表将 `VSYNC_OUT` 和 `VSYNC_IN` 的电平定义为随 Pin 1 的 VCC。 [Gemini 330 USB V1.8 电气表](../../upstream/manuals/manual-727c833f226d1449/page-0046.md) · [相机针脚朝向](../../upstream/manuals/manual-727c833f226d1449/page-0047.md) · [Hub 的 SYNC_VCC](../../upstream/manuals/manual-f475b572a761fbd6/page-0005.md)

For the listed USB cameras, wire the primary to `Primary In` and each receiver to a numbered `Secondary Cam` port. Start a short two-camera setup at the default 1.8 V. For the optional 3.3 V logic setting, verify the powered hub and the harness deliver the selected level to pin 1 of every camera.

<a id="gmsl-aux-sync-voltage"></a>

## Gemini 335Lg/338Lg 的 AUX 同步电压 / AUX sync voltage on Gemini 335Lg/338Lg

335Lg 或 338Lg 通过 USB 取流时，8 针 AUX 仍按该型号的资料核对。GMSL V1.2 手册的同步正文描述外部 `VSYNC_IN` 为 3.3 V CMOS，下一页针脚表将 `Pin 1 VCC` 默认值列为 1.8 V，并列出外供 3.3 V 或 5 V 时可调整 I/O 电平。将触发脉冲幅值和 Pin 1 实际供电分别核对，用实际 AUX 线束映射和两端电平决定拨档。 [外部触发说明，物理页 39](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0039.md) · [AUX 针脚表，物理页 40](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0040.md)

<a id="identify-primary-in-camera"></a>

## 找到接在 Primary In 的相机序列号 / Identify the camera wired to Primary In

先从 Hub 的 `Primary In` 顺着同步线找到那台相机，用机身 SN 与 Viewer 的设备列表对应。标签看不清时，可在 Viewer 里逐台打开预览，用手遮一下这台相机的彩色镜头，找到画面随之变化的序列号。结束预览后再运行同步程序。USB 口号、设备列表位置和当前软件模式都无法读出同步线接在哪个 Hub 端口。

如果线束难以追踪，可以用单发深度帧确认。先保存组内相机的原同步配置，并读该**实际连接方式**下的 SDK 同步模式支持位。一次只选一个候选作触发源，设 `SOFTWARE_TRIGGERING` 并开启 `Trigger Out`；其他相机设 `HARDWARE_TRIGGERING`、关闭输出、每触发一帧。接收端先开同一深度 profile，等流就绪后从候选相机发几次间隔足够的单触发。分别记录静默窗口和每次触发各台新增的有效深度帧。能重复带动整个接收组的唯一候选可作为本接线的主机。仅候选自己出帧时，继续查其他候选或实际接线。遇到零个或多个候选满足条件时，沿线核对端口和 Hub 拓扑。结束后读回原配置，再按已确认的序列号配置连续同步。 [USB 单发流程与模式](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md)

Match the physical camera to its serial before configuring continuous sync. With an unreadable label, identify it in a live preview. If the wiring is inaccessible, probe one supported trigger source at a time and verify that one pulse produces one valid depth frame on each armed receiver, with quiet windows around the test. Save and restore the camera settings.

### 自动识别 / Run the primary identification tool

[主机识别工具](../../examples/reused/usb-sync-primary/main.cpp)适用于已确认接线与电平、组内相机独占、共享一个 Y16 深度 profile 的 USB 星形连接。编译用目标工程选定的 [SDK 开发安装](environment.md#sdk-source-selection)。`list` 读设备列表，`probe` 临时修改明确指定的相机同步配置，并在切换候选和退出前读回恢复结果。

Python 或 ROS 2 工程可先释放相机，使用同一工具识别接线，再把得到的序列号用于原工程的同步配置。

```bash
cmake -S examples/reused/usb-sync-primary -B /tmp/orbbec-usb-sync-primary \
  -DOrbbecSDK_DIR=/path/to/directory-containing-OrbbecSDKConfig.cmake
cmake --build /tmp/orbbec-usb-sync-primary
/tmp/orbbec-usb-sync-primary/usb_sync_primary list
/tmp/orbbec-usb-sync-primary/usb_sync_primary probe \
  --camera SERIAL_A --camera SERIAL_B 2>primary-evidence.log
```

工具接收至少两台相机，每台加一个 `--camera`。默认尝试组内每台，已知候选时可重复传 `--candidate SERIAL` 缩小范围。默认 640×480、30 fps，可用 `--profile WIDTH HEIGHT FPS` 指定组内相机共同支持的 Y16 配置。结果 `identified` 的 `primary` 字段给出唯一通过的序列号。出现 `no_primary` 时核对候选范围和布线，出现 `inconclusive` 时先看日志中的候选、触发窗口及恢复读回。前后静默和逐次响应按深度检查。部分 USB 机型的彩色流可持续出帧，连续 RGB-D 另跑。

同一 1.8 V 星形 Hub 上，两台 USB Gemini 335 和两台 USB 335Lg 用 C++ SDK 2.10.6 自动扫描四个候选。唯一匹配的 335Lg 连续 5 次单发都使四台各出一张有效深度帧。其余三台单发仅各自出帧。选用同一接线中的两台和三台子组再跑，均唯一识别到同一台主机。每组测试均读回确认恢复原配置。

<a id="usb-star-trigger-validation"></a>

## USB 星型硬触发验收与断线复查 / Verify USB star trigger delivery and recovery

从机在 `SECONDARY_SYNCED` 下启流后会自行出帧，收到触发才调整采集时刻，停触发后仍可能出帧。因此即使三台都有画面、时间戳接近或 RGB-D 已配对，也要独立检查同步器是否真的把触发送到每台。做布线或故障对照时保持 USB 数据线和同步线接好，只切换唯一触发源的输出；先核对每个型号、接线电平和 SDK 支持位。 [SDK 同步模式定义](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h) · [Gemini 330 官方示例](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini330Series.md)

On a Gemini 330-series USB star hub, a `SECONDARY_SYNCED` receiver can deliver depth images before the primary starts or after trigger pulses stop. Verify pulse delivery with an armed receiver and a single source, comparing the quiet interval and the response to each pulse. Reserve the continuous RGB-D run for payload and throughput checks.

1. 确认 `Primary In` 对应的序列号，保存组内各机的完整同步配置和实际 profile。诊断用源机支持的 `SOFTWARE_TRIGGERING` 和从机支持的 `HARDWARE_TRIGGERING`，各设每触发一帧。星型从机关闭 `Trigger Out`，保留一个触发源。先逐台启动接收端，核对实际流已打开，再启动源机；硬触发从机就绪时可以没有首帧，不能把收到首帧当作放行源机的前提。
2. 逐机记录开流后的静默窗口、每次单独发出的触发窗口、最后一次触发后的排空和静默窗口。用同样的若干次单发做对照。关闭源机 `Trigger Out` 时确认源机自己收到有效深度、从机在相应窗口内没有新增深度。重新开流并启用源机输出后，每个触发窗口都应出现每台的新增深度帧。采集前固定计划的触发数，为每次请求保留唯一编号。验收比对计划与日志，少跑、漏记、重复记录或窗口重叠时保留失败或证据不足状态，再逐机检查相应窗口内的有效帧。记录缺帧、重复、无触发出帧和源机失败。源机本地响应和从机传递分别判定。若源机缺深度、从机却随输出开关而响应，记录从机的对照结果并保留源机取流失败。若全组都无响应，先核对源机是否真的发出了触发。窗口之间留足时间，避免晚到帧被误算给下一次触发。彩色流可能有独立行为，若任务要求 RGB 也随触发，单独验证 RGB。
3. C++ 或 Python 用对应设备的 `triggerCapture()` 或 `trigger_capture()`；ROS 2 按序列号绑定独立命名空间，设置 `sync_mode`、`trigger_out_enabled`、`frames_per_trigger`，关闭源机的 `software_trigger_enabled` 周期触发，再调用源机的 `send_software_trigger`，传 `data: true`。先核对已安装 wrapper 的实际参数与服务名。例如源机命名空间为 `camera_primary` 时，可用 `ros2 service call /camera_primary/send_software_trigger std_srvs/srv/SetBool "{data: true}"` 单发。订阅端同时保留各机彩色和深度的原始话题及各自 QoS；查看驱动的流启动结果和配置读回。服务返回成功也要对照新增帧，`data: false` 的成功响应可以用作不发触发的负对照。 [SDK 配置与调用](multi-camera.md#software-trigger-readback) · [ROS 2 触发与诊断工具](ros-tools.md)

### 连续取流、多机配对和重连 / Continuous capture, pairing and recovery

1. 正式连续采集按目标型号所支持的 `PRIMARY` 与 `SECONDARY_SYNCED` 配置，接收端先启动，输出端最后启动；把开始对齐的过渡段和稳态分别记录。独立统计每机每流的有效负载、吞吐、时间戳配对缺失，以及接收端延迟。测延迟要确认时间戳含义与时钟可比性，不能把主机接收时间差当成曝光相位。需要电气边沿或曝光时差时，使用相应的独立物理测量。 [逐机吞吐与 ROS 配置](multi-camera.md) · [时间戳与物理测量](synchronization-measurement.md) · [USB 缓冲和 URB](../troubleshooting/usb-stream-buffers.md)
2. ROS 2 服务、驱动和订阅端分别取证。同周期触发时保留每次调用和各机各流的新增帧；连续采集时保留同一窗口的记录。支持 `frame_timestamp_csv_file` 的 wrapper 可为每台用独立文件记录 SDK 回调和 ROS 发布前的行。用同一时间域中的 `header.stamp` 与相应 CSV 的时间戳做一对一核对。从机在发布前已有帧而订阅端没收到时，继续检查发布、DDS、QoS 和消费线程。如需对照可靠性，保持队列深度和历史策略，匹配发布端及订阅端的可靠性，并重新统计匹配率与延迟；某路连驱动的 SDK 回调都没有帧时，比较同序列号的 SDK 直接取流和驱动的设置/聚合路径。如果从机已经确认能跟触发，但 ROS 2 源机的深度回调缺帧，在释放源机的 ROS 节点后，可以让独立 SDK 程序独占该序列号，同时保留 ROS 2 从机，再分别验证源机深度与各从机的响应。该组合只验证实际使用的取流路径。不要从服务成功、订阅端计数或配对余量直接归因于 USB 丢帧。 [发布与订阅取证步骤](../troubleshooting/ros-data-diagnostics.md)
3. 验收驱动 RGB-D FrameSet 时，每台的 FrameSet 记录应能关联实际收到的 RGB 和深度帧，核对帧编号或已确认的时间戳身份，并统计未关联、重复和缺流项。只有 CSV 行或时间戳最近邻时，仍需补齐相应的关联证据；最近邻可供候选配对统计。 [关联与时间域](synchronization-measurement.md#log-evidence-layers)
4. 从机重启、USB 拔插或重新枚举后，按原序列号确认同一台设备及所需流；核对同步模式、输出使能和 profile，重新做适用的触发窗口检查。有画面只说明恢复了取流，尤其 `SECONDARY_SYNCED` 仍可能在无信号时出帧。停止本次流，读回恢复原配置。 [USB 热插拔与原订阅者验证](hotplug-recovery.md)

For a gated USB check, compare quiet, pulse and drain windows with the source’s trigger output disabled and enabled. Count new depth frames per serial and check color independently. After a reconnect, verify identity, settings, payload and pulse delivery again. Keep ROS timestamp pairing, subscriber latency and physical exposure measurements as separate checks.

<a id="延迟数值的适用范围"></a>

## 同步盒曝光错开延迟与脉宽 / Sync Hub exposure delay and pulse width

物理页4的最小延迟表用于同向/重叠视场的投射干扰安排，并要求结合曝光设置：Femto Bolt/Mega为160 µs，Gemini 2/330系列为0 µs，Astra 2为4000 µs。它不是所有相机的触发脉宽、最高触发频率或同步误差保证。表内0也不证明两台实际曝光完全同时。

For overlapping fields of view, the Sync Hub table gives a 160 µs inter-camera delay for Femto Bolt/Mega. The Femto example describes 125 µs optical pulses in its NFOV binning example and adds 35 µs of margin to stagger exposures. Use the applicable model and exposure mode when checking interference. [Sync Hub table, physical page 4](../../upstream/manuals/manual-f475b572a761fbd6/page-0004.md) · [Femto exposure example](../../upstream/Multi-Device-Synchronization-Example/docs/FemtoSeries.md#61-laser-interference)

Star可同时向Secondary分发触发，但重叠视场是否需要逐机错开仍取决于型号/曝光；Daisy Chain的前后级关系按原图核对。保存每台实际模式、曝光、输入/输出延迟与时间戳域，物理曝光同步使用[多机指南](multi-camera.md)中的独立测量方法。

## 软件配置使用匹配版本的例程

PDF页8–10是旧版`MultiDeviceSync`、`OBDeviceSyncConfig`与`irTriggerSignalInDelay`等示例。当前固定SDK的[多机说明](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/README.md)和[配置文件](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/MultiDeviceSyncConfig.json)使用`OBMultiDeviceSyncConfig`、`OB_MULTI_DEVICE_SYNC_MODE_*`及`depthDelayUs`、`colorDelayUs`、`trigger2ImageDelayUs`等字段。以实际安装版本的[结构定义](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)和例程为准，不把旧JSON字段直接拼进新版配置。

[物理页8的原文与截图](../../upstream/manuals/manual-f475b572a761fbd6/page-0008.md)还存在内部差异：左侧写`OB_SYNC_MODE_MCU_PRIMARY`，右侧截图写`OB_SYNC_MODE_PRIMARY_MCU_TRIGGER`；配置步骤要求输入`0`，紧随其后的控制台示例却显示`input: 1`。衍生文字保留两处原文并标注差异。使用实际版本的菜单、模式定义与配置结果读回作判断，不能混合这些旧名称或按截图输入值替代步骤。截图中的序列号只是原手册样例。

页9的`enableMultiDeviceSync(3600000)`说明将周期写成秒；当前固定[Context.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Context.hpp)把旧名称映射到`enableDeviceClockSync`，参数明确为毫秒。因此在该版本中3600000表示1小时，不是3600000秒；这仍是设备时钟同步，不能证明物理曝光同步。

按实际序列号配置并逐机读回，先让Secondary就绪，再启动Primary。PDF中固定等待5秒只是旧示例，不能代替就绪检查。该PDF还说明其配置会写设备Flash、部分设备随后重启；对当前型号先核对持久性和重启要求，不把重复写配置作为持续保活操作。

页9–10的IP地址及Viewer截图属于旧网口示例，不能当作当前设备默认地址。按[网络连接](network-camera.md)识别设备并核对实际地址；修改IP后需到新地址重新确认身份，旧地址断开或一次命令报错均不能单独证明修改成功或失败。

## 交付与异常证据

保留Hub/线缆标识、实际端口拓扑、各相机模式与读回、原配置、首帧/持续数据和曝光同步测量。只有枚举、模式读回或图像文件生成时，任务仍未完成同步验收。

无帧或同步偏差时，依次核对已选择的硬件版本、Primary/Secondary绑定、线缆两端与针序、电平/供电、相机模式和启动就绪状态，再分析帧率/时钟。发现适用型号或电气条件缺失时保留缺项，不按邻近型号试接。恢复仅限本次已修改且确认归属的配置；连接和数据验证按[多机指南](multi-camera.md)分别记录。

<a id="gemini-435le-m8-sync"></a>

## Gemini 435Le Ethernet 与 M8 VSYNC 接线 / Gemini 435Le M8 sync wiring

每台相机先按[网口流程](network-camera.md)验证身份和数据流，按 [435Le 型号页](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini435Le.md#L13)的原针序图确认电源线上的 M8 同步线。相机主从星形接线时，Primary 的 Pin 4（VSYNC OUT）分接到各 Secondary 的 Pin 3（VSYNC IN），各机的 Pin 5（SIGNAL GND）互连。按 435Le 的图和目标线束确认方向、针位和实际电平。型号页的接线条目标出 3.3–24 V，外接脉冲示例另列 3.3 V CMOS、100 µs 正脉冲及与相机标称帧周期相符的节拍。外部发生器按该说明核对目标输入，再逐机读回支持位和模式，分别验证触发、有效帧和曝光同步。 [435Le 接口及外部脉冲条件](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini435Le.md#L16) · [同步模式](multi-camera.md#sync-model-modes-persistence)

Verify Ethernet capture separately from the M8 sync wiring. Follow the 435Le pinout for Primary pin 4 to each Secondary pin 3 and a common signal ground on pin 5. Verify the harness, output level and supported input before using an external generator. The source gives a 3.3 V CMOS, 100 µs positive-pulse example at the nominal camera cadence.

<a id="sync-network-control"></a>

## 网口先能开流，再检查触发 / Establish Ethernet streaming before testing the trigger

Femto Mega 经 PoE 交换机出现在 Viewer 下拉框、打开时报 `getDevice`，或 Viewer 能打开但独立同步程序报 `VendorTCPClient write data failed` 时，先按[网口连接流程](network-camera.md)分别打开每个当前地址，核对序列号并读取实际需要的流，再把这些序列号写入从当前工作目录读取的同步配置。第一起案例在配置相机并调大缓冲与队列后能双机出流，无法单独归因；随后几百帧停写的原因仍待确认。第二起案例的日志显示创建控制通道失败，尚无法从该运行判断曝光是否同步。Check the sample branch as well. The legacy main branch targets Femto Mega with SDK v1. The pinned v2 example matches serials from the working directory's `MultiDeviceSyncConfig.json`. Verify control and payload per camera, then evaluate trigger timing across cameras. [打开设备失败](https://github.com/orbbec/Multi-Device-Synchronization-Example/issues/1) · [控制通道失败](https://github.com/orbbec/Multi-Device-Synchronization-Example/issues/2) · [当前示例及配置](../../upstream/Multi-Device-Synchronization-Example/README.md)

#1 的后续回测还报告：调整相机网络配置、增大缓存后，两台都能取流；把工作移入异步线程后，报告者观察到的延时改善，但仍在保存约 200–300 帧后停写，且报告每 11–14 帧出现损坏。复现时在收到每个设备的帧后、配对前检查大小、格式和可解码性，再把同一帧号对应到配对结果及磁盘文件。这样能判断坏数据最早出现在哪一层，再决定检查网络接收、配对还是写盘。 / If two Femto Mega cameras stream but saving stalls, trace the same frame ID from receive to pair to file. In this report asynchronous processing improved perceived latency; corruption and the save stall remained unresolved. [现场回测](https://github.com/orbbec/Multi-Device-Synchronization-Example/issues/1)

Gemini 336 接 Sync Hub Pro、另一台是 USB Type-C Gemini 305 时，先按 **305 USB** 的接线章节选线束。该章节说明 A8/B8、默认 1.8 V、定制线束及 SoC/MCU 星形触发，并建议联系 FAE 确认线束。公开提问中没有经确认的 Hub Pro 转 305 成品线型号或端到端接线方案。For a mixed 336 and USB 305 setup, obtain the documented harness pin mapping and compatible signal levels for both ends before connecting; the example's generic 8-pin diagram does not identify that adapter. [305 USB 型号专章](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini301Series.md) · [混合机型接线问题](https://github.com/orbbec/Multi-Device-Synchronization-Example/issues/3)

<a id="sync-example-clock"></a>

### 迁移旧版同步示例时核对校时和丢帧口径 / Migrating an older sync example

旧程序使用过 `enableDeviceClockSync(0)` 后等待一秒；当前固定例程对实际选入采集的每台设备执行 `timerSyncWithHost()` 并分别处理失败，然后启动从机。若某台失败，保留其身份、错误和各流实际时间域，别把这一台的异常平均进整组误差。For a capture that stops writing after a few hundred frames, count frames received per device and stream before counting frames paired or written. The sample's unmatched CSV includes captured frames without a partner; inspect that count separately from sequence gaps and writer backpressure. A change in the example's pairing window or queue size is not a hardware sync tolerance. [校时调用变更](https://github.com/orbbec/Multi-Device-Synchronization-Example/commit/7d844d77850b0517c03b1d3682c096ed2a648899) · [旧例程采集与配对改动](https://github.com/orbbec/Multi-Device-Synchronization-Example/commit/9b53deee23d1b3cbad3bc09dafedd1fae25d8108) · [当前 CSV 字段与分析](multi-camera.md)


<a id="legacy-two-net-cameras"></a>

### 两台 Femto Mega 却在第三次连接时报错 / Legacy sample opens more devices than are connected

旧 SDK v1 示例的 Linux 网口路径在**写同步配置和开始采集两个函数中**都无条件打开八个示例 IP/端口，然后才按 SN 使用配置。仅修改 JSON 或将前两个地址改对，程序仍会请求第三个目标。#2 的日志显示前两台打开成功，之后在 `createNetDevice` 失败；记录没有给出下一台的完整目标，因此仍须对照客户修改后的地址列表。修复路径是让两个函数共用工位真实的 IP/端口列表，逐个打开后核对 SN，只启动列入本次任务的设备。固定两台的 v1 工位还须把 `CURRENT_DEVICE_COUNT` 从 8 改为 2，且仅允许这两台进入启动列表。聚合线程用该数量选择参考队列、等待各机帧并判断何时渲染和入队；保留 8 会等待没有生产者的队列。若迁移至 SDK v2，可以复用 v2-main 示例的网络枚举与选机。先确认两台都能连续出流，再检查主从触发。旧样例的端口序列也应按实际设备核对。源码回放确认只提供两个可用端点时两个函数都会继续请求第三个；八个示例端点均可用时走完八次。The Linux network branch in the v1 sample has two independent hard-coded endpoint lists. Use the same two real endpoints in both paths and set `CURRENT_DEVICE_COUNT` to 2 for this fixed pair. The frame aggregator otherwise waits for queues without producers. Verify serials, per-camera payloads and finally sync. [问题日志](https://github.com/orbbec/Multi-Device-Synchronization-Example/issues/2) · [固定 v1 示例](https://github.com/orbbec/Multi-Device-Synchronization-Example/blob/4ac304ca677edd78f24bad7f603d9467c0ff782b/MultiDeviceSync.cpp) · [v2 示例](../../upstream/Multi-Device-Synchronization-Example/MultiDeviceSync/MultiDeviceSync.cpp)
