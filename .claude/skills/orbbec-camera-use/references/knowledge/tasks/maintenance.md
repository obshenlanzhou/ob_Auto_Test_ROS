# 固件、标定和扩展维护

这些是公开 SDK 中的设备能力，按明确的目标设备与操作请求使用；普通枚举/取流不隐含授权重置、擦除或升级。

批量升级另见 [SDK工具指南](sdk-tools.md)：官方工具遍历全部连接设备，退出0与逐台重启后的固件/负载验收分开，不能把它用于只请求更新一台相机的共享环境。

只需查询当前固件时，按[读取设备身份与版本 / Read the installed camera firmware version](parameters.md#read-device-firmware-version)取得读数。

<a id="firmware-package-preflight"></a>

## 只读检查固件包的型号、版本与来源 / Check firmware package identity and compatibility before an update

发布记录、包内型号及目标设备身份仍须一致。准备脱机升级时另外获取并核对该型号的正式固件文件，保存来源、版本与哈希；本仓库的资料快照不包含这些固件载荷。 先比较发布方提供的校验值与实际包字节，再核对设备型号、当前及目标版本和特定功能的 SDK 条件。文件台账缺少身份或适用范围时保留未知项。预检的输出是可核对的升级计划。

Compare the delivered package bytes with the publisher’s checksum. Match the model and intended version to the recorded device identity and check the applicable SDK conditions in the release notes. A package check can be completed from files before any device operation.

<a id="固件预设与恢复"></a>

<a id="firmware-upgrade-prerequisites-and-model-specific-recovery"></a>

## 固件升级前的条件与型号恢复流程 / Firmware upgrade prerequisites and model-specific recovery

从 [Device.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h) 和 [固件工具指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/firmware_update_tool.md)进入。升级前固定型号、序列号、当前固件/SDK、适用的正式固件文件及哈希、供电和恢复条件，停止占用目标设备的流。使用官方升级样例/工具，完整保存进度、升级状态和最终错误；文件传输完成不等于固件启动成功。

Before upgrading, record the camera model and serial, current firmware and SDK, verified firmware package and checksum, and stable power. Stop the target streams. Find the official recovery procedure for that exact model and interface before proceeding. If it is unavailable, leave the device as-is and identify the missing procedure.

Gemini330 USB V1.6[物理56页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0056.md)明确要求升级时关闭所有流、保持供电/连接稳定并说明完成后重启；“任意working mode/preset”不能解释成可带流更新。[物理63页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0063.md)另要求固件匹配具体module SKU/revision。其简述的断开重插再更新保留在该手册范围内，不替代下文各型号/接口的正式Recovery步骤。

升级/重启后重新按设备身份打开，读回版本、核对原配置、合法 profile、真实负载及正常释放。失败时按该型号正式恢复流程处理，不在未知状态循环写入其他型号文件。可选深度预设更新与固件主镜像升级分开，更新后重新列举预设名称和版本。

对 Python 项目，维护者在[固件接口答复](https://github.com/orbbec/pyorbbecsdk/issues/106)中指向 v2-main 的示例及其机型支持清单。固定版本的 Python [升级示例](../../upstream/pyorbbecsdk/examples/beginner/09_device_firmware_update.py)调用 `update_firmware(path, callback, async_update=False)`。示例接受可读文件而不验证其内容确实属于目标型号，结束提示也不代替重启后版本读回。实际应用按序列号固定目标，确认固件发布说明与适用范围；保存完整callback状态及异常，不能以百分比100或“completed”打印单独判定通过。未取得该型号正式恢复步骤时，不实施升级，也不据其他型号经验编造恢复操作。

`RESTORE_FACTORY_SETTINGS`、`BOOT_INTO_RECOVERY_MODE`、repower/reboot 等属性先检查该设备权限与具体含义。执行前保存可恢复的用户设置；单凭属性设置成功不能证明恢复出厂或重启完成。没有匹配固件/恢复输入时记为具名输入缺口，而不隐藏这个功能。

型号专用流程见 [Astra Mini Pro／S Pro 协议迁移](#astra-mini-openni-to-uvc)、[Gemini 435Le 分阶段升级](#gemini-435le-staged-firmware)、[Femto Mega I 网络 Recovery](#femto-mega-i-network-recovery)和 [Femto Mega 的硬件批次限制](firmware-release-notes.md#femto-mega-nano-compatibility)。

### 在客户程序中处理升级状态

C的`ob_device_update_firmware`显式接收`async`，C++的`updateFirmware`与Python的`update_firmware`默认异步；不能把函数返回当作写入结束。Python升级示例显式选用同步模式，也仍须处理回调状态和调用异常。固定[状态枚举](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)与[Python枚举绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp)如下；状态值不是进度排序，不按数值大小推断执行阶段。

| C/C++状态 | Python `OBUpgradeState`成员 | 对当前任务的含义 |
| --- | --- | --- |
| `STAT_VERIFY_IMAGE` / `STAT_START` / `STAT_IN_PROGRESS` | `VERIFY_IMAGE` / `START` / `IN_PROGRESS` | 尚在校验或更新，不能结束任务 |
| `STAT_VERIFY_SUCCESS` / `STAT_FILE_TRANSFER` | `VERIFY_SUCCESS` / `FILE_TRANSFER` | 镜像校验或文件传输阶段，不代表新固件已运行 |
| `STAT_DONE` | `DONE` | 更新步骤完成，继续按型号流程重启并验证目标版本与数据 |
| `STAT_DONE_WITH_DUPLICATES` | `DONE_WITH_DUPLICATES` | 更新完成但有重复文件被忽略；仍须核对请求集合和最终状态，不表示所有输入文件分别生效 |
| `STAT_DONE_REBOOT_AND_REUPDATE` | `DONE_REBOOT_AND_REUPDATE` | 尚需重启与第二次更新，不能作为整个升级任务成功 |
| `ERR_*`（固定枚举为负值） | 对应的`ERR_*` | 保存具体错误、消息和阶段，按匹配的恢复流程处理 |

记录每次回调的状态、消息和百分比，错误发生后不能被下一条普通进度覆盖；只有百分比100、同步调用返回或没有异常都不独立构成最终成功。尚无终态/发生超时时保留“完成状态未知”，不要假设超时已经取消写入、立即释放仍在使用的对象或开始下一次更新。

固定[Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)把固件与预设回调保存在同一Device成员中，并明确每设备同时只能进行一个固件/预设更新。异步调用期间保留设备、回调及其引用的数据，等操作与回调结束后再释放。Python绑定在调用SDK期间释放GIL、回调时重新取得GIL；这不是更新队列的互斥机制。异步启动本身仍可能抛错，启动之后的状态还需由回调收集；应用回调内的记录/界面异常在应用边界处理，不依赖外层一次`try/except`兜住所有线程上的回调。

C++ SDK 的单设备固件升级入口是 `device_firmware_update`。[示例的上游合入记录](https://github.com/orbbec/OrbbecSDK_v2/pull/16)给出了该例程的来源。[固定版本的使用说明](../../upstream/OrbbecSDK_v2/examples/2.device.firmware_update/README.md)提供`-s`选择序列号；未指定且有多设备时拒绝升级。其[实现](../../upstream/OrbbecSDK_v2/examples/2.device.firmware_update/device_firmware_update.cpp)处理要求再次更新的状态，在重连后按原SN取得设备并进行第二次更新；最终发出重启后退出，没有最终版本或负载读回。它初始化时还会打开全部可访问设备，`-s`并不保证只访问目标设备。客户已有设备管理和采集程序时，复用其指定设备及生命周期控制，补齐状态与读回，不把交互式示例或遍历所有设备的工具直接嵌进业务流程。

升级完成后的证据至少包括：同一目标设备的实际固件版本及该型号要求的组件版本、原请求的流组合和实际profile、连续的新帧及正确负载、必要配置恢复和正常退出。如果客户工程原本消费RGB/深度，两路都应恢复并进入原消费者；重新枚举成功或只有一路数据不够。持续时间、帧率和允许误差沿用该客户任务的要求，不用一次首帧代替。330在Recovery后的第二次更新按本页末节处理，不能从状态枚举推导其他型号的恢复载荷。

### 升级前后的任务对照

为判断升级是否改善客户遇到的问题，保留升级前的失败记录，升级后先重跑同一工程入口、实际SDK/wrapper、profile、停启顺序和观察窗口。把主采集、同对象停开、新进程启动分别记录；ROS同节点流服务切换也单列，不能代替整节点重启。每轮保存实际固件读回、各流首末帧时间/数量/最大间隔、原始负载样本、错误所处阶段和退出状态，沿用客户要求判断结果。程序运行时长包含启动开销，不直接当作各流有效采集时长。

ROS任务还需固定RMW、QoS、用户身份和DDS配置。若要调整SHM或更换RMW，在同一固件下另开一组对照，再按[大消息传输流程](../troubleshooting/ros-data-diagnostics.md#大消息的fast-dds进程配置)检查真实图像与点云；固件更新和DDS调整同时发生时，只能记录组合结果。版本升级成功、默认DDS下仅收到少量消息、调整DDS后连续传输和停流队列错误仍存在，可以同时成立，分别报告。只有经过原任务相同条件的复查，才能说明该范围内是否改善；短测未复现不关闭历史长期掉线问题。

## Gemini 305/305g的版本选择与更新入口

具体功能和行为变更补充见[固件变更记录](firmware-release-notes.md)：305/305g的1.1.20条目跨页延续，单项功能的SDK要求与整体SDK列分别读取；同步模式设置时机等约束也随固件记录核对。

[305官方发布记录](../../upstream/official-guides/gemini305-maintenance/pages/firmware_releases.md)将固件1.1.20与SDK 2.10.6、1.0.70与SDK 2.8.6关联，两行均列305和305g；1.0.30/SDK 2.7.2仅列305。这是新功能完整覆盖的推荐SDK条件，不是所有旧功能的硬性拒绝规则。与三个入口README的声明差异见[版本对照](../product-compatibility.md)；先明确需要的功能及实际SDK，再选择匹配型号的发布物，不把“较新”当作唯一判据。

该305发布页的更新说明直接链接到本地已保存的[330更新教程](../../upstream/official-guides/gemini330-maintenance/pages/update_firmware.md)，可据此定位Viewer在线/离线更新流程。在305工位使用该教程时，按[固件包预检](#firmware-package-preflight)核对实际交付物的目标型号。

330教程中的USB Recovery识别图与ISP再次更新要求仍保留其明确产品范围。305侧Bootloader识别、Le网络故障恢复及Lg载板链路恢复尚不能由一个跨页链接证明；下面按型号保留已经明确的更新、重启和重试条件，具体未确认部分继续作为执行输入缺口。

### 按型号区分更新、重启与故障恢复

以下四行于2026-11-12在固定PDF原页核对（对应页文本已保存并与原页渲染对照；不代表整本逐页校核）。表内“恢复”是该页描述的动作范围，不表示已经确认所有Bootloader状态、网络地址或载板恢复命令。客户语言不改变适用型号和版本；不同语言版本还可能有内容差异，应保留各自页码。

| 型号与原文 | 已明确的条件 | 仍需确认的边界 |
| --- | --- | --- |
| Gemini 305：[英文V1.0物理38页](../../upstream/manuals/manual-a202253914350914/page-0038.md)、[中文V1.1物理37页](../../upstream/manuals/manual-717d9fe5680c2b8b/page-0037.md) | 已核原页：无需进入特定模式；更新时关闭数据流、保持供电与线缆稳定，支持升级/降级；完成后自动重启/枚举，也可重插USB或经SDK复位/Viewer重启。失败后断开并重插线缆，再烧录同一产品；再次烧录失败手册声明产品可能损坏。 | 英文V1.0的详细更新教程仍为TBC（在线/本地经Viewer更新），入口沿用已确认的正式更新入口；305专用Bootloader识别、ISP二次更新规则与固件镜像导出备份仍无已核原文。 |
| Gemini 305g：[英文V1.0物理45页](../../upstream/manuals/manual-d5fe33370f40678e/page-0045.md)、[中文V1.0物理39页](../../upstream/manuals/manual-546c7a68a0d7e1f0/page-0039.md) | 已核原页：无需进入特定模式；关闭数据流更新，支持升级/降级，过程勿断电；完成后自动重启/枚举，可重插 USB/GMSL2 线缆或经SDK复位/Viewer重启。失败后断开重插并再次烧录，失败再烧录可能损坏。 | 重插方式列举不证明各接口的Bootloader刷写能力；不能套用330 USB识别值或ISP流程。英文版正文本次未逐页复核，结论以已核中文页为准。 |
| Gemini 335Lg/338Lg：[GMSL英文V1.2物理52页](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0052.md) | 已核原页：经USB或GMSL更新，先确认拨码位置；USB更高效，不限固件版本升降级；关闭全部流并保持连接，GMSL更新后无需重载驱动；完成后自动重启或重插线缆。失败后断开重插并再次烧录，失败再烧录可能损坏。 | 拨码方向按具体硬件图确认；正常更新说明不构成所有载板、BSP或失联状态的修复命令。不能把主机驱动重装当相机固件更新的默认步骤。 |
| Gemini 335Le/338Le：[Ethernet英文V1.0物理48页](../../upstream/manuals/manual-249eed01c07b40c3/page-0048.md) | 已核原页：任意工作模式/预设下可经Viewer在线或本地更新，可升级/降级；关闭全部流，保持供电和线缆稳定，完成后自动重启或重插线缆。失败后断开重插并再次烧录，失败再烧录可能损坏。 | 此页没有给出网络Recovery地址、独立恢复协议或USB识别规则；PoE供电和单纯链路断开有不同效果，先确认实际供电拓扑。 |


先确定目标处于可正常识别/更新、完成后待重启，还是已失联/Bootloader状态，再选择对应步骤。对仍可正常识别的设备使用匹配型号的正式载荷和已明确的更新路径；对无法确认身份或恢复入口的设备，保留具体状态与缺失输入，不循环尝试其他型号载荷。手册中“升级/降级”不免除SKU、硬件revision、固件组件与软件兼容性核对。

305/305g中文章节标题含“恢复和固件备份”，正文只说明稳定供电、重连和再次更新，没有给出完整固件镜像导出流程。保存配置、下载过的正式载荷及版本记录，与从设备读出可重刷备份是不同交付物；不能仅凭标题声称已能备份固件。固件完成后仍按本页前述步骤恢复客户原配置和全部数据消费者。

### 固件CLI的路径与帮助退出码

先核对实际发行包中的可执行文件位置。在Linux当前目录调用程序需要`./ob_device_firmware_update`或完整路径，不能因教程使用裸命令就假定包目录已进入PATH。固定SDK的[参数解析源码](../../upstream/OrbbecSDK_v2/examples/2.device.firmware_update/device_firmware_update.cpp)中，`--help`打印帮助后返回false，未知参数打印`Invalid argument`后也返回false；`main`对两者均返回`-1`。因此不能只用相同非零退出码区分帮助显示与参数错误，更不能把它当成固件更新失败。实际发行物须核对其版本/哈希及stdout、stderr；此处为源码核对，未运行CLI。

脚本明确区分帮助探测、参数校验、设备枚举和真正更新。固定实现不带参数会进入设备上下文/枚举路径，不能拿裸调用当成纯安装检查。执行更新时记录精确目标身份、匹配镜像、升级终态、重启与重新枚举后的固件版本及功能读回；成功输出或进程退出码不能替代这些结果。不要为了识别工具而试写固件，也不将这个示例的退出码规则套到其它固件工具。

<a id="astra-mini-openni-to-uvc"></a>

## Astra Mini Pro／S Pro 从 OpenNI 迁移到 UVC / Migrate Astra Mini Pro or S Pro to UVC

先核对完整型号、现有 OpenNI 固件和目标协议。型号发布页将 `2.0.03` 列为首个 UVC 版本，最低 SDK 为 v2.5.5。Astra Mini Pro 用 `AstraMiniPro_V2.0.03.bin`，Astra Mini S Pro 用 `AstraMiniSPro_V2.0.03.bin`。两页分别提供型号镜像，以及 `DepthFirmwareUpgradeTool` 的 Linux x64、Linux ARM64 和 Windows x64 归档。解包后把目标镜像以原文件名放入 `OBFirmware/`。工具按文件名识别镜像。只连接本次目标设备，Bootloader 恢复时目录内必须只有该型号的一个镜像。[Mini Pro 发布页](../../upstream/github-history/OrbbecFirmware/releases/Astra-Mini-Pro.md) · [Mini S Pro 发布页](../../upstream/github-history/OrbbecFirmware/releases/Astra-Mini-S-Pro.md) · [官方工具手册 §2](https://github.com/orbbec/OrbbecFirmware/releases/download/Astra-Mini-Pro/OpenNI-to-UVC.Firmware.Upgrade.Tool.User.Guide.pdf#page=1)

- Ubuntu 18.04 或以上按 CPU 架构选工具，在解包目录运行 `./DepthFirmwareUpgradeTool`。如不能打开设备，先核对设备枚举与 [Orbbec udev 规则](https://github.com/orbbec/OrbbecSDK_v2/tree/main/scripts/env_setup)。手册 §2.2.3 另列 Bootloader 下的管理员重试。写入成功后按该节断电并重新连接 USB，使新固件加载。
- Windows 10 x64 先在设备管理器检查 `ORBBEC Depth Sensor` 和旧 OpenNI 驱动，再运行 `DepthFirmwareUpgradeTool.exe`。写入完成后，按手册只对目标设备卸载原 OpenNI 驱动并扫描硬件改动，确认 UVC 设备重新出现。
- Write with stable USB and power. After migration, reopen the same camera with the matching SDK v2, read back `2.0.03`, and verify valid frames. Keep the original model-specific image name and never use a sibling model's image for Bootloader recovery.

<a id="gemini-435le-staged-firmware"></a>

## Gemini 435Le 早期固件分阶段升级 / Stage an early Gemini 435Le firmware upgrade

先读当前固件并核对对应的发行记录。官方手册的过渡版本写为 `V1.3.02`，发布页的配套历史归档写为 `Gemini435Le_Firmware_v1.3.2.zip`。需要执行该过渡时，先按手册写入 ASIC 的 `MB2407_V1.3.02_20250624115642_a6e8bae_release.img` 后重启，再写入 CV 协处理器的 `MX6800_G435Le_Release_4.4.71.bin` 并再次重启。最后核对固件版本和目标流。已经运行手册所列 `V1.3.02` 或更高版本时，按目标发行行选合并后的单文件；后续发布行的 OTA 文件按该行工具和最低 SDK 条件选用。[435Le 发行与工具](../../upstream/github-history/OrbbecFirmware/releases/Gemin435Le-Firmware.md) · [官方手册物理 1–3 页](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_Firmware_Upgrade_Guide.pdf#page=1)

The bridge release requires an ASIC update and reboot, then a CV co-processor update and second reboot. Cameras already on `V1.3.02` or later use the single-file route for the selected release.

<a id="femto-mega-i-network-recovery"></a>

## Femto Mega I 网络 Recovery / Update the Femto Mega I over Ethernet recovery

手册准备节列 x64 Windows 或 Ubuntu、Orbbec Viewer v2.3.5 或以上。步骤中的 Windows 示例另写 `V1.10.11-main`，当前型号发布页将更新工具指向 SDK v2.8.7。按目标固件的发布行选配套工具，保留明示的最低 SDK、工具发行和手册示例版本。[Mega I 固定发布记录](../../upstream/github-history/OrbbecFirmware/releases/Femto-Mega-I-Firmware.md) · [官方 14 页手册](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-I-Firmware/Femto.Mega.I.firmware.upgrade.use.help.pdf#page=1)

1. 用 PoE 交换机为设备供电并连接主机，或用匹配的 DC 适配器供电后经网线直连。优先在独立网段把主机接口配置成同网段的空闲地址，例如 `192.168.1.20/24`。进入 Recovery 后设备地址为手册所列 `192.168.1.10`。
2. 在 Viewer 中核对序列号、关闭全部流并令目标设备进入 Recovery。通过上述地址重新连到目标后，再选择该发行行的 Mega I 固件执行更新。
3. 更新完成后按工具提示重启。重新连接同一台设备，读回固件、按需要恢复网络设置并采集真实帧。失联时先分开检查设备供电、网口所在网段、Recovery 地址和设备身份，再决定后续操作。

The Mega I manual documents Ethernet recovery at `192.168.1.10` on x64 Windows or Ubuntu. Stop all streams, reconnect in recovery before flashing, then reboot and verify the firmware and data streams.

## 可选深度预设更新

输入是与设备/固件匹配的正式预设文件集合，不能把普通配置JSON重命名为bin。[Gemini 330预设更新指南](../../upstream/official-guides/gemini330-maintenance/pages/optional_depth_preset_update.md)要求固件至少1.4.60、SDK至少2.3.x；同一设备最多存放3个可选预设，每次更新覆盖之前的可选预设集合，重复项只应用一份。这些条件不能推广给其他系列。

下载时按官方发布表的**具体包、型号、固件、SDK 和深度分辨率**选行。例如，`G33X_Close_Range_High_Accuracy_v0.0.6` 适用于 Gemini 330/335/336，要求固件 ≥ 1.5.55、SDK ≥ 2.4.8，支持 1280×800、1280×720、640×400、424×266。`G336X_AMR_Default_v0.0.5` 适用于 Gemini 336/336L，要求固件 ≥ 1.4.60、SDK ≥ 2.3.5，推荐 1280×800、640×400、424×266。取对应行的下载文件，解压并核对包名，然后用选定的深度配置取帧。[Orbbec 官方预设发布表 / Depth Preset Release](https://doc.orbbec.com/documentation/Orbbec%20Gemini%20330%20Series%20Documentation/Depth%20Preset%20Release%20%28Gemini%20330%20Series%29)

先用 `get_available_preset_list()`逐项记录名称和 `get_depth_work_mode_version(index)`，再记录当前 `get_current_preset_name()`和 `get_current_preset_depth_work_mode_version()`；保存原始可重新安装的预设文件，不能假设能从设备导出可还原的bin。版本字符串为空时保留为空；公开绑定说明它可能表示设备不支持带版本的工作模式，不补写版本号。

调用 `update_optional_depth_presets(paths, callback)`；固定 [Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)将数量转成uint8。1–255只是API数量编码边界，不能当作设备容量；Gemini 330同时应用上述最多3个的产品限制，示例允许输入10条也不改变此限制。逐项检查文件可读和路径字节长度。C/C++使用 [Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)声明的 `OB_PATH_MAX`二维路径数组或字节块列表；按当前头文件约束布局与长度，不复制未经核对的数组尺寸。单设备固件/预设更新必须串行，更新中保留device及callback生命周期。

[Python预设示例](../../upstream/pyorbbecsdk/examples/advanced/19_device_optional_depth_presets_update.py)的 `print_preset`只打印设备名称，并未读取更新后的预设；应用应重新查询完整列表、名称与工作模式版本，核对新增/重复忽略情况。选定目标预设后重查实际profile并获取真实深度，验证原设置恢复；只有文件传输或无异常返回，尚不足以证明目标预设可用。是否重启按该更新包的正式要求决定。

## 标定与原始属性数据

读取工厂内外参不等于重新标定。官方 on-chip 校准/健康检查按当前设备支持性、场景要求和SDK声明执行，保存前后参数与独立几何结果；健康分数不是所有工作距离下的精度证明。

`OB_RAW_DATA_CAMERA_CALIB_JSON_FILE` 属于原始数据属性，走公开 raw-data 回调接口；不要当作固定长度 `OB_STRUCT_*` 直接读进任意结构体。按回调状态、数据长度/分片顺序重组并验证 JSON，来源原件和解析结果分别保存。通用 raw-data API不是任意协议命令的文档。

ROS 自定义标定、外部 CameraInfo 与设备工厂标定分别记录，详见 [calibration](calibration.md)。写入的参数必须来自有证据的标定结果，不能用单位矩阵或任意内参凑通。

### 三类设备端入口的边界

以下基于固定 SDK 提交 `f5d59930` 的源码摘录（[标定相关源码摘录](../../upstream/official-guides/device-calibration/source-permissions.md)），只说明该提交的注册与读取实现，**不是编译、设备或固件支持验收**。

| 入口 | 固定 SDK 中的事实 | 不能据此声称 |
| --- | --- | --- |
| 1002 `OB_STRUCT_BASELINE_CALIBRATION_PARAM`（基线参数） | 结构为 `OBBaselineCalibrationParam{float baseline; float zpd;}`；写入抛出 `Baseline params readonly!`，读取来自算法参数，不触发重估；305、330 非网口/网口路径均注册 `"r","r"` | 可写回或可恢复；读取后设备参数已被改变 |
| 209 `OB_PROP_ON_CHIP_CALIBRATION_HEALTH_CHECK_FLOAT` | 头文件注释范围 [0.0,1.5]；在 305 与 330 深度传感器分支注册 `"r","r"` | 范围上下限或自定值（如1.0）是合格阈值 |
| 210 `OB_PROP_ON_CHIP_CALIBRATION_ENABLE_BOOL` | 注释仅说明启用/禁用；同一分支注册 `"rw","rw"` | 设为 true 即完成一次标定，或其持久化、完成状态与恢复方式 |

型号与传输边界（固定提交的 PID 映射与工厂分支）：

- `G305Device`：Gemini 305（0x0840、0x0841）、Gemini 305g（0x0842）走同一初始化链，209/210 在深度传感器分支注册，1002 在该分支外单独注册。`G305DeviceInfo` 的 PID 列表还包括 0x0843、0x0845（名称映射为 301g/309g），不在本任务目标型号内，不推广。
- `G330Device`（非 Ethernet）：Gemini 335（0x0800）、Gemini 336（0x0803）、Gemini 335L（0x0804）、Gemini 336L（0x0807）、Gemini 335Lg（0x080B），注册 209/210/1002。GMSL2 与 USB 初始化仅是传感器列表路径不同，随后调用同一 `initProperties`。
- Gemini 335Le（0x080E）的 Ethernet 工厂分支创建 `G330NetDevice`，其独立 `initProperties` 只注册 1002 只读，**未注册 209/210**。这是该固定 SDK 网络路径的注册事实；不推断硬件无校准功能或其他固件/工具不支持。Gemini 338Le 不在本组源码核对中。
- 209/210 的上述注册条件为 `sensor == OB_SENSOR_DEPTH`；1002 在传感器循环外独立注册。实际固件、模块与平台未验证。

`isPropertySupported` 只查注册表与 user/internal 权限，不向固件测试执行；查询为真不能补足操作条件、步骤或成功判据。

### baseline 与 zpd

- Python `get_baseline()`（固定 [device.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp) 368–377 行）返回 1002 的结构对象，baseline/zpd 属性经 [types.cpp](../../upstream/pyorbbecsdk/src/pyorbbecsdk/types.cpp) 的 pybind 注册，不是浮点数、tuple 或字典；具体属性名以该固定绑定为准。
- 读取实现为 `baseline = disparityParam.baseline * disparityParam.unit`：`OBDisparityParam.unit` 注释 unit=1 表示 1mm，内部 `OBDepthCalibrationParam.unit` 注明 "Unit x1 mm"，因此 baseline 以毫米表达属于**源码推导**（unit 取自设备校准数据，未核对实际值）。
- `zpd` 为 `float(disparityParam.zpd)`，305/330 取自 `depthCalib.z0`（"Calibration distance"）；固定源码未明确其单位，不按 baseline 缩放套用，也不标为 mm。
- 读值是当前参数快照，不证明可写回恢复；`RESTORE_FACTORY_SETTINGS` 与固件 Recovery 缺少片上标定恢复语义证据，不能替代。

### 仍缺的可执行内容

已查固定源码与既有资料没有给出各目标型号的正式触发时序、开流要求、场景/靶标/距离/照明/温度、完成状态与超时、持久化、合格阈值及失败恢复方法。缺这些输入时记录为具体资料/输入缺口，不猜载荷与阈值，也不据此判定功能不存在。实机可用性、标定后精度与客户误差要求须另行实测。

## ROS用户标定存储的型号边界

当前固定 [ros_service.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp)只在 `GEMINI_435Le_PID`分支注册 `set_user_calib_params`、`get_user_calib_params`及customer-data服务；不能推广给305、335Le或所有SDK设备。输入/输出数组由 [SetUserCalibParams.srv](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/srv/SetUserCalibParams.srv)和 [GetUserCalibParams.srv](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/srv/GetUserCalibParams.srv)定义：k为9、d为8、rotation为9、translation为3。参数应来自实际标定，并由其消费者定义坐标系、方向及单位；服务定义没有声明平移单位，不能套用工厂SDK外参单位。

先备份原用户数据，核对目标服务类型，写入后逐项读取并比较，再按实际消费路径验证。这里将数值序列化为文本写入用户区，不等于改写工厂内参，也不证明CameraInfo/对齐自动使用这些数据。固定实现未显式设置输出浮点精度，读取端未检查全部数值解析是否成功；因此服务success/MD5通过仍须结合完整数组、有限值和允许数值误差检查。用户区读取缓冲固定为40960字节，不能将SDK底层65532字节上限直接作为该ROS服务的可用载荷长度。

`set_user_calib_params`与`write_customer_data`都调用同一个`writeCustomerData`，没有分区名或记录键。标定写入会替换该通道原来的客户数据，普通字符串写入也会替换标定文本；不能把两组服务当作可独立同时保存的两个槽位。先确定现有内容及其消费者，只使用一种已约定的格式；客户同时需要多类数据时，要在客户工程中定义并实现兼容的存储/读取方案，不能擅自给固定标定服务塞入JSON或额外字段。

固定标定文本按`k → d → rotation → translation`顺序写29个数。调用前检查输入完整、有限、匹配目标profile及坐标系；调用后保留`read_customer_data`返回的文本，并独立检查29个数及顺序，再与`get_user_calib_params`和原始标定结果逐项比较。默认文本输出精度可能丢失原始float64精度：若超出任务误差要求，应在客户工程中修正序列化/解析或使用满足要求的外部参数文件，不能放宽标定指标来接受结果。MD5只检查存储文本自洽，不核对它是否等于本次请求，也不验证参数语义。`ready`同样不证明完整解析或图像处理已经采用参数。

需要把参数用于图像处理时，按[参数接入与CameraInfo覆盖](calibration.md#6-把标定结果接入客户工程)明确消费点，再核对实际发布消息与处理结果。若本次仅要求存储/读回，完成条件就是约定精度的往返和请求的持久性；不能额外宣称已经完成重标定或提升了测量精度。

## 授权、私有滤波器与扩展信息

`isLicenseAuthorizationSupported` 只说明接口支持。签名授权结构、设备绑定和长度按 [Device.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h)原声明处理；SDK写入时的设备身份核对不替代消费端/滤波器的签名校验。不得自造签名或把接口写入成功当作私有滤波能力已授权。清除授权是独立擦除动作，只在明确请求时执行。

私有滤波器名称、授权材料和扩展目录必须来自已提供的合法发行物；材料缺失时保留缺口，仍可使用公开滤波器。普通日志不输出授权正文或客户载荷。按 [Filter.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Filter.h)创建/激活后，分别检查状态和真实输入输出。

若要保留一个可运行的 Python 公开滤波流程，可单独使用 `ThresholdFilter`。按毫米设置 `set_value_range(min_mm, max_mm)`，从同一帧保存原深度，调用 `process(depth_frame)` 后检查返回值，再用 `as_depth_frame()` 读取输出。逐像素核对时，先按该帧的深度比例把 Y16 原值换算成毫米，分别检查阈值内、外和端点。选择画面中同时有保留和剔除像素的范围，才看得出滤波效果。[官方 Python 滤波示例](../../upstream/pyorbbecsdk/examples/advanced/08_custom_filter_chain.py)

## 用户数据与命令通道

Python 工程先核对所装绑定公开的设备方法。已核对的 [Python Device 绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)没有公开客户区读写与原始收发方法；[C API](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Device.h) 提供 `ob_device_read_customer_data`、`ob_device_write_customer_data` 和 `ob_device_send_and_receive_data`。这段对应固定 Python 2.1.3，可核对项目已有的原生适配层。设备能力按实际型号与固件判断。

`write_customer_data` 在固定头文件中声明最大65532字节，长度是字节数。先保存原内容并确认型号支持，再写入明确给定的数据，按实际返回长度读回并逐字节/哈希比较；不将读写成功视为上层格式有效。

`send_and_receive_data` 还需要具体命令协议、输入格式与响应判据。只有缓冲区参数而没有协议时无法给出正确载荷，记为 `command_protocol_required`；不猜 opcode、不发送试探性数据。记录实际发送长度和返回长度，拒绝截断响应被当作完整响应。

<a id="python-binary-data-214"></a>

### Python 2.1.4 设备二进制入口 / Device binary data

按[实际 wrapper 与 SDK 选版](parameters.md#python-structured-data-214)核对已加载模块。2.1.4 [标签源码](https://github.com/orbbec/pyorbbecsdk/blob/a6d804c504093ff994c5f5fb1123e3a8028af1ce/src/pyorbbecsdk/device.cpp#L305-L394) 以下列方法接收 `bytes`，保留内嵌零字节。输入为 `bytearray` 或 `memoryview` 时可显式转换为 `bytes`。输入和响应大小使用字节数。[官方二进制接口 §5.20](https://orbbec.github.io/pyorbbecsdk/en/source/5_Application_Guide/binary_device_data.html)

| 任务 | 2.1.4 接口与核对 |
| --- | --- |
| 客户数据区 | `read_customer_data()`、`write_customer_data(data)`。绑定对写入限制最多 65532 字节。一次写入替换该区内容，并可能影响与该区共用存储的扩展 User ID。确认调用方对目标数据区的写权限及现有消费者，再沿用上文的原内容保留和写后读回步骤。 |
| 已知协议收发 | `send_and_receive_data(data, receive_capacity)`。按该命令协议的最大响应长度设置容量，值为正且须能用 `uint32_t` 表示。实际响应长度按返回的 `bytes` 记录，再按协议检查完整性和状态。 |
| 从字节更新固件 | `update_firmware_from_data(data, callback, async_update=True)`；以适用于目标设备的正式非空镜像为输入。沿用[固件升级前提、状态及重启读回](#firmware-upgrade-prerequisites-and-model-specific-recovery)，单设备更新串行，等待终态回调后再释放设备对象。该绑定将回调异常报告给 `sys.unraisablehook`，应用应在回调边界保存自身失败状态。 |

## Gemini 330的Recovery与ISP版本

[官方固件更新步骤](../../upstream/official-guides/gemini330-maintenance/pages/update_firmware.md)区分Normal与Recovery：后者只提供固件更新能力，不能用正常采流失败判断恢复模式中的设备完全不可访问。按目标身份确认模式，使用匹配该产品的正式固件作离线更新；Viewer在线下载缓存位于其 `output/firmwareFile`，离线机器也可预先准备已核对文件。

该指南说明Recovery阶段不更新ISP固件。完成恢复、设备回到Normal后，还须按同一正式流程再次更新，以使ISP与系统固件匹配；随后重启、读回版本并验证彩色及深度真实数据。此为330系列的公开流程，不推广给305或未知型号。一次失败后先核对供电、通信、模式和错误，确认条件变化及适用恢复步骤再重试，不自动无限循环升级。
