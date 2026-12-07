# 固件变更记录：跨页表格、型号与SDK条件

<a id="firmware-applicability"></a>

## 核对相机当前固件与公开兼容条件 / Check installed camera firmware against public compatibility information

本页用于查询固件增加了什么功能、某项功能要求什么SDK，以及哪些行为随版本改变。原始变更记录是资料快照，不能代替设备版本读回，也不自动授权升级。升级操作见[维护指南](maintenance.md)，三入口版本声明见[版本对照](../product-compatibility.md)。

先按[设备型号、序列号与固件读数](parameters.md#read-device-firmware-version)确定要查的版本，再看发布记录的型号栏、具体功能条件和对应 SDK。检查交付文件时，另按[固件包预检 / firmware package preflight](maintenance.md#firmware-package-preflight)核对实际包字节与发布方信息。型号或版本未列出时，在检查结果保留该缺项。

查厂商发布的固件下载链接时，使用[按型号下载固件 / download firmware by camera model](../official-resource-catalogue.md#firmware-download-by-model)，核对下载链接、适用型号及 SDK 条件来自同一发布行。

Keep the serial number and firmware read from the connected device. Use release notes to look up documented changes for that model and version, then check the SDK requirement for the particular feature. A release entry documents software behavior. The device supplies its installed version.

<a id="gemini-305305g1120条目跨页延续"></a>

## Gemini 305/305g 固件变更记录 / Gemini 305 series firmware changelog

The [record for the Gemini 305 series firmware changelog](../../upstream/manuals/manual-5c588664d74d3761/index.md) links all six local page transcriptions. Open the [original PDF](<https://orbbec-debian-repos-aws.s3.amazonaws.com/product/Gemini%20305%20Series%20Firmware_changelog.pdf>) to inspect the printed table. Check the model and SDK conditions on the same release entry, reading across page breaks where necessary.

[305系列PDF](<https://orbbec-debian-repos-aws.s3.amazonaws.com/product/Gemini%20305%20Series%20Firmware_changelog.pdf>)共6页。[逐页索引](../../upstream/manuals/manual-5c588664d74d3761/index.md)链接到随包的全部六页结构化正文。第1页的版本列为空，是合并表格在分页后没有重复文字；第2页才显示1.1.20、前版1.0.70、SDK 2.10.6、23-Oct-26。不能将整条记录中的SDK列当成每项功能最早可用版本。读取时结合[第1页功能变更](../../upstream/manuals/manual-5c588664d74d3761/page-0001.md#firmware-changelog-for-gemini305-series)、[第2页版本字段](../../upstream/manuals/manual-5c588664d74d3761/page-0002.md#firmware-changelog-for-gemini305-series)和[第3页变更记录续表](../../upstream/manuals/manual-5c588664d74d3761/page-0003.md#firmware-changelog-for-gemini305-series)。

以下为该记录第1页逐项写出的SDK条件，两种产品均列在对应支持栏：

随包原页图：[第1页](../../upstream/manuals/manual-5c588664d74d3761/page-0001.md)、[第2页](../../upstream/manuals/manual-5c588664d74d3761/page-0002.md)、[第3页](../../upstream/manuals/manual-5c588664d74d3761/page-0003.md)。

| 305/305g功能 | 该条说明的SDK条件 | 额外条件 |
| --- | --- | --- |
| Depth/IR的848×530、424×266支持60fps | 至少2.8.6 | 仍须查询设备实际profile |
| HDR交替帧 | 至少2.9.3 | 30fps及以上 |
| 弱纹理/重复纹理区域的重影过滤 | 至少2.10.6 | 处理效果仍须用场景数据验证 |
| USB Type-C同步输入/输出电平设置 | 至少2.9.3 | 电气含义、当前权限和实际支持另查对应设备 |
| 起流前设置视差搜索范围/偏移、Depth/RGB AE ROI | 至少2.9.3 | 设置时机是起流之前 |

第2页还明确：起流后不再支持切换同步模式。此版本的计划应先停流、设置并读回同步配置，再重新起流验证；不要把运行中直接切模式写成通用步骤。RGB最大增益248的处理在SDK与ROS描述中不同，须读当前范围、设置返回值及实际读回，不能只凭“调用成功”判定请求值已生效。[第3页正文](../../upstream/manuals/manual-5c588664d74d3761/page-0003.md)保留了双RGB数据流与抽降后再起彩色流的修复说明，以及USB双RGB YUYV偶发横纹的限制；不能将列出修复等同于全部场景已无问题。

这些是固定PDF中的声明，不是本仓库执行结果；更早版本是否已实现某项功能，需要对应旧版记录与匹配SDK共同确认。

## Gemini 330系列：整体SDK列与功能专项要求分别保留

[330系列PDF第1页](../../upstream/manuals/manual-b4d4f28e398833fe/page-0001.md)首条为固件1.8.10、前版1.6.00、SDK列2.8.7、日期2026/6/26。同一条记录中的“起流前配置视差范围、偏移与AE ROI”又明确要求SDK 2.9.0及以上。因此不能只读取整体SDK列，就为所有新功能选择2.8.7。每个功能还须保留右侧支持产品栏，不能把335Le专有的网络项目推广给USB相机。

该页的高分辨率硬件D2C说明也有重要边界：片上对齐支持至640×480，目标彩色分辨率更高时，主机会继续上采样已对齐的深度图。不能仅凭“全RGB分辨率支持”宣称所有尺寸都由相机端原生对齐，或据此推导端到端零拷贝。

此处可直接查看[第1页原图](../../upstream/manuals/manual-b4d4f28e398833fe/page-0001.md)，包括合并单元格、粗体条件和逐项产品栏。

查询时同时返回文档ID/哈希、物理页、固件条目、具体功能条件和型号列。如果资料快照与其它入口版本不同，分别陈述，不把此PDF表头的“latest”当成实时升级建议。

本条目的[触发帧率提升与彩色流行为](multi-camera.md#触发帧率提升与曝光上限fps-boost)已关联实际SDK属性、ROS参数及曝光取舍。需要超过旧手册被动触发上限时先核对这些条件；短基线卷帘彩色连续出流与深度触发分别判断，不把触发帧率或配对成功当作全部流曝光同步。

305/305g的V1.1.20记录另列20fps配合boost时图像异常的修复，但该修复条目不提供330表的同一频率/曝光范围保证；不要跨型号复用上限。335Lg的旧条目用“first frame”描述metadata嵌入，而[载板适配资料](gmsl-adaptation.md)区分独立metadata通道与首图像行；按实际固件/驱动布局核对，不据措辞自动选择开关或把首帧改写为首行。

<a id="firmware-device-package"></a>

## 设备、硬件版本与固件包匹配 / Match the device, hardware revision and firmware package

- 固定型号、PID、序列号、硬件/PCBA 版本、连接方式及实际固件。#3 的设备以 Gemini 2 名义销售，但 Viewer 读到 DaBai DCL、PID 0x0701、固件 1.4.22，维护者确认 Gemini 2 固件不适用。出现 firmware file is not match Device 时停止写入，拿实际设备身份与型号发布行找厂商确认。Gemini 2 1.4.92 关于 Linux/ARM AE 开关、亮度及 LDP 的修复也只用于其匹配型号。 / Match the actual device IDs and hardware to the vendor row. A mismatch error calls for an identity and package check before another attempt. [#3](https://github.com/orbbec/OrbbecFirmware/issues/3) · [Gemini 2 1.4.92](../../upstream/github-history/OrbbecFirmware/firmware/Gemini2-Firmware-v1.4.92.md)
- Femto Mega 1.3.1 行将新 NVIDIA Jetson Nano 核心板变更与对应固件关联，并写明向后兼容旧版硬件。对 Mega、Mega I、Bolt 分别核对型号及硬件批次。#9 只问 DaBai DCW2 发布时间，应保留未获确认的状态。 / Check the product variant and board revision before choosing a package. A release request gives no date or compatible artifact. [Femto Mega 1.3.1](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.3.1.md) · [Femto Mega I 2.0.5](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-I-Firmware-v2.0.5.md) · [#9](https://github.com/orbbec/OrbbecFirmware/issues/9)

<a id="femto-update-platform-scope"></a>

## Femto 更新入口与设备范围 / Femto update paths and device scope

Femto Mega I 的更新与恢复走本型号的[网络 Recovery](maintenance.md#femto-mega-i-network-recovery)。Femto Mega 的新版 Nano 批次还要核对下节的固件降级限制。

- Femto Mega 的正式 Viewer 更新路径为 Linux。官方流程用升级模式的 Micro USB 连接和解包后的固件目录。返回正常模式后用 USB-C 重连并查设备信息。选择的是展开后的固件目录；检查升级脚本可执行、升级模式的 Micro USB 设备能在运行 Viewer 的操作系统内看到。#4 的目标固件 1.3.0 列出的最低 SDK 为 v1.10.16 或 v2.1.1，不能仅用报告中的 Viewer 1.9.3 版本号证明底层 SDK 符合条件。[目标固件兼容行](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.3.0.md) · [厂家升级步骤](https://doc.orbbec.com/documentation/Orbbec%20Femto%20Mega%20Documentation/Femto%20Mega%20Firmware%20Upgrade%20Instructions)。#4 在 VirtualBox Ubuntu 中进入升级界面但未能选择目录或完成更新，原因仍待确认。先在原生 Linux 核对 Viewer/固件配对、目录可访问、升级模式设备在宿主机的枚举。若继续使用 VM，单独记录宿主与来宾在模式切换后的 USB 设备归属。 / For Mega, use the documented Linux Viewer path. When a VM reaches the dialog but cannot proceed, check extracted-directory access and USB ownership across re-enumeration separately. [Femto Mega 发布页](../../upstream/github-history/OrbbecFirmware/releases/Femto-Mega-Firmware.md) · [官方升级流程](https://www.orbbec.com/documentation-mega/update-femto-mega-firmware/) · [#2](https://github.com/orbbec/OrbbecFirmware/issues/2) · [#4](https://github.com/orbbec/OrbbecFirmware/issues/4)
- Femto Bolt 发布记录描述 Windows Viewer 路径。#1 指向独立的 `FemtoBoltFwUpdater`，其 README 另列 Windows、Linux x64 和 Linux arm64，要求 USB 3.0，并接受解包目录或 ZIP。Linux Viewer 期望 IMG 的情况，应换到已核对的 Bolt 工具入口。固定 CLI 源码把 SDK 枚举中的设备加入列表，初始收集处无型号过滤。之后按 UID 处理正常模式设备，再扫描剩余 Recovery 设备。Windows worker 用 SCSI 磁盘号和 `USBDownloadTool.exe`，Linux worker 在 `/dev/sg*`、`/dev/sd*` 检查恢复设备的 vendor 后调用 `usbdownload`。启动参数只有包路径和可选自动确认，没有序列号选择。单机任务在隔离工作台仅接目标设备，避免触及其他正常或 Recovery 设备。 / Bolt has a separate documented updater on Linux and Windows. The current CLI processes the enumerated normal devices, then scans for recovery devices, so isolate the target before using it for a single-camera job. [Bolt 发布页](../../upstream/github-history/OrbbecFirmware/releases/Femto-Bolt-Firmware.md) · [#1](https://github.com/orbbec/OrbbecFirmware/issues/1) · [固定工具 README](https://github.com/orbbec/FemtoBoltFwUpdater/blob/581de32f6551c28c05abda7cdb32e54a22d3f1f7/README.md) · [CLI 源码](https://github.com/orbbec/FemtoBoltFwUpdater/blob/581de32f6551c28c05abda7cdb32e54a22d3f1f7/src/main.cpp)

**Femto Mega 在 VirtualBox 中已进升级模式，Viewer 最后显示 `Flash complete (WITH FAILURES)`。** #4 的截图同时显示升级模式设备和这个写入终态。分别核对宿主机与来宾系统在 USB 重枚举后的设备归属、来宾能否读到已解包的升级目录，再查看最早的写入错误。恢复设备能枚举只证明控制连接；该工单没有后来成功升级或恢复的回测。 / In a VM, a listed recovery device and a flash ending **WITH FAILURES** are distinct observations. Check ownership after USB re-enumeration and the extracted package path in the guest before diagnosing the failed flash. [报告与截图](https://github.com/orbbec/OrbbecFirmware/issues/4)

<a id="femto-mega-nano-compatibility"></a>

### Femto Mega 新版 Jetson Nano 的降级限制 / Femto Mega downgrade limit with the updated Jetson Nano

PCN `20250326001` 说明，原硬件和新版 NVIDIA Jetson Nano 模块均可用 v1.3.1，v1.2.7 与新版 Nano 不兼容。按设备硬件批次决定可用的恢复固件。新版模块不得回退到 v1.2.7。批次未知时先请厂商按 SN 确认，勿把 v1.2.7 作为缺省回退。PCN 将开源 SDK 起点写为 v2.1.1、闭源 SDK 写为 v1.10.15。v1.3.1 发布行的闭源起点为 v1.10.16。按发布行配套闭源 SDK 时选 v1.10.16 或以上，保留 PCN 的原始声明。[厂商 PCN 第 1 页](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/PCN_Firmware.update.enables.integration.with.Updated.NVIDIA.Jetson.Nano.pdf#page=1) · [v1.3.1 发布行](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.3.1.md)

The updated Nano is incompatible with v1.2.7. The vendor notification lists v1.3.1 for both hardware revisions. Check the camera hardware batch before planning recovery or downgrading.

<a id="femto-update-readback"></a>

## 重启后核验序列号、版本与取流 / Verify serial, version and streaming after reboot

- 分别保存写入终态、重启/重新枚举、设备列表序列号、打开后 DeviceInfo 序列号、固件与正常帧。#5 的 Bolt 在 Viewer 列表显示占位序列号，打开后却返回原 SN，应用按原 SN 查找仍失败。保存每阶段 UID、USB 拓扑和原序列号，待同一目标重新出现后再恢复多机同步。固定 Bolt CLI 会尝试升级后重启再发现，但 reconnect 超时只输出告警，源码中不会因此把原先的 Success 改成 Failure。以外部读回和目标应用实际取流判定完成。 / Record the flash result, enumeration identity, opened DeviceInfo and first valid frames independently. Treat a reconnect warning as an outstanding acceptance check even when the flash phase succeeded. [#5](https://github.com/orbbec/OrbbecFirmware/issues/5) · [CLI 源码](https://github.com/orbbec/FemtoBoltFwUpdater/blob/581de32f6551c28c05abda7cdb32e54a22d3f1f7/src/main.cpp) · [维护验收](maintenance.md)
- #5 的 Viewer 原始日志先出现 `Boot into recovery mode on next boot` / `bad magic`，随后同一次运行仍进入 u-Boot，并记录 `auto update done`、重置和相同 UID 的设备重新加入。随后的 `setStreamProfile` 只记录配置；附件未给出按原 SN 选机成功及有效帧。遇到这组日志，先对同一 USB 位置重枚举，比较列表 SN 和打开后的 SN，再用应用自己的选机方法取帧；仅凭第一个错误决定再次刷机可能重复已经完成的写入。 / If a Bolt updater logs a recovery-command error, follow the same attempt through reset and re-enumeration. Verify the application's serial lookup and first frames before deciding whether to reflash. [#5 附件原始日志](https://github.com/user-attachments/files/18693540/OBViewer_LOG20250206174951.log)
- #8 的 Bolt 1.1.3 在 DGX Spark 起深度 640×576 Y16 30 fps 后出现 USB 移除和 XU 错误，同机在 Jetson Thor 出流是报告者的对照。以相同相机、固件、profile、SDK 复跑深度单流、彩色单流与组合，保留首个内核断连、SDK 错误、总线拓扑及实际帧。1.1.3 的软件重启重新枚举和 RGB/IMU 同步是发行声明。对 Spark 掉线是否改善以匹配条件复验。 / Compare actual first frames and the first USB failure on each host with matched settings. Check whether control errors precede or follow removal. [#8](https://github.com/orbbec/OrbbecFirmware/issues/8) · [Bolt 1.1.3](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Bolt-Firmware-v1.1.3.md) · [热插拔恢复](hotplug-recovery.md)

<a id="firmware-depth-ae-time"></a>

## 深度属性、AE 与时钟回归 / Check depth properties, AE and timestamp regressions

- #6 的 Bolt 1.1.2 配 SDK 2.4.8 未枚举 22/23 最小最大深度属性，回复未确认是否支持。先检查当前属性列表和读写权限。若需求只是在交付端保留指定距离范围，可按原始深度 scale 在应用端筛选，并保留 raw、掩码与有效率。记录这种筛选发生在采集后的处理链。 / Query min/max depth property support in the installed stack. For an output-only cutoff, use a metric application mask and retain unmodified raw samples. [#6](https://github.com/orbbec/OrbbecFirmware/issues/6) · [Bolt 1.1.2](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Bolt-Firmware-v1.1.2.md) · [原始深度格式](image-formats.md)
- #7 报告 Gemini 335Le 从 1.5.55 到 1.6.00 后，开 AE 又遇近处反光物时 RGB 变暗，并报告回到旧版。复核时固定反光物距离、视场、灯光、RGB profile、AE ROI 及采样窗口，记录曝光/增益读回、亮度分位数和保存帧。若 SDK/Viewer 也随固件变更，写明组合效应。Mega 1.3.2 的 Color AE 关闭后旧曝光/增益未应用修复适用于那一型号与操作。 / Reproduce the 335Le symptom with a controlled reflective target and AE state. Check exposure and gain as well as image brightness, and hold SDK constant where supported. [#7](https://github.com/orbbec/OrbbecFirmware/issues/7) · [330 发布表](../../upstream/official-guides/gemini330-maintenance/pages/firmware-release.md) · [Mega 1.3.2](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.3.2.md)
- 时间戳回归按型号与流分组。Mega 1.2.8 将 IMU 改为微秒并修复 IMU 重复时间戳。1.2.9 行另记时间戳单位改微秒。Mega 1.3.2 修复开启 reset 后 USB 与 Ethernet 基准不一致。Bolt 1.1.0 将 IMU 改为微秒，1.1.2 修复时间戳溢出，1.1.3 改进 RGB/IMU 同步。每个目标版本用匹配 SDK/K4A 记录逐流设备/主机计时、单位、间隔、重复、单调性和 reset 前后基准。在同一时钟依据下比较 USB/Ethernet，若依赖硬件曝光同步，另采共同事件。 / Track the clock domain, unit, cadence and reset baseline per stream and transport. Replay consumers should handle recordings from the relevant firmware and SDK combination. [Mega 1.2.8](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.2.8.md) · [Mega 1.2.9](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.2.9.md) · [Mega 1.3.2](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.3.2.md) · [Bolt 发布行](../../upstream/github-history/OrbbecFirmware/releases/Femto-Bolt-Firmware.md) · [时间诊断](diagnostics-and-time.md)

### Femto Bolt 想保留特定深度区间 / Keep only a metric depth interval

如果 SDK 2.4.8 枚举的 Femto Bolt 属性缺少 `OB_PROP_MIN_DEPTH_INT` 和 `OB_PROP_MAX_DEPTH_INT`，而客户目标是让下游只接收某个距离区间，可以在主机端处理已取得的 Y16 深度帧。SDK 2.4.8 的 `ob::ThresholdFilter` 使用毫米上下限，保留两端，区间外置零，保留区间内的原始计数。滤波实例可在采集循环外创建；设置失败时应报告，下游使用 `process` 返回的帧。这个流程保持传感器原有工作距离和原始帧。[原始问题](https://github.com/orbbec/OrbbecFirmware/issues/6) · [同一问题的 SDK 答复](https://github.com/orbbec/OrbbecSDK_v2/issues/90) · [2.4.8 接口](https://github.com/orbbec/OrbbecSDK_v2/blob/v2.4.8/include/libobsensor/hpp/Filter.hpp)

```cpp
ob::ThresholdFilter depth_range;
if (!depth_range.setValueRange(100, 200)) {
    throw std::runtime_error("Requested depth interval is outside the filter range");
}
// In the capture loop, with a valid depth frame:
auto clipped = depth_range.process(depth);
```

Verified with the published Linux x86_64 SDK 2.4.8 on synthetic Y16 frames: at 1 mm/count, raw values 99, 100, 200, 201 produced 0, 100, 200, 0. At 0.5 mm/count, 199 counts (99.5 mm) became zero and 200 counts (100 mm) remained 200. The input bytes were unchanged. This solves output clipping; a request to change the sensor's acquisition range still requires a supported device control.

<a id="femto-calibration-readonly"></a>

## Femto Bolt 外参只读验收 / Read-only Femto Bolt extrinsics checks

#10 报告三台硬件 1.1、固件 1.1.3 的 Bolt，其 K4A raw calibration 与 Python depth-to-color 外参均包含非正交矩阵。报告中的一个矩阵具有约 0.0105 的最大 `|R Rᵀ − I|`，且报告者在自己的 ChArUco 数据上看到 SVD 投影后的重投影改善。发布行列出了 PCBA 1.3、软件重启及 RGB/IMU 同步，尚未给出该矩阵问题的正式修复。报告把 Python 2.1.3 与 SDK 2.7.6 配对，2.1.3 正式 release 声明 SDK 2.10.6。复核时记录实际加载的二进制及其版本。 / Recheck the issue on the actual SDK and firmware pair and preserve both raw and API-reported calibration. [#10](https://github.com/orbbec/OrbbecFirmware/issues/10) · [Bolt 1.1.3](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Bolt-Firmware-v1.1.3.md) · [Python SDK 2.1.3](https://github.com/orbbec/pyorbbecsdk/releases/tag/v2.1.3)

从 #10 的三份原始 JSON 独立复算：按 `Purpose` 选择 `CALIBRATION_CameraPurposePhotoVideo`，读取其 `Rt.Rotation` 的 9 个值，以行主序重排为 3×3。三个行列式为 0.994308–0.994757，最大正交残差为 0.010458–0.011352。相同文件的 `CALIBRATION_CameraPurposeDepth` 条目均为单位阵；误取它会得到“完全正常”的结果。这个对照确认附件内的数值异常；判定哪一版能修复，仍需同一相机升级前后的原始标定与重投影。 / Choose the color camera entry by its Purpose before testing orthogonality. All three attached depth entries are identity rotations; the color entries reproduce the reported defect. [三份原始标定附件](https://github.com/orbbec/OrbbecFirmware/issues/10)

1. 固定 profile、深度到彩色方向、矩阵排布和单位。对 float64 读取结果计算 `max(abs(R @ R.T - I))` 与 `det(R)`，留存原始矩阵及 SDK/相机版本。超出工程容差时暂停在刚体路径中使用转置作逆。 / Measure orthogonality and determinant before using the transpose as a rigid inverse.
2. 用独立靶标和多帧/多姿态验证重投影。如果评估最近的正规旋转，只在独立的应用诊断分支进行，检查 determinant 为 +1，保留原值与修正值，用留出的靶标测误差。原始数据、输出接口和设备校准保持可追溯。报告者提出固件生成路径假说，仍需厂商复核。 / Evaluate any host-side rotation estimate as a separate diagnostic result against held-out target observations. Keep factory calibration and firmware read-only. [标定指南](calibration.md) · [跨相机刚体校验](spatial-alignment.md)

<a id="firmware-release-attachments"></a>

## 官方固件发布附件 / Official firmware release attachments

随 Skill 提供下表的发布行、原文链接和已核对的操作摘要。原 PDF 从原发布方获取。SHA-256 是本次核对所用 PDF 的实际字节哈希，用于辨别文档修订。镜像和工具另按目标型号的发布记录获取。

| 型号与发布记录 | 官方 PDF 与物理页 | 用途 | 已核对的 PDF SHA-256 |
| --- | --- | --- | --- |
| Gemini [2](../../upstream/github-history/OrbbecFirmware/releases/Gemini2-Firmware.md)、[2L](../../upstream/github-history/OrbbecFirmware/releases/Gemini2L-Firmware.md)、[210](../../upstream/github-history/OrbbecFirmware/releases/Gemini210-Firmware.md)、[215](../../upstream/github-history/OrbbecFirmware/releases/Gemini215-Firmware.md)、[Astra 2](../../upstream/github-history/OrbbecFirmware/releases/Astra2-Firmware.md) | [Gemini 2 通用手册](https://github.com/orbbec/OrbbecFirmware/files/13960191/Gemini2.Series.Firmware.Upgrade.pdf#page=1)，第 1–3 页 | Viewer 连接目标、载入该型号的镜像、升级、重启并核对版本。镜像与最低 SDK 各查本型号发布行。 | `ae789b8748b584f12466aac82c73901e59c7cb99ec6c9ccfd9b4f0e5758df95e` |
| Astra [Mini Pro](../../upstream/github-history/OrbbecFirmware/releases/Astra-Mini-Pro.md)、[Mini S Pro](../../upstream/github-history/OrbbecFirmware/releases/Astra-Mini-S-Pro.md) | [OpenNI→UVC 专用手册](https://github.com/orbbec/OrbbecFirmware/releases/download/Astra-Mini-Pro/OpenNI-to-UVC.Firmware.Upgrade.Tool.User.Guide.pdf#page=1)，§2.1–2.3 | [按型号、架构、驱动与 Bootloader 条件迁移](maintenance.md#astra-mini-openni-to-uvc)。 | `39e3884b2dcec43f7c8b237be13187b95da8e99983c269fcb86bb51b3b40ab24` |
| [Gemini 435Le](../../upstream/github-history/OrbbecFirmware/releases/Gemin435Le-Firmware.md) | [专用手册](https://github.com/orbbec/OrbbecFirmware/releases/download/Gemin435Le-Firmware/Gemini435Le_Firmware_Upgrade_Guide.pdf#page=1)，第 1–3 页 | [ASIC／CV 分阶段过渡与单文件条件](maintenance.md#gemini-435le-staged-firmware)。 | `4884126c691faab13319eabdba4dde08dbe5e31b13eb5ad3ac8e3a2fab9a00fd` |
| [Femto Mega I](../../upstream/github-history/OrbbecFirmware/releases/Femto-Mega-I-Firmware.md) | [网络更新手册](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-I-Firmware/Femto.Mega.I.firmware.upgrade.use.help.pdf#page=1)，第 1–14 页 | [PoE／DC、Recovery 地址、Viewer 与重启读回](maintenance.md#femto-mega-i-network-recovery)。 | `a87b4737c7e7b98df5e266cc21d6519a0c2167cd06f67b3b8f2d539b11b04542` |
| [Femto Mega](../../upstream/github-history/OrbbecFirmware/releases/Femto-Mega-Firmware.md) | [Linux 升级手册](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/Femto.Mega.Firmware.Upgrade.Instructions.pdf#page=1)，第 1–3 页 | [Micro USB 升级模式、解包目录和 USB-C 复连](#femto-更新入口与设备范围--femto-update-paths-and-device-scope)。 | `1fa100f0913d359b2fefe168cd307f2d40d5b2b59ea8ee686f679406edd6fa58` |
| [Femto Bolt](../../upstream/github-history/OrbbecFirmware/releases/Femto-Bolt-Firmware.md) | [Viewer 升级手册](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Bolt-Firmware/Update.Femto.Bolt.Firmware.pdf#page=1)，第 1–7 页 | [Viewer Recovery 与独立更新工具入口](#femto-更新入口与设备范围--femto-update-paths-and-device-scope)。 | `b0a8d8afc11cc3ce9d8bff0e76bf46037e28b1eada27c928e2ff09c6cc26c378` |
| [Femto Mega v1.3.1](../../upstream/github-history/OrbbecFirmware/firmware/Femto-Mega-Firmware-v1.3.1.md) | [新版 Nano PCN](https://github.com/orbbec/OrbbecFirmware/releases/download/Femto-Mega-Firmware/PCN_Firmware.update.enables.integration.with.Updated.NVIDIA.Jetson.Nano.pdf#page=1)，第 1 页 | [硬件批次、配套 SDK 与回退限制](#femto-mega-nano-compatibility)。 | `9a692137dc209ad526176b616d7c4c94a7cfdb32e485c9152300ca31db9acf1c` |
