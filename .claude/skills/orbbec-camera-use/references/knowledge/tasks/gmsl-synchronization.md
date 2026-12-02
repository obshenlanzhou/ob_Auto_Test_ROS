# GMSL 多机同步：主机触发、相机模式与验收

先完成[驱动匹配与部署](gmsl.md)和[逐机独立取流](gmsl-capture.md#gmsl-capture-baseline)，记录载板/解串板、BSP、实际驱动、各相机型号/固件及端口。本文使用[固定 PDF](<https://orbbec-debian-repos-aws.s3.amazonaws.com/product/Orbbec%20GMSL%E7%B3%BB%E5%88%97%E4%BC%A0%E6%84%9F%E5%99%A8%E5%A4%9A%E6%9C%BA%E5%90%8C%E6%AD%A5%E4%BD%BF%E7%94%A8%E8%AF%B4%E6%98%8E%20.pdf>)、版本对应的 SDK/ROS 源码和目标运行证据。

## 先核对资料的适用组合

PDF物理页1题名为“Gemini 305g 多机同步使用说明”，下载名使用GMSL系列；页3明确列出Gemini 335Lg、338Lg、305g和345Lg。它没有独立文档修订号，使用原PDF SHA区分版本。其AGX Orin示例为驱动1.2.16、固件1.0.70、LI-JAG-ADP-GMSL2-8CH；页2写SDK 2.8.6及以上，页10另有2×335Lg与2×305g的ROS示例。固件链接指向305资料，不能把1.0.70当成四个型号共同的最低固件，也不能用文档的“可混用”文字替代目标组合验证。

[旧驱动仓库教程](../../upstream/MIPI_Camera_Platform_Driver/tools/multi-devices-sync/ReadMe.md)使用SDK 2.4.3时期的示例；[当前固定SDK教程](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/README.md)仍有不同模式/频率说明。先固定实际软件和固件，不将它们拼成一个“通用默认配置”。

## 同步源在主机，不要求有一台相机作Primary

PDF页1–2的链路是：主机触发源 → 解串器 → GMSL同轴链路的GPIO映射 → 相机串行器MFP6 → ASIC → 图像传感器。所示相机都可配置为从机；主机是同步源。这与相机Primary通过8针同步线带动其他相机的路线不同，不能把两个触发源同时启用。

### 多机同步主程序与独立 PWM 触发程序 / Acquisition and separate GMSL trigger application

在独立 SDK v2 多机同步示例中，主程序 `MultiDeviceSync` 配置设备并采集。GMSL 硬触发另需 `MultiDeviceSyncGmslTrigger` 提供 PWM；只启动主程序时，硬触发链路仍缺信号源。触发程序本身不采集或预览图像。 / The standalone example uses MultiDeviceSync for acquisition and MultiDeviceSyncGmslTrigger for GMSL PWM. [两个程序 / Program overview](../../upstream/Multi-Device-Synchronization-Example/README.md#program-overview) · [触发源职责 / Trigger-only role](../../upstream/Multi-Device-Synchronization-Example/README.md#notes)

MFP6的O方向是串行器输出到ASIC，脉冲高有效、宽度至少1ms。它不是主机GPIO编号，也不是任意解串器的同号引脚。参考板网络见[硬件连接](gmsl-hardware.md)，不同板卡的PWM/TSC/GPIO及设备树映射须分别核对。

页2的MFP8行名称为`RESTART`，功能描述却重复了`SYNC_OUT`，与MFP9行及[335Lg设计指南](gmsl-hardware.md)中的复位/电源定义不一致；MFP7的PPS功能与“模块电源复位”用途栏也不一致。保留这些冲突，不据此切换复位、PPS或电源引脚。页4/7的VSYNC_IN电气截图需连同当前相机/载板资料使用，不能把1.8–5V的表述直接当作任意SoC引脚耐压。

<a id="相机模式与主机触发参数是不同配置"></a>

## 主机触发与相机支持的模式和频率 / GMSL host trigger modes and rate limits

| 模式 | 当前固定[SDK枚举定义](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h) | 结果检查 |
| --- | --- | --- |
| `SECONDARY_SYNCED` | 启流后会采集；收到外部触发后调整采集时刻；触发停止后仍可继续采集 | 有帧不证明触发源已生效，必须核对时间与物理信号 |
| `HARDWARE_TRIGGERING` | 等待外部触发，每次采集`framesPerTrigger`帧 | 触发前等待图像可以是预期状态；触发后检查新增帧数和间隔 |
| `SECONDARY` | 是另一个枚举值；旧教程使用该名称 | 不静默替换成`SECONDARY_SYNCED`，先查目标设备的支持位图和实际模式 |

按序列号逐机读取`getSupportedMultiDeviceSyncModeBitmap`对应支持位图，保存原同步配置，设置并读回。RGB、深度和参与任务的IR流使用实际共同profile；查询支持性后再确定帧率。延迟字段`depthDelayUs`、`colorDelayUs`、`trigger2ImageDelayUs`、`triggerOutDelayUs`使用微秒，逐型号核对是否有效；`framesPerTrigger`在软/硬触发模式下才有相应意义。 [各相机同步字段 / Per-camera configuration fields](../../upstream/Multi-Device-Synchronization-Example/README.md#configuration-file-structure)

分析采集结果时，`--threshold` 以微秒计，默认 5000。该值判定匹配组内的时间戳极差。 [分析选项 / Timestamp analysis options](../../upstream/Multi-Device-Synchronization-Example/README.md#6-sync-accuracy-analysis-python)

SDK硬触发枚举说明要求**实际触发频率×每次触发帧数低于流profile帧率**，型号还可有额外限制。PDF页7–8的硬触发表需要保留原条件：60fps行写0–30Hz，30fps行也写0–30Hz；10fps行同时写间隔≥133.4ms和频率0–10Hz，二者不能直接互换。当前SDK/旧驱动教程另有“30fps最多15次触发”的说明，与PDF的30fps行不同。不能直接选较大值或修改原合同凑通过；按目标型号/固件的明确条件安排边界验证，未确认时报告缺项。

PDF页4另给`SECONDARY_SYNCED`的30fps示例约29.892Hz至30Hz，明确排除30Hz。这个窄范围不能替换成硬触发表的0–30Hz。

## `/dev/camsync` 的数值、偏移和控制归属

当前[独立触发示例](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync_gmsltrigger/README.md)以及ROS示例使用`3000`表示名义30fps触发设置。固定的[JetPack 6.2 / 驱动1.2.16补丁](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.2/agx_orin_devkit_6.2_v1.2.16.patch)在`obc_cam_sync.c`中定义`FPS_SCALE=100`，其write路径接收100–12000，即名义1–120fps。**这是该驱动输入范围，不是相机支持1–120fps的保证。**其他驱动版本须查对应实现，不能只按变量名推断Hz或µs。

该补丁的计算式还包含周期偏移：输入3000时，GPIO/PWM路径加入100µs偏移，TSC路径加入50µs偏移。因此原始设置值除以100是名义频率，不证明输出恰好为30Hz。用对应驱动日志、信号测量与实际图像数据核对，不把编码值直接填入相机profile的`fps`。

这份`camsync`实现成功的read/write返回0，同时通过缓冲区回传参数；不能把它套成普通流文件的EOF语义，也不能直接要求返回值等于结构体字节数。源程序打印的mode/fps只是回读信息，仍要核对期望值和实际信号。

在已核对该 ABI 的用户程序中，向同一拥有者持有的描述符传入可写的四字节结构，`mode` 为偏移 0 的 `uint8_t`，`fps` 为偏移 2 的 `uint16_t`。比较实际读回的 `mode` 和 `fps`。Python 的 `os.read(fd, 4)` 会按返回长度生成字节串，因此此 ABI 下读回会得到空串。使用已核对的 C/C++ 接口或可接收调用方缓冲区的绑定。

由一个明确归属的进程控制这一路主机触发。不要同时运行ROS的触发控制与独立SDK触发程序。该补丁的release会调用`cam_sync_stop`，关闭一个控制句柄可能影响共享触发源；只停止本任务拥有的控制进程。PDF中的`chmod 777 /dev/camsync`是原示例，不作为本仓库默认步骤：检查节点及现有权限，按目标系统的设备组/udev或受控运行权限提供必要访问，不放开给所有进程。

停止时由所有者关闭描述符，并允许流水线中已触发的帧排空。该补丁关闭描述符后仍保留上次的参数，后续读回的 `1,1000` 等值可来自此前配置。硬触发验收用停止后的新帧计数；需要确认物理脉冲停止时取独立测量。保留持有该描述符的进程身份和窗口。

## C++ SDK 路线

按使用的 SDK 或独立示例版本核对实际程序名，确认主程序和硬触发源的职责。

使用当前SDK中的[多机例程](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/README.md)与[独立触发例程源码](../../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync_gmsltrigger/ob_multi_devices_sync_gmsltrigger.cpp)，构建按[SDK工程说明](../../upstream/OrbbecSDK_v2/docs/tutorial/building_orbbec_sdk.md)完成。PDF中的旧独立分支和`MultiDeviceSync`/`MultiDeviceSyncGmslTrigger`二进制名称不作为当前安装目录的默认值。

1. 在独立工作目录准备当前版本的`MultiDeviceSyncConfig.json`，填实际序列号、已确认的模式、共同profile和延迟/每触发帧数；该例程从工作目录读取配置。
2. 先配置并启动所有相机数据流。所有相机由主机触发时，`primary_devices is empty`不自动表示故障；检查实际配置与链路。硬触发模式尚未发脉冲时的等待状态也不当作断线。
3. 再运行本次唯一的主机触发控制程序。菜单0设置编码频率，菜单1启动；以实际参数回读、信号和新增帧确认，不只看`start pwm source TriggerSync`文字。该C++示例即使启动调用失败也会打印这段文字，错误信息必须一并检查。
4. 按约定窗口保存每机每流负载、计数、时间戳域和配对数据；结束时菜单2停止、菜单3退出并关闭控制句柄，再完成采集进程收尾。核对触发确已停止，按任务要求恢复原配置。

<a id="gmsl-hardware-trigger-windows"></a>

### 硬触发开关前后观察窗口 / Check GMSL hardware-trigger frames and trigger stop

硬触发验收至少保留三个观察窗口。先在所有流就绪且无触发时记录新增帧，再记录主机触发开启后每台相机的 RGB 和深度，最后关闭 `/dev/camsync` 控制句柄并给队列排空时间，检查停止窗口的新帧。硬触发和 `SECONDARY_SYNCED` 使用各自的验收条件。`SECONDARY_SYNCED` 停止触发后仍可能继续出帧，统计时单独记录锁定过渡和每机每流的实际帧间隔。

For gated hardware triggering, retain windows before starting pulses, during delivery, and after stopping and draining in-flight frames. Record the trigger configuration and the actual cadence of every requested stream. For `SECONDARY_SYNCED`, stream continuity by itself provides no evidence of pulse delivery. Keep each camera's device timestamp domain distinct when estimating a cadence or comparing clocks.

<a id="gmsl-orin-fg12-trigger-case"></a>

### AGX Orin 与 FG12 双机现场结果 / Observed dual-camera trigger behavior

已验组合为 FG12-16CH、L4T 36.4.3、5.15.148-tegra、驱动 1.2.16、C++ SDK 2.10.6 和两台固件 1.6.00 的 335Lg。两台都在不同的解串器上，采用同一组 640×480 RGB/Y16、30 fps profile。逐机读回模式和 `framesPerTrigger=1`。

| 用法 | 实机读回与负载 | 下次怎样验 |
| --- | --- | --- |
| `HARDWARE_TRIGGERING` | 主机写入并读回 `mode=1,fps=1000`。开启前无新帧。开启后 4 秒窗口两台各收到 40 张 RGB、40 张深度，各流相邻设备时间戳增量中位数为 100,050 µs。关触发后先排空，之后无新帧。 | 分开统计排空与停止窗口，核对每路实际到达帧及触发节拍。 |
| `SECONDARY_SYNCED` | 写入并读回 `mode=1,fps=3000`。深度建立节拍比 RGB 慢。第一轮固定 700 ms 等待后仍有深度缺口。第二轮等到稳定窗口，两机每路 4 秒各有 120 帧，相邻设备时间戳增量中位数为 33,384 µs，停触发后仍有帧。 | 逐路判定进入稳态，再开始计量窗口。把建链缺帧和时间戳异常保留在过渡记录中。 |
| `SOFTWARE_TRIGGERING` | `triggerCapture()` 首次请求在两台均无有效帧。复测将首次请求单列为预热，之后每台 6 次独立请求均各新增 1 帧 RGB 和 1 帧深度。 | 只有任务允许预热时才单列预热。要求首个业务触发出帧时，首请求缺帧仍需作为失败处理。 |

观察值来自逐台逐流设备时间戳和帧负载。脉冲电气形状、跨机曝光偏差、长时稳定性和其他载板／固件组合需要各自的证据。每轮停流后已将两台相机恢复到原同步配置并逐机读回。

同一载板和双机在 L4T 39.2.0、`6.8.12-1021-tegra` 和驱动 1.2.21 上重启后，以 SDK 2.10.6 验证 `HARDWARE_TRIGGERING`。唯一的主机控制进程写入并读回 `mode=1,fps=1000`，各流相邻设备时间戳增量中位数为 100,052 µs，约 4 秒内每路有 40–41 张有效帧。开启前和关停排空后各路无新帧，结束后读回原相机配置。部署使用[本地候选流程](gmsl-deployment.md#local-candidate)。

## ROS 2 路线

当前固定的[两机launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/gmsl_multi_camera_sync/multi_gmsl_camera_synced.launch.py)使用`gemini_330_series.launch.py`，示例端口为`gmsl2-1`和`gmsl2-3`、`device_num=2`。两台都为`secondary_synced`，仅camera_01设置`enable_gmsl_trigger=true`与`gmsl_trigger_fps=3000`；先启动camera_02，再在2秒后启动camera_01。它是控制主机触发的相机节点，不表示该相机必须设置为Primary。

复制为当前工程的可维护launch后，逐机替换真实端口/序列号、型号launch、camera_name及参数文件。不同型号按各自入口配置，不能把PDF旧截图中的`gemini_330_gmsl.launch.py`、`gmsl_camera`目录或四机端口原样套到当前版本。保留每台独立GroupAction；仅让本次唯一触发控制节点最后启动。固定2秒只是示例定时，不能替代其他相机配置/流初始化就绪的证据。

启动后用各自命名空间的 `get_device_info` 核对序列号，检查实际同步模式、流 profile 和触发所有者。固定版本的 `get_device_config` 会尝试读取当前相机同步模式，但读设备失败时可以返回缓存配置。结合当前启动读回和实际帧区分。若参数文件内设置了同名参数，查当前 launch 的合并顺序并核对节点有效值。

<a id="gmsl-trigger-launch-readiness"></a>

### 校验触发归属与接收端就绪 / Check trigger ownership and receiver readiness

使用[只读检查工具](../../runtime/gmsl_trigger_plan.py)核对同一触发组的启动计划。把实际 launch 的命名空间、相机序列号、主机触发标记和预期发布的话题填入清单。主机触发组填写 `source=host`，且恰好一个节点启用主机触发。外部触发组填写 `source=external`，同组 ROS 节点均关闭主机触发。

```json
{
  "source": "host",
  "mode": "HARDWARE_TRIGGERING",
  "cameras": [
    {"namespace": "/front", "serial": "OWNER_SERIAL", "enable_gmsl_trigger": true,
     "topics": ["/front/color/image_raw", "/front/depth/image_raw"]},
    {"namespace": "/side", "serial": "RECEIVER_SERIAL", "enable_gmsl_trigger": false,
     "topics": ["/side/color/image_raw", "/side/depth/image_raw"]}
  ]
}
```

```bash
python3 runtime/gmsl_trigger_plan.py --plan trigger-plan.json
# Start the receiver nodes, then run the following in the same ROS environment and domain.
python3 runtime/gmsl_trigger_plan.py --plan trigger-plan.json --wait-receivers --timeout 25
```

第二条命令核对接收节点的序列号、同步模式和主题发布状态，并等待 `get_streams_enable` 返回成功且数据为真。服务初次出现时可能已经可以读取序列号和同步模式，但流仍在初始化。工具只查当前计划与接收节点，启动触发端前还须核对同一路 `/dev/camsync` 的实际控制者和外部触发状态。等待期间的无帧符合 `HARDWARE_TRIGGERING` 的预期。收到 `receivers_ready` 后再启动主机触发者，按[观察窗口](#gmsl-hardware-trigger-windows)验收实际负载。

Validate the launch plan before enabling a trigger. The live readiness check waits for the expected receiver serial, synchronization mode, topic publishers and a successful enabled-stream response. An enabled pipeline can wait for its first hardware pulse. Verify the actual trigger owner and payload after activation.

在已验 FG12-16CH 组合上，Humble wrapper 2.10.7 的接收节点先完成启动并读回 `HARDWARE_TRIGGERING`。在接收主题已出现的情况下，触发前相机没有新帧。唯一触发节点启动后，驱动日志记录写入和回读 `mode=1,fps=1000`，两台各有 RGB、深度及对应的 CameraInfo。关闭触发节点并排空后，尚在运行的接收节点无新帧。结束后恢复并读回两台相机的完整原同步配置。

[节点参数实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)把正整数`gmsl_trigger_fps`传入`uint16_t`形参，再写`/dev/camsync`；不能依赖这个转换来做合法范围校验。[驱动节点](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp)在识别为GMSL并完成初始化后调用它。当前调用路径没有将写入/回读参数作完整相等比较，外层也不据返回码给出独立触发验收；启动日志或launch存活不证明触发源有效。

### 重复启停与首个异常 / Repeated startup and first-fault evidence

复测启动竞态时，可在启动接收端前人为加入不同延迟，每轮仍以实际就绪状态放行触发端。分别验证触发前的等待、每路首帧、固定窗口内的逐路有效帧数、排空后停帧和触发句柄释放。FG12-16CH 双机在上述 ROS 2 组合中运行了 20 轮，启动延迟覆盖 0–4 秒。20 轮四路均收到首帧，19 轮通过全部门槛。第 19 轮接收端 RGB 在随后的 2 秒内收到 8 张有效帧，门槛为 10 张。该轮触发前的 VI 超时和设备信息读重试也出现在通过轮次，现有记录只定位到该订阅端的短窗帧数偏低。

长跑开始前固定每机每流的 profile、记录时长和异常判据。发现首个异常时保存该窗口的主机单调时间、设备时间戳、帧索引、负载格式与大小以及同期 SDK、ROS 和内核日志。分别记录连续到达间隔超限、重复、倒退和序号跳变。间隔超限需要结合帧序号与设备时间戳复核。SDK 直采和 ROS 订阅经过的路径不同，分别记录各自的运行条件与结果。

同一 FG12-16CH 双机组合以 `STANDALONE` 模式跑了 1800 秒 SDK 直采。逐帧 CSV 复算表明四路各有 53,939 张有效新帧，平均约 29.97 fps，最长主机到达间隔为 34.959 ms，窗口内无重复、序号跳变、时间戳倒退或无效负载。启停复测使用 ROS 2 与主机硬触发，长跑使用 SDK 直采与相机自由运行。

## 输出与失败判断

### 复查 GMSL 触发日志 / Review GMSL trigger logs

对同一采集窗口，分别记录主机 PWM 启停日志及错误、`/dev/camsync` 参数回读、各序列号及流实际收到的新帧。已配置的名义频率和启动文字只提供控制路径信息。若需验证脉冲到达或曝光时刻，分别使用有明确测点的电气记录或与目标曝光阶段相关的独立观测。保留无帧、重复帧和不能唯一配对的记录。

For the same capture window, compare host PWM start/stop messages and errors, `/dev/camsync` readback, and acquired frames per serial number and stream. The nominal frequency and startup text describe host control. Use a trace at a documented probe point to verify pulse arrival, and independent evidence tied to the chosen exposure phase to verify exposure timing. Keep missing, duplicate, and ambiguous records. [Trigger log and frame association](synchronization-measurement.md#log-evidence-layers).

输出端口/型号/固件表、相机同步配置前后值、触发控制进程与实际参数、逐机逐流窗口速率/计数、丢失和配对统计，并保留未通过项。`ros2 topic hz`只表示该订阅端观察到的速率，还须按[流证据合同](stream-evidence.md)验证真实数据和窗口。未达到预先约定的帧率/时长/丢失条件时保持失败，不以非零帧率通过。

PDF页1的“1ms”是文档在其条件下的说明；页11的ROS截图又出现约4.56ms的时间戳差。截图没有给出可复核的曝光测量合同，二者都不是本仓库或当前设备的同步验收结果。时间戳域与配对先核对，物理曝光另按[多机指南](multi-camera.md)测量；单机D2C与跨机空间标定继续分别验收。

无帧、频率偏低或触发未生效时，先核实际绑定、模式读回、相机流是否就绪、控制者归属、节点权限和编码单位，再查当前驱动/固件的边界。电气定义冲突、驱动不匹配或缺少同步指标时保留阻塞；不盲写GPIO寄存器、不停止其他任务、不靠反复重启掩盖配置差异。
