# 型号、固件与软件入口

这是当前固定资料的声明对照，覆盖任务合同列出的10个候选型号。它不证明这些型号在任意系统、接口或全部功能上通过测试。

This page compares declarations in the currently pinned sources for the 10 candidate models named by the task contract. It does not prove those models pass on any system, interface, or every feature.

<a id="三个软件入口的固件声明"></a>
<a id="firmware-by-interface"></a>

## 按型号和软件入口核对固件要求 / Minimum and recommended firmware by camera model, SDK, Python and ROS 2

Table: firmware declarations across three software entry points. ROS 2 lists recommendations only. 固件最低版本、推荐版本、SDK最低版本和实际设备版本是不同字段；不要只取表中最大的版本就执行升级。Gemini 305/305g的推荐值在三个入口之间有差异，保持原声明并核对目标发行版本。

| 型号 | SDK最低固件 | SDK推荐固件 | Python最低固件 | Python推荐固件 | ROS 2推荐固件 | ROS 2启动文件 |
|---|---|---|---|---|---|---|
| Gemini 305 | 1.0.30 | 1.1.20 | 1.0.30 | 1.1.20 | 1.0.70 | gemini_301_series.launch.py |
| Gemini 305g | 1.0.70 | 1.1.20 | 1.0.70 | 1.1.20 | 1.0.70 | gemini_301_series.launch.py |
| Gemini 335 | 1.2.20 | 1.8.10 | 1.2.20 | 1.8.10 | 1.8.10 | gemini_330_series.launch.py |
| Gemini 336 | 1.2.20 | 1.8.10 | 1.2.20 | 1.8.10 | 1.8.10 | gemini_330_series.launch.py |
| Gemini 335L | 1.2.20 | 1.8.10 | 1.2.20 | 1.8.10 | 1.8.10 | gemini_330_series.launch.py |
| Gemini 336L | 1.2.20 | 1.8.10 | 1.2.20 | 1.8.10 | 1.8.10 | gemini_330_series.launch.py |
| Gemini 335Le | 1.5.31 | 1.8.10 | 1.5.31 | 1.8.10 | 1.8.10 | gemini_330_series.launch.py |
| Gemini 338Le | 1.8.17 | 1.8.17 | 1.8.17 | 1.8.17 | 1.8.17 | gemini_330_series.launch.py |
| Gemini 335Lg | 1.3.46 | 1.8.10 | 1.3.46 | 1.8.10 | 1.8.10 | gemini_330_series.launch.py |
| Gemini 338Lg | 1.8.17 | 1.8.17 | 1.8.17 | 1.8.17 | 1.8.17 | gemini_330_series.launch.py |

逐列来源：

Per-column sources:

- SDK：[固定README的Supported Devices](../upstream/OrbbecSDK_v2/README.md)，提交 `f5d59930ccb9a189f200e58fba4e2ae42664792d`。
- Python：[固定Introduction的v2-main Branch表](../upstream/pyorbbecsdk/docs/_sources/source/1_overview/Introduction.md.txt)，提交 `68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2`。
- ROS 2：[固定README的Supported Devices](../upstream/OrbbecSDK_ROS2/README.MD)，提交 `ffba347cadc96d0457a91af59fc06cdf86052728`。该表只有推荐固件，没有最低固件列，不能把推荐值填作最低值。

**Gemini 305 与 305g 固件和 SDK 版本匹配 / Firmware and SDK compatibility for Gemini 305 and 305g.**

[305官方固件与 SDK 对照发布记录](../upstream/official-guides/gemini305-maintenance/pages/firmware_releases.md#gemini-305-firmware-release-records)另外列出：1.1.20对应SDK 2.10.6、1.0.70对应SDK 2.8.6、1.0.30对应SDK 2.7.2；最后一项只列305。这里的SDK版本是发布页对完整新功能的推荐下限，不能反向当作旧SDK完全无法识别设备，也不能只凭发布页仍保留的Recommended标签决定升级。固件写入步骤见[维护指南](tasks/maintenance.md)。

The Gemini 305/305g recommended values differ among the three entry points; keep the original declarations and check the target release. In the [305 firmware release record](../upstream/official-guides/gemini305-maintenance/pages/firmware_releases.md), 1.1.20 maps to SDK 2.10.6, 1.0.70 to SDK 2.8.6, and 1.0.30 to SDK 2.7.2; the last entry lists 305 only. These SDK versions are the release page's recommended floor for complete new features, not proof that an older SDK cannot detect the device, and the remaining "Recommended" label alone is not a reason to upgrade. Firmware write steps are in the [maintenance guide](tasks/maintenance.md).

## 软件版本与主机条件

按项目分别记录可取得的版本。对本仓库固定的 Python 绑定，`pyorbbecsdk.__version__` 来自 Python 发行包 `pyorbbecsdk2`，`pyorbbecsdk.get_version()` 来自底层 Orbbec SDK。固件版本取自设备。出现库冲突或任务指定版本时再核对加载路径。[Python 包入口](../upstream/pyorbbecsdk/src/pyorbbecsdk/__init__.py) · [SDK 版本绑定](../upstream/pyorbbecsdk/src/pyorbbecsdk/pyorbbecsdk.cpp)

In the pinned Python wrapper, `pyorbbecsdk.__version__` is the wrapper distribution version. `pyorbbecsdk.get_version()` returns the native SDK version. Record device firmware separately. Check the loaded library path when diagnosing a conflict or verifying a required version.

纯资料/安装清单检查可读取包元信息，例如 `importlib.metadata.version("pyorbbecsdk2")`；它不能证明扩展库能加载。`import pyorbbecsdk`及`get_version()`会加载原生扩展和SDK，只在允许运行SDK的阶段执行，不能归入禁止SDK执行时的资料检查。

A documentation/install-manifest check may read package metadata, for example `importlib.metadata.version("pyorbbecsdk2")`; that does not prove the native extension loads. `import pyorbbecsdk` and `get_version()` load the native extension and SDK, so run them only when SDK execution is allowed and do not count them as a metadata-only check.

固定SDK README列出Windows 10+的x86/x64、Linux x64的Ubuntu 20.04/22.04/24.04、指定Jetson ARM64平台，以及M2/macOS 13.2测试记录。Python README列Windows x64、Linux x64/ARM64、Apple Silicon，以及Python 3.8–3.14；实际wheel仍须匹配目标解释器、ABI和平台。ROS 2 README列Foxy/Humble/Jazzy/Lyrical/Rolling，选定发行版后核对对应系统依赖和该驱动构建条件。

The pinned SDK README lists Windows 10+ x86/x64, Ubuntu 20.04/22.04/24.04 on Linux x64, specified Jetson ARM64 platforms, and M2/macOS 13.2 test records. The Python README lists Windows x64, Linux x64/ARM64, Apple Silicon, and Python 3.8–3.14; an actual wheel must still match the target interpreter, ABI, and platform. The ROS 2 README lists Foxy/Humble/Jazzy/Lyrical/Rolling; after choosing a distribution, check its system dependencies and this driver's build conditions.

这些是各软件的文档平台声明，不是“每个型号 × 每个接口 × 每个平台”的已验证组合。GMSL还需要[精确BSP/内核/载板支持包](tasks/gmsl.md)；Windows原生、WSL2、macOS、Linux x86、RK3588与Jetson的安装和数据链路分别验证。具体环境操作见[安装指南](tasks/environment.md)。

These are each software's documented platform declarations, not verified "every model × every interface × every platform" combinations. GMSL also needs an [exact BSP/kernel/carrier support package](tasks/gmsl.md); validate installation and data paths separately for native Windows, WSL2, macOS, Linux x86, RK3588, and Jetson. See the [installation guide](tasks/environment.md) for concrete environment steps.

Physis 257g/157g的[公开产品规格](tasks/physis.md)另列，接口为GMSL2，不能套用上表Gemini的固件、驱动或launch。当前已收录规格原图与转写，具体SDK/固件/BSP和操作资料仍需补齐；没有将Physis加入已确认的软件使用组合。

Physis 257g/157g are listed separately in the [public product specifications](tasks/physis.md). Their interface is GMSL2, and the Gemini firmware, driver, or launch files above do not apply to them. Specification images and transcriptions are collected, but the concrete SDK/firmware/BSP and operating material still need to be completed; Physis has not been added to any confirmed software-use combination.

<a id="upgrade-for-a-symptom"></a>

## 这个故障该升级固件还是 SDK？ / Will a firmware or SDK upgrade fix this symptom?

从故障发生时的**确切型号、已读回的固件、实际加载的原生 SDK、操作系统、连接方式和触发条件**出发。使用 Python 或 ROS 2 时另记 wrapper 版本及其自带或加载的 SDK。查[发布记录和变更列表](retrieval.md)，按症状、API/日志关键字搜索；上游 issue 可帮助定位，应展开对应版本发布说明，核对机型、方向、格式、分辨率与平台。输出修复所属组件、已记载修复的版本、配套最低版本、依据和同条件复验方法。

- **有明确固件修复。** Gemini 435Le 启用 **1280×800 硬件 Depth-to-Color** 后失去响应，公开表在**固件 v1.3.11** 记载修复，同一行的最低原生 SDK 为 **v2.5.5**。若现场是 v1.3.6 且 SDK 已达要求，可建议采用包含此修复的适配固件；升级后读回版本，以相同 profile 重新启停硬件 D2C，并检查彩色和对齐深度帧。该版本还调整了 Dimensioning 模式默认精度单位，依赖该模式的程序需读回单位。[435Le 固件原始条目](../upstream/github-history/OrbbecFirmware/firmware/Gemin435Le-Firmware-v1.3.11.md)
- **有明确 SDK 修复。** macOS 上深度分辨率高于 848×480 时启用 `FalsePositiveFilter` 可能崩溃，SDK **v2.10.6** 发布说明列为已修复。升级应用实际加载的 SDK 和匹配的扩展，再用相同分辨率和滤波器检查连续输出。这个条目没有要求更换相机固件。[SDK v2.10.6](../upstream/github-history/OrbbecSDK_v2/releases/v2.10.6.md) · [原始案例](https://github.com/orbbec/OrbbecSDK_v2/issues/187)
- **只有相似症状或开放讨论。** 335Le 网口可枚举但没有 RTP 负载，先区分 GVCP 控制、相机网口是否有数据包、SDK 是否收到首帧；原 #211 的维护者针对固件 1.6.00 建议升级 1.8.10、重新上电，配合 SDK/ROS 2 wrapper 2.9.3 或以上复测并检查同网段。原帖未给出复测结果，应表述为建议验证的组合。Femto Bolt v1.1.3 外参旋转矩阵异常的用户报告也没有提供已发布的修复版，可先校验原始外参、方向和几何误差。[335Le 原始建议](https://github.com/orbbec/OrbbecSDK_ROS2/issues/211) · [335Le 网络诊断](ros2.md) · [Femto Bolt 标定核验](tasks/firmware-release-notes.md#femto-calibration-readonly)

**English.** Match the failure signature to a shipped change and check the minimum companion SDK. For a 435Le that becomes unresponsive with 1280×800 hardware D2C, the firmware v1.3.11 row documents the fix and SDK v2.5.5 minimum. For a macOS crash when enabling FalsePositiveFilter above 848×480, SDK v2.10.6 documents the fix. If the installed version already includes the fix, return to the original reproducer and verify the loaded library, configuration and first failing stage. Describe the customer's outcome as confirmed only after the same request produces valid data on that system.
