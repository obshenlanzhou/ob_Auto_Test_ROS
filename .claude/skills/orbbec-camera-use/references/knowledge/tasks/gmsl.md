# GMSL 识别、支持包匹配与部署

入口：[连接与多机](../connections-multicamera.md)。支持组合见 [gmsl-support.json](../../manifests/gmsl-support.json)，固定公开提交 `931a2d2414a0ac1afc959c6b125b2208c153d235`。矩阵从实际安装脚本及包内容提取；没有把文档中不同列做笛卡尔积。

Entry point: [Connections and multi-camera](../connections-multicamera.md). Supported combinations are in [gmsl-support.json](../../manifests/gmsl-support.json) at pinned public commit `931a2d2414a0ac1afc959c6b125b2208c153d235`. The matrix is extracted from actual install scripts and package contents; different documentation columns were not combined as a Cartesian product.

## Jetson MIPI 平台驱动（MIPI platform driver）：安装、无视频节点与源码定位

If Jetson exposes no GMSL video nodes, start with the [camera's physical mode and link](#gmsl-transport-mode). Then use the [English driver quick start](../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md) to check the carrier, deserializer, and port, and match the running kernel and JetPack/L4T in section A. For a custom carrier, follow the versioned BSP patch links in the table and search for `orb_probe` or the paths in `diff --git` to locate the device tree and deserializer driver source.

| 当前问题 | 先查哪里 |
|---|---|
| Jetson 接上 GMSL 相机后没有视频节点，或 SDK / ROS 2 枚举不到相机（no video nodes） | 先查[相机实体拨档与物理链路](#gmsl-transport-mode)，再从[中文驱动快速指南](../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide_CN.md)核对载板、解串板及端口，并按下方 A 匹配运行内核与 JetPack/L4T。 |
| 需要安装公版驱动 | [支持包矩阵](../../manifests/gmsl-support.json)给出各包的来源、哈希和板卡组合。使用客户已有的匹配包或按矩阵下载；在 B 节核对对应安装脚本。 |
| 公版没有当前载板和 BSP 的完整安装器（unsupported package combination） | 先按[目标 BSP 适配流程](gmsl-adaptation.md#gmsl-port-overlay)分别核查 overlay、相机模块和 NVIDIA 依赖。若只有 overlay 缺失，先编译 DTBO 并核验可用模块；型号需加载后才能读取时，先检查是否有经验证的可回退发现候选。 |
| 适配 ADLINK RQX-59G、Jetson AGX Thor 或 Orin 32GB（carrier bring-up） | 从[板级适配指南](gmsl-platforms.md)选择载板厂商 BSP、I/O 控制、解串器和实际 CSI/VC 检查点，分别验证启动加载和取流。 |
| 驱动已加载，要识别单台或多台相机、验证取流或定位串路（GMSL enumeration, simultaneous capture） | 走[相机身份与取流](gmsl-capture.md)。需要主机触发时再查[同步模式、单一触发所有者与读回](gmsl-synchronization.md)。 |
| 自定义载板要改设备树、核对探测函数或解串器实现（device tree / driver source） | 驱动代码以 BSP 补丁收录。按目标 JetPack 查看 [6.0](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.0/nvidia_orin_platforms_6.0_v1.2.21.patch)、[6.2](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.2/agx_orin_devkit_6.2_v1.2.16.patch) 或 [7.2](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch)。可在包内检索函数名（如 `orb_probe`），或在对应补丁中查 `diff --git` 后的源文件名，结合[新载板适配流程](gmsl-adaptation.md)核对 CSI 连接和 overlay。构建还需与目标版本相符的 BSP 源码与工具链。 |

<a id="gmsl-transport-mode"></a>

### 双接口相机 USB/GMSL 切换与不识别 / USB–GMSL mode switching and enumeration

先读铭牌确认准确型号及硬件版本。换接前停止取流，按型号确认目标接口、线缆、供电和有无实体拨档，再给相机上电。现场未看到拨档位置时记录为未知。 / Stop capture and check the exact model and revision, cable, power and any physical switch before powering the camera on in the new mode. Record an unobserved switch position as unknown.

<a id="gemini-335lg-338lg-switch"></a>

#### Gemini 335Lg / Gemini 338Lg USB–GMSL 拨档 / U/M switch

顶部 8-pin 同步口旁的实体拨档，USB Type-C 置 `U`，FAKRA‑Z GMSL2（MIPI）置 `M`。规格书标注默认 GMSL，以现场档位为准。 / Physical switch beside the top 8-pin sync port: `U` for USB Type-C, `M` for FAKRA-Z GMSL2. The datasheet lists GMSL as the default.

[中文 V1.2 §1](../../upstream/manuals/manual-92ce28a2221ca1cd/page-0008.md) · [English V1.2 §1](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0009.md) · [U/M 原图 / switch drawing](../../upstream/manuals/manual-50fb75c4a943d9fd/page-0014.md)

<a id="gemini-345lg-connections"></a>

#### Gemini 345Lg USB–GMSL 接线与密封 / Connections and port seal

USB Type-C 或 FAKRA-C GMSL2。走 FAKRA 时，按规格书要求保持 USB 口密封。所核接口章节未给出 `U/M` 拨档。 / USB Type-C or FAKRA-C GMSL2. Keep the USB port sealed when using FAKRA. No switch setting is documented in the interface section.

[中文 V2.1 §3.3](../../upstream/manuals/manual-35e9d9a8397ed35c/page-0017.md) · [English V2.2 §3.3](../../upstream/manuals/manual-2c41b6956d71fbdf/page-0013.md)

<a id="gemini-305g-connections"></a>

#### Gemini 305g USB–GMSL 接法与 USB 用途 / Connections and USB use

FAKRA-Z GMSL2 或 Type-C USB 3.0/2.0。英文 V1.0 规格书将 USB 定位于初始评估和配置，未规定 `U/M` 拨档或双线优先级。 / FAKRA-Z GMSL2 or USB 3.0/2.0 Type-C. The V1.0 datasheet describes USB for initial evaluation and configuration and does not specify physical switch positions or cable priority.

[英文 V1.0 USB 用途](../../upstream/manuals/manual-d5fe33370f40678e/page-0010.md) · [English GMSL diagram](../../upstream/manuals/manual-d5fe33370f40678e/page-0019.md) · [中文规格书](../../upstream/manuals/manual-546c7a68a0d7e1f0/index.md)

<a id="gemini-309g-connections"></a>

#### Gemini 309g USB–GMSL 接法待核 / USB and GMSL connection evidence

官方同步总表列 USB/GMSL，SDK 有 USB PID `0845`。同步指南的 USB 接线节未给出该型号步骤。根据实机端口和专用说明确认切换方式。 / The official sync overview lists USB/GMSL and the SDK lists USB PID `0845`. The per-model USB instructions do not cover 309g. Verify the connector and switching procedure for the unit.

[同步总表 / sync overview](../../upstream/Multi-Device-Synchronization-Example/README.md) · [接线章节 / connection guide](../../upstream/Multi-Device-Synchronization-Example/docs/Gemini301Series.md) · [SDK USB 规则 / USB rules](../../upstream/OrbbecSDK_v2/scripts/env_setup/99-obsensor-libusb.rules)

<a id="gemini-301g-dabai-al-connections"></a>

#### Gemini 301g / DaBai AL USB 枚举与 GMSL 接法 / USB and GMSL evidence

驱动资料确认 GMSL，SDK USB 规则分别列 PID `0843` 与 `0A13`。USB 规则可辅助核对枚举，硬件接口和切换步骤仍需对应型号及版本的资料或实机确认。 / The driver documents GMSL, and SDK USB rules list PIDs `0843` and `0A13`. Use these as enumeration clues and confirm the physical interface and switching procedure for the hardware revision.

[MIPI 驱动快启 / GMSL quick start](../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md) · [SDK USB 枚举规则 / USB rules](../../upstream/OrbbecSDK_v2/scripts/env_setup/99-obsensor-libusb.rules)

#### GMSL 仍不识别 / GMSL device still missing

<a id="gmsl-probe-first-failure"></a>

驱动已加载但没有目标 GMSL 视频节点时，先核对运行中的设备树、绑定的解串器驱动和预期端口拓扑。开机后遇到 SerDes I²C 探测错误（例如 `-121`）或找不到串行器时，将实际绑定的芯片和总线与已确认的物理板卡对照。若发现板卡或芯片不符，先纠正候选和启动配置。相符后再检查相机模式、实际端口、FAKRA、PoC、链路锁定与串行器响应。单条 I²C 错误只能定位失败阶段。记录修复前后相同端口的探测、实际节点、目标序列号、GMSL UID 与新取得的帧。 [MIPI 驱动快速指南 §17.4](../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md) · [身份确认与取流](gmsl-capture.md#gmsl-select-by-serial)

When modules load without the expected video nodes, compare the live overlay and bound deserializer topology against the confirmed board. For a matching topology, check the camera mode, port, cable, PoC power and link lock. Then check probe logs, enumerate the target by serial and live GMSL UID, and verify the requested frames. For the reverse direction, use [USB enumeration after switching from GMSL](../troubleshooting/usb-connection.md#usb-after-gmsl).

<a id="gmsl-board-identity"></a>

## A：识别与匹配

从当前目标机采集 BSP、内核、活动槽、基板型号及 live device-tree compatible。缺少外接板信息时，查当前 sysfs 已暴露的适配器、设备绑定和固件清单。把能复核的型号、节点或兼容字符串与板厂的实际拓扑对照。空白基线的未启用节点、预置 overlay 和基板信息都可能只反映系统配置。记录哪些字段能据此确认。芯片读回应使用厂家文档确认的具体总线、地址与操作，且相关资源空闲。 [工位的芯片读回条件](gmsl-deployment.md#fg12-chip-id)

进一步核对外接解串板型号/修订、芯片及端口、相机序列号/固件和 metadata 布局。客户提供的板卡标签、硬件清单或同机成功记录可与当前证据交叉核对。外接解串板身份未知时，先按[未知板识别流程](#gmsl-stock-board-discovery)问客户型号或丝印，同时核对实机和公开资料。已知板卡和 BSP 缺少精确公版安装包时，按[目标 BSP 源码与 overlay 适配](gmsl-adaptation.md#gmsl-port-overlay)核对源代码、内核配置、模块 ABI 和设备树拓扑，再走[本地候选验证](gmsl-deployment.md#local-candidate)。

On a stock image, start with live board, firmware and BSP information, then compare exposed device bindings with vendor topology descriptions. Check a customer-supplied label, inventory or matching deployment record if available. If the external adapter is unidentified, ask for its name or board marking at the start and continue the checks in parallel. When a prebuilt package is unavailable, qualify a local build against the actual BSP and topology.

### 第三方载板身份与驱动兼容性 / Third-party carrier identity and driver compatibility

[工具](../../runtime/gmsl.py)的 `collect` 仅读取系统元信息文件，不调用 SDK、打开视频设备或加载模块。它不能自动证明载板、解串板与相机型号；根据实际板卡标签、接线与固件补齐身份，不从 AGX Orin CPU 名称推断第三方载板兼容。核对实际 L4T、架构和厂商支持的板级组合，分别记录运行内核 release 与候选模块的 vermagic。两者的 release 字段不同时，按[目标机 ABI 核查](#gmsl-module-abi)取得兼容性证据。型号不在最低驱动版本表内时保留未知。

The [tool](../../runtime/gmsl.py)'s `collect` subcommand reads system metadata files only: it does not call the SDK, open video devices, or load modules. It cannot prove the carrier board, deserializer board, or camera model by itself; supply identity from physical board labels, wiring, and firmware, and do not infer third-party carrier compatibility from an AGX Orin CPU name.

Check the target L4T release, CPU architecture and vendor-supported board combination. Record the running kernel release and candidate vermagic separately. If their release fields differ, [qualify the candidate against the target ABI](#gmsl-module-abi). Treat the minimum driver version as unknown for a camera absent from the model table.

<a id="gmsl-stock-board-discovery"></a>

### 空白系统与未知外接板分别推进 / Progress on a stock image with an unidentified external board

把证据分为已确认的平台/BSP、当前驱动/启动状态、尚未知的外接板和线路。模组/基板的 `compatible` 可以确认平台候选，不能确认外接解串板。live DT 中禁用的 MAX9296/MAX96712 节点、盘上 DTBO 或未绑定的模块只说明镜像包含这些配置，不能证明对应芯片在场；没有 I²C client 也不能证明板卡不存在。

Separate confirmed platform/BSP facts, current driver/boot state and unresolved external hardware. Module/carrier `compatible` strings narrow the platform, not the external deserializer. Disabled DT nodes, stored overlays and unbound modules describe image contents, not attached silicon. Missing I²C clients do not prove the board is absent.

1. **先问客户一项。** 外接解串板身份未知时，问「相机同轴线插到的那块板，有型号或厂商名称吗？不知道名称的话，拍一张能看清丝印和 REV 的照片也可以。」有型号时按实物修订和公开资料核对。询问后继续现场检查与资料检索，客户暂时答不了也能推进。
2. **同时收集现场证据。** 核对启动项、live DT 和 sysfs 绑定。没有目标 I²C client 时，转向已暴露的适配器与设备、可见标签、端口及连接标识。按[公开矩阵](../../manifests/gmsl-support.json)列出候选的板型、芯片、BSP、驱动和 overlay，分别记录支持证据、冲突和未知项。当前 BSP 和客户指定的目标 BSP 分别核对。
3. **型号拿不到时，逐个排除候选。** 优先选择能区分候选的检查。定点芯片读回应有实际总线、地址、资源归属和厂商支持的只读步骤。同芯片的不同板仍需核对端口、CSI/VC 和控制线。外接拓扑未明时，完成[不依赖板型的公开源码/BSP 检查](gmsl-adaptation.md#gmsl-independent-source-check)。
4. **满足条件再逐个实测。** 在少量剩余候选中，只有实际拓扑、电气条件、BSP/ABI、操作授权和回退方法都已核实的候选才进入加载验证。保存同一起点，每次只替换一个候选，按相同命令检查解串器绑定、目标相机身份和新帧。失败后记录首个差异并恢复基线，复核后再试下一个。按客户任务验收每台相机的真实帧和文件读回。
5. **当前只能推进到哪一步，就交付该步证据。** 若仍无法核实加载条件，保留已排除项、已完成的源码检查，以及一个能改变选择的现场检查或最小缺项。无目标链路可读时注明具体缺证，已有 USB 视频节点单独记录。

1. **Ask one question early.** If the external adapter is unidentified, ask for the name or manufacturer of the board that the coax cables plug into. A photo showing its printed markings and revision is enough to start. Verify any name against the actual revision and public documentation. Continue live and public-source checks while the customer looks for this information.
2. **Collect live evidence in parallel.** Compare the boot entry, live device tree and sysfs bindings. When no target I²C client is exposed, use visible adapters and devices, labels, connectors and cabling. List public candidates by board, chip, BSP, driver and overlay. Record evidence, conflicts and unknowns for each, and track the running and requested BSPs separately.
3. **If no model name is available, eliminate candidates one by one.** Choose a check that distinguishes the current candidates. Chip ID reads require the actual bus, address, resource ownership and a vendor-supported read-only procedure. Boards with the same chip can differ in ports, CSI/VC and control lines. Continue the [independent public source/BSP checks](gmsl-adaptation.md#gmsl-independent-source-check).
4. **Run reversible trials for qualified candidates.** Verify the actual topology, electrical requirements, BSP/ABI, authorization and recovery route before testing any remaining candidate that changes the system. Start from the same baseline, change one candidate at a time, and check the binding, target camera identity and new frames with the same commands. After a failed trial, record the first difference and verify recovery before continuing. Verify live frames and file readback for every requested camera.
5. **Deliver progress through the last confirmed stage.** If the prerequisites for a reversible trial still cannot be checked, report which options were eliminated, completed source work and one discriminating field check or missing fact. Document unavailable GMSL link evidence and record any USB nodes separately.

准备离线计划时，使用上面的板卡身份与兼容性检查补齐 `collect` 的结果。

```bash
python3 runtime/gmsl.py collect > snapshot.json
python3 runtime/gmsl.py plan --snapshot snapshot.json --request request.json > plan.json
```

安装包中的路径为 `references/runtime/gmsl.py`。离线测试可用 `collect --root SNAPSHOT_ROOT`；文件树沿用系统相对路径，另以 `snapshot-machine` 提供架构，缺失时不会借用测试主机信息。

`request.json` 示例（只示范字段，须替换为实际组合）：

```json
{
  "platform": "jetson_agx_orin_devkit",
  "adapter": "fg96_8ch",
  "deserializer": "MAX9296",
  "overlay_variant": "standard",
  "driver_variant": "full",
  "camera_models": ["Gemini 335Lg"],
  "identity_confirmed": false
}
```

`identity_confirmed` 表示已经核对实际载板/解串板/固件所需数据布局；不能让模型为凑匹配自动填 true。`nomtd` 在不同文档的说明有歧义，须核对实际固件与数据布局后明确选择，不能仅按机型推断。

审查驱动包时，逐项对照[部署包、L4T 与目标内核 ABI 的匹配条件 / deployment package, L4T and target kernel ABI](gmsl-deployment.md#gmsl-deployment-preconditions)，保存不一致字段及其证据。

显式填写的 `deserializer` 须与矩阵一致。已有请求可以只填已确认的 `adapter`，由组合提供对应芯片。双系统先按[槽位盘点](gmsl-deployment.md#dual-system-slots)确定运行系统与启动目标。仅需验证 FG12 解串板时，走[芯片 ID 读回](gmsl-deployment.md#fg12-chip-id)，此步骤支持未接相机的板。

When supplied, `deserializer` must agree with the selected adapter entry. For dual-system targets, [inventory the slots](gmsl-deployment.md#dual-system-slots). To verify an FG12 board alone, use [chip ID readback](gmsl-deployment.md#fg12-chip-id) with or without cameras attached.

Read the plan status before staging. `missing_information` lists unresolved inputs. `adaptation_required` means the public catalogue has no installer for the confirmed carrier, adapter, variant and L4T combination. Continue with the [local-candidate workflow](gmsl-deployment.md#local-candidate). `abi_check_required` asks for a target ABI check. `blocked` lists the conditions that prevent deployment. A `matched_candidate` is ready for package preparation and still needs deployment and device validation.

| 结果 | 含义 |
|---|---|
| `missing_information` | 缺失身份或系统信息，列出所缺字段。身份字段另返回 `identity_evidence_to_check` |
| `adaptation_required` | 公版矩阵缺少该载板、解串板、变体和 L4T 的组合，列出同板已有 L4T 版本，在已授权资料中核对同板同 BSP 的本地候选，或继续源码适配 |
| `abi_check_required` | 本地候选包，或已登记的 FG12 发行字符串差异，需到目标 Jetson 上核查 ABI |
| `blocked` | 芯片型号、内核、架构、最低版本或包一致性等条件不满足，列出具体原因 |
| `matched_candidate` | 可以准备精确对应的候选部署包；尚未安装或实机通过 |

当前矩阵记录 3 个包、28 个脚本组合，其中 14 个的归档结构检查一致。JetPack 6.2 的实际包为驱动 1.2.16，不能按说明中的推荐值冒充 1.2.21；Gemini 301g/309g 的最低版本为 1.2.17，因此该包不匹配。JetPack 7.2 脚本预期 `6.8.12-1021-tegra`，包内模块的 vermagic 为 `6.8.12-tegra`。已登记 FG12 标准组合以目标 ABI 核查处理这个差异。thin/obcam 路线还需用户态控制器交付物。

<a id="gmsl-module-abi"></a>

### 驱动包与目标内核的 ABI 核查 / Kernel module and driver package compatibility

先用目标机证据判定可信预编译候选能否复用。ZIP 名称、目录名和 vermagic 的 release 字段只用于定位差异。对来源、板卡和 BSP 已核合的候选，在下载构建源码前核对归档及成员哈希、ELF 架构、内核配置、vermagic 其余标志、模块符号版本 CRC 和依赖链。检查通过后复用原模块，按授权完成部署预检、正常加载、启动读回和真实取流。只缺适配的 DTBO 时，单独编译和验证 DTBO。证据不全时先补读目标配置、符号表或依赖；已确认候选不兼容且缺少合格替代物时，按实际受影响的模块和依赖选择构建范围。

Qualify trusted prebuilt modules on the target before downloading build sources. Treat the archive name, directory name and vermagic release field as clues. Check archive and member hashes, ELF architecture, kernel configuration, remaining vermagic flags, symbol CRCs and dependencies. Reuse qualified modules and verify normal loading, boot and capture. Build only the DTBO if the modules pass and the board overlay is the missing artifact. Resolve missing evidence before rejecting a candidate. Build the affected modules and dependencies when a qualified replacement is unavailable. [Linux module versioning](https://docs.kernel.org/kbuild/modules.html#module-versioning)

For the pinned FG12-16CH full driver on JetPack 7.2 / L4T 39.2.0, run the following on the intended Jetson when `plan` reports `abi_check_required`. It verifies the archive and checks the running kernel configuration, module metadata, imports, exports and consumers. A passing report produces a deployment candidate. The deployer repeats the ABI check before file changes. Complete normal loading and the post-boot hardware checks on the intended platform.

```bash
python3 runtime/gmsl.py abi-check --request request.json --archive DRIVER.zip > plan.json
```

FG12-16CH 现场使用公版 v1.2.21 在 `6.8.12-1021-tegra` 上普通加载并重启成功。判断依据包括 `CONFIG_MODVERSIONS`、目标符号 CRC、整套候选模块与现有依赖、本次启动和实机数据。可用范围为有上述证据的 BSP 与归档组合。公版矩阵未登记但有可信的同板同 BSP 模块时，可用未经改写的模块走[本地候选 ABI 核查](gmsl-deployment.md#local-candidate)。有实质不匹配时再换候选，或按[源码构建流程](gmsl-adaptation.md#41-现成包不匹配时建立客户工程的构建产物)生成所需产物。禁止改写 vermagic 或强制加载来掩盖不匹配。

匹配失败后按具体原因继续，不把“现成包不适用”直接解释成相机任务无法完成：

Table: known condition → next step. A failed match is handled by its specific cause; "the existing package does not apply" must not be read as "the camera task cannot be completed."

| 已知条件 | 后续路径 |
| --- | --- |
| 未登记的载板与 L4T 组合 | 按[板级适配流程](gmsl-adaptation.md)取得目标模块和 overlay，走[本地候选入口](gmsl-deployment.md#local-candidate)。 |
| 包内模块与目标内核发行字符串不同 | 先核查目标 ABI。已登记公版组合用原 ZIP；其他有可信同板同 BSP 文件的组合走[本地候选](gmsl-deployment.md#local-candidate)。按具体核查结果选择复用、补证据或换候选。 |
| 包版本低于该型号最低驱动要求 | 取得满足要求的实际源码/发行物并核对型号差异；README推荐版本不能替代包内版本。 |
| 明确要求obcam-thin但没有用户态控制栈 | 补齐该型号、解串器和版本的控制器及启动流程。原文明确thin不在内核配置相机/SerDes，节点或格式枚举成功不证明能产流。任务允许full路径时可另选已匹配的full组合；不能静默改变客户指定路线。 |
| 活动分区已挂载但不是当前根分区 | 使用部署器的明确挂载点选项并核对身份；分区未挂载时先完成目标系统的挂载准备，不把这一准备条件归为缺少相机驱动。 |

原归档结构结果、目标 ABI 核查结果与部署后的硬件证据分别记录。Record archive structure, target ABI qualification and post-boot hardware evidence for each new candidate.

## B：准备、部署与读回

部署后的主机触发、相机同步模式和频率编码见[GMSL多机同步](gmsl-synchronization.md)。驱动文件安装成功不证明触发源、相机吞吐或物理曝光同步已通过。

After deployment, see [GMSL multi-camera synchronization](gmsl-synchronization.md) for host triggering, sync modes, and frequency encoding. A successful driver-file install does not prove the trigger source, camera throughput, or physical exposure synchronization has passed.

驱动 ZIP 单独作为平台依赖包，不重复塞进每个 Skill。离线使用先在可信联网环境按矩阵 URL 取得相同 SHA256 的包，再随系统依赖一起转移。源码仓库的构建产物可放在 `dist/dependencies/gmsl/`；仅有文档不能在干净系统离线完成全部依赖安装。

```bash
python3 runtime/gmsl.py verify-package --package-id jetpack-6.2 --archive DRIVER.zip
python3 runtime/gmsl.py stage --plan plan.json --archive DRIVER.zip --output prepared-driver
```

`verify-package` 检查 ZIP 与每个成员的大小/SHA256、成员集合、模块元信息和路径；它可核实一个存在版本冲突的包确为原归档，不会据此判定适合安装。`stage` 重新计算支持匹配，只接受无阻塞候选，输出原始安装脚本、`plan.json` 和 `runbook.json`；拒绝覆盖已有目录。工具本身不安装、不提权、不重启。

Run `verify-package` to check the ZIP and its members against the manifest, then `stage` a matched package into a new directory to obtain the install script, plan, and runbook. Follow the [deployment and recovery guide](gmsl-deployment.md) for the read-only preflight, authorized apply, and file readback. After reboot, confirm the running kernel and loaded module, then capture RGB and depth frames from the identified cameras.

部署使用[执行与恢复入口](gmsl-deployment.md)，同时核对生成的runbook及[官方快速指南](../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md)：

1. 核对准确的脚本及所有目的路径，保留原始 `/boot`、相应模块、设备树与启动配置，确认可用的恢复入口。JetPack 6.0 脚本会替换内核 Image；6.2 的此脚本没有该操作，不混用恢复假设。另核对[Jetson-IO辅助程序](gmsl-jetson-io.md)：活动启动分区可能另行挂载，当前`/boot`的备份不能自动覆盖它。
2. 在有系统修改授权与维护窗口的目标机上，先运行`gmsl_deploy.py`只读检查，再按任务要求使用`--apply`。执行器绑定脚本源行，应用精确登记的两处条件修订并逐项读回；`vendor_install_argv`是原命令参考，不是推荐绕过检查的入口。辅助命令退出0仍须核对复制后的文件、权限、模块哈希、启动项与depmod结果。
3. 重启后重新采集系统信息，读回实际内核、已加载模块版本及链路。FG12 按[板级流程](gmsl-deployment.md#fg12-chip-id)读四颗解串器 ID。有相机时按相机标识和所需流验证实际负载，多机任务补做并发采集。
4. 按 [多机任务](multi-camera.md)检查各机流与同步证据。失败时使用保存的文件和启动项恢复，不反复覆盖同一安装。

本仓库已离线核验3份真实归档，并对结构一致的组合完成文件动作与Bash对照。执行器支持活动根分区布局，也可用`--active-boot-root`明确选择已经挂载、核对身份的另一活动分区；两处boot与独立/usr模块树分别纳入文件部署和失败恢复。挂载尚未就绪时仍拒绝，不自动挂载或卸载。新分区路径只有离线证据，原生辅助程序、重启和取流仍未完成验收，不能写成B层已通过，详见[部署说明](gmsl-deployment.md)。

### 文件层备份、部署后记录与恢复

[文件状态工具](../../runtime/gmsl_transaction.py)提供独立备份和恢复路径。默认保护范围为整个 `/boot` 和计划指定内核的 `/lib/modules/<kernel>`；备份保留实际文件字节、符号链接及mode/uid/gid/mtime，不依赖安装脚本中可能已经陈旧的 `.orig` 文件。Linux合并目录的 `/lib -> usr/lib` 或 `/usr/lib` 按目标根目录解释，范围内部的链接保留原文而不跟随。

The [file-state tool](../../runtime/gmsl_transaction.py) provides a separate backup and restore path. Its default protected scope is all of `/boot` plus `/lib/modules/<kernel>` for the kernel named in the plan. It preserves actual file bytes, symlinks, and mode/uid/gid/mtime, and does not depend on possibly stale `.orig` files from installers. Merged `/lib -> usr/lib` or `/usr/lib` directories are resolved within the target root; symlinks inside the scope are preserved rather than followed.

`--root`必须显式指定本次操作的目标根目录；临时树验证使用测试目录，实际目标系统使用其根目录并具备相应文件访问权限。它不建立SSH连接，也不替用户选择主机。只在目标目录由本次维护独占、没有并行安装器/包管理器修改时操作。

```bash
python3 runtime/gmsl_transaction.py backup \
  --root /path/to/target-root --plan plan.json --output /path/to/backup-unique

# 已完成本次授权部署并核对具体改动后，记录磁盘上的真实状态：
python3 runtime/gmsl_transaction.py record-after \
  --root /path/to/target-root --backup /path/to/backup-unique \
  --output /path/to/after-install.json

# 先查看恢复差异；此命令不写目标文件：
python3 runtime/gmsl_transaction.py restore \
  --root /path/to/target-root --backup /path/to/backup-unique \
  --after /path/to/after-install.json

# 本次任务明确要求恢复且差异已核对时，才添加 --apply：
python3 runtime/gmsl_transaction.py restore \
  --root /path/to/target-root --backup /path/to/backup-unique \
  --after /path/to/after-install.json --apply
```

工具重新计算支持匹配，并绑定计划、支持矩阵、根目录真实路径/设备号/inode及可读的machine-id哈希。备份内容按SHA256保存，写入和目录发布会请求同步到文件系统。已有输出、输出与保护树重叠、损坏内容、硬链接、扩展属性/ACL或特殊文件会拒绝，不能通过删除检查项凑通。恢复范围是上述文件状态；它不提供完整磁盘镜像或跨机器恢复。

`record-after`只记录实际文件状态，不证明安装正确。仍须将指定模块、Image和设备树的安装后SHA256与匹配归档逐项对照，并检查启动项。四个精确版本的`config-by-hardware.py`调用链现已按公开源码核对，但目标机的实际包、活动APP分区、工作目录及挂载行为仍须确认，不能仅凭当前根目录的文件快照宣布部署通过。

恢复前，当前完整保护树必须与安装后记录一致；发现新增、删除或修改会在主动写入前拒绝。不要为绕过这一拒绝重新记录不明改动，以免覆盖其他任务。允许恢复时只处理差异，文件/链接通过同目录临时对象替换，完成后再逐项验证原始状态。

多个文件的恢复不是全局原子操作。中断或失败返回 `partial_restore`，保留已完成动作和失败位置；先核对实际文件和失败原因。确认变化仅来自本次恢复、且仍由本任务独占后，可另外保存新的状态记录再继续；保留原安装后记录和失败回执。工具不加载模块、不重启，也不恢复正在内存中运行的驱动；重启后的内核、模块及相机数据必须另行验证。

### 同一文件系统换根路径后的恢复

默认仍拒绝根路径或设备号变化。救援时同一文件系统已由操作者挂到另一根路径，可显式使用`--relocated-root`预览，再按任务要求添加`--apply`。该模式仅放宽根路径和设备号：根及保护目录的inode、相对物理路径、非空machine-id哈希、计划/矩阵和完整after文件状态仍须匹配。复制目录或重建保护目录通常会改变inode并被拒绝；缺失、空或未初始化machine-id也会拒绝。

```bash
python3 runtime/gmsl_transaction.py restore \
  --root /path/to/rescue-root --backup /path/to/backup-unique \
  --after /path/to/after-install.json --relocated-root
```

回执同时显示原始与当前根/保护目录绑定，原备份和after记录不被改写。此模式不挂载磁盘，也不证明磁盘镜像克隆的唯一身份；必须由操作者确认这是本次目标文件系统。若已完成原因核对的部分恢复需要新after记录，`record-after --relocated-root`保留对原备份的绑定并另记当前捕获位置。迁移根目录、漂移拒绝和部分恢复续接已通过临时文件树测试；实际救援介质、重启和取流未验收。

### 已挂载的另一启动树与独立/usr模块树

文件事务可显式增加两类范围。`--active-boot-root /mnt/active-app`保护该分区目录下的`boot`；`--include-usr-modules`补充同一内核的`/usr/lib/modules/<kernel>`，若它与/lib合并则不重复备份。此处的绝对路径始终在`--root`内解释：例如`--root /target/rootfs`时，前者对应`/target/rootfs/mnt/active-app/boot`。

必须先由任务输入和已核对的分区/挂载身份确认所选目录。工具只读写文件，不发现、挂载或认定某块盘就是活动APP；参数名称本身不是身份依据。以下示例用于已经挂载并确认归属的文件树：

```bash
python3 runtime/gmsl_transaction.py backup \
  --root /path/to/target-root --plan plan.json --output /path/to/backup-unique \
  --active-boot-root /mnt/active-app --include-usr-modules

python3 runtime/gmsl_transaction.py record-after \
  --root /path/to/target-root --backup /path/to/backup-unique \
  --output /path/to/after-install.json \
  --active-boot-root /mnt/active-app --include-usr-modules

# 默认只预览；本次任务已要求恢复且差异核对后，才加 --apply。
python3 runtime/gmsl_transaction.py restore \
  --root /path/to/target-root --backup /path/to/backup-unique \
  --after /path/to/after-install.json \
  --active-boot-root /mnt/active-app --include-usr-modules
```

新模式的备份记录使用schema 2并保存`scope_options`；不带这些选项时继续兼容原schema 1。记录和恢复都须重复原参数，工具不会从备份里默默增加允许写入的路径。重复/重叠范围、被替换的boot目录、任一保护树在记录后的漂移都会拒绝恢复；迁移根目录模式仍要求逻辑范围和各目录身份一致，不能借它任意换挂载位置。

多文件系统恢复不是原子操作。先检查所有范围的状态与待写入位置的权限，再逐项恢复。文件操作持有已核对保护目录的句柄，并在每步检查其路径绑定；观察到目录被替换时停止，不把后续写入转到替换后的目录。仍须保持独占维护。中途失败的`partial_restore`回执给出已完成动作和失败位置，保留原备份与现场，再按已核对原因续接。三个独立临时文件系统已验证内容、权限、所有者、时间及漂移拒绝；这不代表真实磁盘挂载、启动或救援介质通过。

部署执行器会自动把独立/usr模块树纳入备份和回执；手动处理其备份时，按`prepared.json`中的`transaction_options`重复相应参数。另一活动分区须使用部署器的`--active-boot-root`通过身份与现有挂载检查；它负责辅助程序协调和两处boot读回。独立文件工具的备份不代替这些检查，不据此直接运行原安装脚本。尚未挂载的分区仍在写入前拒绝。

## C：无支持组合的适配

按[新载板适配流程](gmsl-adaptation.md)把客户线路表映射到驱动、解串器、VC/CSI及设备树，生成实际工程补丁，完成匹配BSP的编译、部署读回与客户数据链路验证。已有官方第16章提供参考步骤，不能只交付一份适配提案就称功能完成；未知引脚、地址和拓扑仍须取得目标依据，不猜值安装。

Map the customer wiring table to the driver, deserializer, VC/CSI, and device tree using the [new carrier-board adaptation flow](gmsl-adaptation.md), produce an actual project patch, and complete a matching-BSP build, deployment readback, and customer data-path validation. Official chapter 16 gives reference steps, but an adaptation proposal alone is not a completed function; unknown pins, addresses, and topology still need target evidence rather than guessed values.

硬件设计先读 [Gemini 335Lg参考连接与供电条件](gmsl-hardware.md)，再按需查看 [英文逐页手册](../../upstream/manuals/manual-1c6440608bb87ce5/index.md)、[中文逐页手册](../../upstream/manuals/manual-5096f98d60741e70/index.md)及原PDF。两份共8页原图已核对参考连接关系；实际载板、I2C地址表示法、电平和时序仍需目标资料，不能外推其他相机型号。同步配置参见 [ROS 2 GMSL 示例](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/gmsl_multi_camera_sync/README.md)，示例端口必须按实际拓扑改写，不统一使用 `/dev/video0` 或放宽所有节点权限。
