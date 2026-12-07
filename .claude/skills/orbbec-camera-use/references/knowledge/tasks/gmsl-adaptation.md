# GMSL新载板的驱动与设备树适配

本页用于客户明确要求适配、但[A层匹配](gmsl.md)未找到可直接安装支持包的任务。目标是使客户指定相机、端口和流在其系统中实际可用；连接表、补丁和编译产物是中间结果。先复用已有同条件工程结论，再以客户实际硬件和BSP补齐差异，不重复研究已确认的问题。

依据已收录的[官方快速指南第16章](../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md#16-adapting-the-device-tree-for-non-reference-hardware)，固定提交为`931a2d2414a0ac1afc959c6b125b2208c153d235`。具体字段说明适用于该版本G300驱动及MAX9296/MAX96712参考路径；其他芯片、非Jetson平台或不同驱动实现须取得对应接口和目标BSP资料，不能改个compatible字符串就当完成移植。相机型号与最低驱动条件另查[公开矩阵](../../upstream/MIPI_Camera_Platform_Driver/README.md)及[包差异](gmsl.md)。

## 1. 固定任务和输入

记录客户工程的驱动/设备树Git提交、目标模块和载板修订、JetPack/L4T、运行内核、架构、工具链、相机型号/固件、解串器及其地址。编译主机与目标机分开；不能用编译主机的uname代替目标内核。取得目标载板原理图、实际启动设备树、现有有效启动项及恢复方式。仅有CPU或模组名称不足以确定线路。

把请求逐台写清：物理端口与逻辑相机身份、Depth/RGB/左右IR/IMU中需要的流、格式/尺寸/FPS、是否同时工作，以及需保留的其他相机和板载功能。吞吐、曝光同步及跨机空间对齐按[多机合同](multi-camera.md)分别定义。单路调通是定位步骤，不能替代完整客户请求。

离线环境应在进入开发前准备匹配的驱动源文件、平台补丁、BSP源码、工具链和构建依赖，并记录来源及哈希。本Skill保存参考文档与支持包元信息，不含完整NVIDIA内核源码或工具链；缺依赖时准确列出，不能在目标机临时混装另一个BSP。对已在运行的客户工程先保存可复现的构建基线及现有功能结果，再小步修改。

<a id="gmsl-independent-source-check"></a>

### 外接板未知时先完成公开源码检查 / Public source checks independent of external board identity

完整连接表是最终 DTS 适配的输入；它的缺项不阻止以下源码调查。在客户工程的独立目录保存公开来源、固定提交/版本和哈希，不借用工位记录或未交付私包：

- 分开当前系统和请求的目标 BSP。按[gmsl.md 的版本化补丁入口](gmsl.md)核对对应公开补丁、构建脚本和官方 BSP/工具链要求；目标为 7.2 时，不能因当前 6.2 有预编译包就结束目标 7.2 的源码检查。
- 读取补丁中的 `diff --git` 文件清单，定位 `orb_probe`、解串器实现、overlay 和 Makefile；实际检查芯片支持、候选模板的 I²C/mux、link、CSI/VC、复位与 metadata 字段。每个模板保留来源与未知硬件差异，不把参考数值写成客户接线。
- 核对目标 BSP 源码/配置、工具链和构建脚本是否可取得，以及内核 ABI、模块依赖和 DTBO 输出条件。可取得时，用干净的对应 BSP 源树先验证补丁是否适用，再按该版本构建入口准备离线基线；缺失时具体列出来源或依赖，不能把“已下载补丁”计为已构建，也不能把“有当前版二进制包”计为目标版适配完成。
- 交付已查文件/符号、版本适用性、候选差异、实际完成与尚未执行的构建检查，并指向下一步所需的最少板卡字段。只将确实依赖线路的 DTS 参数、部署与实机取流留待身份确认；尚未取得实机帧时保持未验证。

The complete link map is required for final DTS adaptation, but missing hardware fields do not block source investigation. Preserve public provenance, pinned revision and hashes in the customer project's separate directory; do not substitute workstation records or private packages.

- Track running and requested target BSPs separately. Check the versioned public patch, build scripts and official BSP/toolchain requirements. A current 6.2 prebuilt package does not complete source investigation for a requested 7.2 target.
- Inspect `diff --git` paths, `orb_probe`, deserializer implementations, overlays and Makefiles. Compare supported chips and each template's I²C/mux, links, CSI/VC, reset and metadata fields. Preserve reference provenance and unresolved hardware differences without claiming template values describe the customer's wiring.
- Check availability of target BSP source/configuration, toolchain and build entry point, kernel ABI, dependencies and DTBO outputs. Check patch applicability against the corresponding pristine BSP tree, then prepare the offline baseline with that version’s build entry point; otherwise identify the exact missing source/dependency. A downloaded patch is not a completed build, and a current-version binary is not target-version adaptation.
- Deliver inspected files/symbols, version applicability, candidate differences, completed and pending build checks, and the minimum board field needed next. Defer only wiring-dependent DTS values, deployment and device capture until identity is established. Retain unverified status until actual target frames are obtained.

<a id="gmsl-link-map"></a>

<a id="2-先做连接表再改dts"></a>

## 2. 先做连接表，再改DTS / Map each physical GMSL link and stream before changing the device tree

每条相机子流保留一行完整链路：`物理相机 → GMSL link → 解串器/pipe → CSI输出 → NVCSI → VI`。记录每个数值来自原理图、目标DTS还是版本明确的驱动说明；未知项保持待确认，不用参考板默认值填满。

For each camera stream, map the physical camera, GMSL input, deserializer pipe, CSI output, NVCSI and VI. Record the source VC and mapped destination VC with the evidence for each value. Resolve duplicate routes and missing links in the map before proposing a patch.

| 要确定的关系 | 对应配置及检查 |
| --- | --- |
| I2C控制器、mux及通道、解串器地址 | 真实路径与节点`reg`；地址采用7位表示，原资料若用8位先明确换算。例如0x90对应7位0x48，不能把二者写成两台设备。 |
| 芯片、复位及电源 | `compatible`、`reset-gpios`和极性、供电关系；335Lg连接/电气资料见[硬件指南](gmsl-hardware.md)。 |
| 已接相机的物理link | `dser-link-port`、`link_mask`、`nvidia,gmsl-dser-device`；不得用video节点编号代替物理线路。 |
| 真实与代理I2C地址 | `real-addr`、`seri-addr`、`proxy-addr`及逐link分配；同一可见总线内避免相机、串行器、解串器和其他设备冲突。 |
| 物理相机与子流 | 同一相机的`orbbec_cam_num`一致；不同相机独立。`cam-type`与`st-vc`区分Depth/RGB/IR_L/IR_R。 |
| CSI输出与lane | `csi-mode`、`num_lanes`、`mipi_rate`、`port-index`、`bus-width`及MAX96712时钟接线；值由目标硬件确定。 |
| 源VC到目标VC | `st-vc`为相机源VC，`vc-id`为解串器映射后的目标VC；核对对应pipe及同输出路径上的并发冲突。 |
| metadata布局 | `embedded_metadata_height`与实际固件数据布局一致；原文1表示独立EMB8通道，0表示首图像行内嵌。按[型号与固件条件](#metadata-layout)核对。 |
| 同步及控制线 | FSYNC/PPS/MFP、GPIO控制器和line、引脚及电平分别记录，按[同步指南](gmsl-synchronization.md)处理。 |

`i2cdetect -l`列出适配器；地址扫描会实际访问总线，不能当作纯文件检查在未知共享总线上随意执行。按目标BSP的探测方法核对指定设备，不因未探测到地址就先改VI/CSI。

<a id="metadata-layout"></a>

### GMSL 设备树的 `embedded_metadata_height` / Embedded metadata layout

适配 GMSL 设备树时，`embedded_metadata_height` 描述参考驱动如何接收元数据。普通配置使用独立元数据通道，部分型号由驱动按相机能力选择。按具体相机、固件输出与驱动处理核实，文件名中的 `nomtd` 不能确定布局。With the reference driver, 1 selects a separate EMB8 channel and 0 places metadata in the first video row. Check the actual firmware layout and model-specific driver handling. [驱动中文原文](../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide_CN.md)。

## 3. 从匹配模板生成客户补丁

核对参考模板与目标载板的差异时，以[逐路 GMSL 连接表 / physical link and stream map](#gmsl-link-map)为输入。先分辨目标 VC、CSI 输出与接收端映射的冲突，再提出设备树改动。

按第16.1节选择同解串器、同SoC/载板系列与BSP的参考overlay，在客户受Git跟踪的工程中建立有名称的目标变体。新文件加入对应Makefile/构建规则；只复制DTS但没有生成/部署对应DTBO不算生效。保留其他设备及客户已有改动，先禁用确实未使用的相机节点，再有依据地简化拓扑。

修改时将以下关系作为一组审查，不能只改相机节点：

1. 解串器节点与相机的phandle引用、link和代理地址对应。
2. 每条子流的sensor endpoint↔NVCSI输入、NVCSI输出↔VI endpoint分别双向互指，标签唯一且存在。
3. 同一子流的`vc-id/port-index/bus-width`及目标平台要求一致；启用节点、端点和`tegra-camera-platform`条目与实际线路对应后再进入编译检查。
4. 改变I2C控制器、mux、通道或地址后，同步修订`sysfs-device-tree`；节点地址与`reg`一致。
5. 复位极性、同步MFP和供电均来自目标线路；参考板GPIO编号不能直接照搬。

第16.3节的`2x4`是PHY输出模式，并不意味着实际一定接满4条数据lane。MAX9296与MAX96712的可选模式不同；MAX96712的`port_a_clk`和`is_port_b_connected`还影响实际CSI输出分组。按原指南的[连接图](<https://raw.githubusercontent.com/orbbec/MIPI_Camera_Platform_Driver/931a2d2414a0ac1afc959c6b125b2208c153d235/doc/image/Max96712_csi_connect.png>)与客户原理图核对，不能只看lane数量改模式。

第16.5节区分相机源VC和目标VC：此G300路径Depth/RGB/IR_L/IR_R的`st-vc`为0/1/2/3，参考模板可能反转Link B或D的目标`vc-id`以避免并发冲突。MAX96712的Link A/B和C/D在不同CSI模式下可能共享输出组；四个link存在不代表四条独立CSI输出。先画清实际pipe、输出组和目标VC的资源占用，再核对所需同时开启的流；不能给冲突子流重复编号后只证明单路能运行。

参考板的`serial_a/c/e/g`与`port-index`映射仅作定位入口，客户板使用其原理图和平台DTS。设备树编译通过只能检查部分结构，不能证明物理连接、带宽或触发已经正确。

<a id="gmsl-port-overlay"></a>

### 已知板型与目标 BSP，公版缺少板级 overlay / Port a known reference to the running BSP

1. 先按运行中的 L4T 和内核确定目标 BSP，选择同版驱动补丁作为模块源码基线。用对应源码和版本矩阵分别判断板级 DTBO、相机驱动和 NVIDIA 配套模块的缺项。同版基线缺少所需板级实现时，从同板参考中提取所缺 DTS 或最小片段，再用目标 BSP 的绑定、基础 DTB 和驱动 `of_match_table` 核对。只有实际型号、固件或必要功能确认要求更高版本时，再评估相应驱动变更的跨版移植。先做两个只读检查。用 [支持包矩阵](../../manifests/gmsl-support.json) 核对目标 BSP 的可用模块，再确认缺少的板级 overlay 能否从同板参考移植。只有 overlay 缺失时，先编 DTBO，并行核查公开模块的来源、字节和目标 ABI；DTBO 构建只需目标头文件与适用的预处理器及 `dtc`。
2. 指定补丁内的完整目标 DTS 文件。预处理后比较真正生效的 `compatible`、GPIO 控制器及 flags、GPIO hog 的输出、regulator、I²C/mux、CSI/VC、metadata 和时钟/phandle。编译成 DTBO 后用 `dtc -I dtb -O dts` 或 `fdtget` 复核。仅注释冲突时继续适配，保留有效配置和来源。客户暂时给不了 REV 时，继续生成可编译候选、与目标基础 DTB 离线合并、检查现有 overlay 的合并顺序及实际绑定。确有不同电气配置或接线资料冲突时，单独确认对应的供电、复位或端口项。
3. 有公开模块候选时，核对归档和逐文件哈希、目标 BSP/内核配置、导入符号 CRC 及实际依赖闭包。按[目标 ABI 核查](gmsl.md#gmsl-module-abi)先判定已有模块能否复用。只有不同的 release 标记时，先完成该核查；只缺 overlay 时，单独构建 DTBO。确有模块不兼容或缺失，且没有合格替代物时，按目标 BSP 的补丁和 Kbuild/Makefile 构建相机模块及实际受影响的 NVIDIA/V4L2 依赖。目标需要的 patch hunk 无法直接应用时，继续[按目标源码移植](#gmsl-port-patch)。预先估算源树、构建产物和回退备份空间。需要完整内核配置或符号表时，使用对应 BSP 生成，优先在空间充足的构建机运行；相机之外的 GPU/显示模块按其实际依赖决定。用目标内核配置和 `Module.symvers` 构建；若缺失，按目标 BSP 生成，使用 `CONFIG_MODVERSIONS` 时仅执行 `modules_prepare` 不会生成符号版本。先构建提供符号的 NVIDIA/V4L2 组件，再通过共享构建或 `KBUILD_EXTRA_SYMBOLS` 将其符号表传给相机模块。检查 `modinfo -F depends`、vermagic 和 MODVERSIONS 符号 CRC。 [NVIDIA BSP 构建说明](https://docs.nvidia.com/jetson/archives/r36.4.3/DeveloperGuide/SD/Kernel/KernelCustomization.html) · [Linux 模块符号版本](https://docs.kernel.org/kbuild/modules.html#module-versioning)
4. 若实际型号、固件或目标序列号对应的 CAM 口必须在驱动加载后读取，先沿[现场识别流程](gmsl-capture.md#gmsl-select-by-serial)区分板级发现和实际采集，再寻找与板级条件、启动配置和目标 ABI 已核合的可回退发现候选。有发现候选时，在授权范围内先启动并读取实际型号与固件，再查该型号的最低驱动版本。相机型号暂未知本身不足以得出需要重编较新模块的结论。发现后若版本确实不足，恢复原配置并仅重建或替换受影响组件。没有合格候选时沿第 3 步构建，不以未经验证的载荷试启。
5. 用客户工程的实际模块、overlay 和基础 DTB 做[本地候选预检与回退部署](gmsl-deployment.md#local-candidate)。核对本次授权、写入范围和启动恢复后执行。重启后按相机实际型号、序列号、GMSL UID 和新帧继续验收。只有完成实机数据验证才结束适配；遇到不符先恢复原配置，再用证据确认下一项修改。

Use the driver patch for the running BSP as the baseline for modules. Identify missing pieces separately for the board overlay, camera driver and NVIDIA dependencies. When the target BSP lacks a board file, extract only the necessary DTS or patch hunk from a reference for that board. Evaluate a cross-BSP driver port once the actual device, firmware or required feature establishes a need. Compare preprocessed or compiled properties, including GPIO controller/flags, output, regulators and target bindings. A difference limited to comments leaves offline porting, compilation and merge checks available even when the customer cannot supply a revision. If only the overlay is missing, compile it with the target headers and qualify existing public modules in parallel. Reuse requires verified hashes, configuration, symbol CRCs and dependency closure. When the model, firmware, or target serial's physical input can only be resolved after driver activation, use the [live identification sequence](gmsl-capture.md#gmsl-select-by-serial) and check whether a qualified, reversible discovery candidate exists. Identify the cameras and check their actual driver minimums before deciding whether to rebuild. If the target checks find incompatible or missing modules and there is no compatible prebuilt replacement, build only the modules and dependencies affected by the target BSP and Kbuild changes. Keep build space and rollback space separate. Continue through authorized deployment, reboot readback and actual requested frames.

<a id="gmsl-port-patch"></a>

### 必需补丁无法应用时如何继续 / Port a required patch when it does not apply

1. 在工程里保留一份干净的目标 BSP 和同版驱动基线。对已确定需要的补丁或文件执行 `git apply --check --verbose`，记录失败的文件和上下文。用补丁的旧上下文、预期行为及目标源码做三方比对。逐项判断目标已实现等效行为、文件或接口已迁移，还是缺少功能。用目标函数、调用点、设备树绑定与 Kbuild 依赖作依据。
2. 在工作树手工编辑目标文件，把仍缺少的行为移植到现有接口。比较 GPIO/供电/复位和 CSI 映射时核对实际板级证据。保留目标已有修正，更新必要的 Kbuild、配置、绑定或头文件。把改动保存为独立补丁（含新增文件），用 `git diff --check` 检查，再到同一干净基线运行 `git apply --check`，记录哪些 hunk 已有等效实现、哪些被改写以及原因。
3. 先编译受影响的模块和 overlay。遇到编译、链接、符号 CRC 或合并失败，回到首个错误对应的目标接口修订补丁后再试。通过后按[本地候选部署](gmsl-deployment.md#local-candidate)复核目标 ABI、基础 DTB 合并和回退。获得授权后执行部署、重启及逐台真实取流。

Compare each required failed hunk against the clean target BSP, checking its original context and intended behavior. Preserve equivalent changes already in the target. When an interface or binding moved, manually port the missing behavior and relevant dependencies into the target files. Save the result as a patch that applies on a fresh target baseline. Build the affected components, fix the first remaining build or merge failure against the target sources, then qualify ABI, rollback and actual camera output.

<a id="fg12-jp62-reference"></a>

### 实测参考 FG12-16CH 与 JetPack 6.2 / Verified FG12-16CH reference for JetPack 6.2

本例的目标是 AGX Orin DevKit `nvidia,p3737-0000+p3701-0005`、L4T 36.4.3、`5.15.148-tegra`。模块使用[包矩阵](../../manifests/gmsl-support.json)的 `jetpack-6.2` 公开归档。需要从源码构建这组模块时，以[JP6.2 1.2.16 补丁](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.2/agx_orin_devkit_6.2_v1.2.16.patch)和 NVIDIA 36.4.3 源树为基线。缺失的 overlay 单独取自固定[JP6.0 Orbbec 补丁](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.0/nvidia_orin_platforms_6.0_v1.2.21.patch)中的 `tegra234-p3737-camera-g300-fg12-overlay.dts`。从[JP7.2 补丁](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch)交叉核对后，两版 `cam-poc-high` 的 GPIO、flag 0 和 `output-high` 相同；保留与 6.2 驱动匹配的 `orbbec,obc_cam_sync`。7.2 的 `orbbec,obc_cam_sync-tegra234` 及新增时钟引用属于其自己的驱动环境。仅缺 REV 时，以上公开事实足以继续编译候选；对现场与参考存在实际差异的设备，先核对差异的字段。

`ref_patch` 是 6.0 固定补丁，`bsp` 指[NVIDIA 36.4.3 源码](https://developer.nvidia.com/embedded/jetson-linux-r3643)解开的 `Linux_for_Tegra/source`，`base_dtb` 是从目标启动配置及 BSP 确认的基础 DTB。变量使用绝对路径，命令在新建的工程子目录执行。

```sh
overlay=tegra234-p3737-camera-g300-fg12-overlay
git apply --include="*/$overlay.dts" "$ref_patch"
dts=$(find Linux_for_Tegra -type f -name "$overlay.dts")
test -f "$dts"
platform="$bsp/hardware/nvidia/t23x/nv-public/include"
cpp -nostdinc -undef -x assembler-with-cpp -I "$platform" -I "$platform/platforms" \
    -I "$bsp/kernel/kernel-jammy-src/include" "$dts" "$overlay.flat.dts"
dtc -@ -I dts -O dtb -o "$overlay.dtbo" "$overlay.flat.dts"
fdtoverlay -i "$base_dtb" -o merged.dtb "$overlay.dtbo"
fdtget -t s merged.dtb / compatible
sha256sum "$overlay.dtbo"
```

目标上的实测参考 DTBO 哈希为 `576399c949acf5eff9bd06dff20ec24f7a042388cad55d378be207c35a9bdc62`。将该 DTBO 与公开 6.2 归档验证通过的 `g300`、`obc_max96712`、`obc_max9296`、`obc_cam_sync`、`tegra-camera`、`capture-ivc`、`nvhost-nvcsi-t194`、`videodev` 八个模块组成新本地候选。模块目标目录与该发布包的 AGX Orin 安装脚本及目标机驱动路径逐项核对。对这套完整模块重新做 ABI 和部署预检。历史实测在这一精确组合上确认四颗解串器及两台 Gemini 335Lg 的真实深度帧；客户仍按本次加载、识别和取流证据验收。

相机型号、固件或目标序列号对应的 CAM 口只能在驱动加载后确认时，优先验证这套模块和 DTBO 能否通过 ABI 和部署预检。经授权，**上述精确参考组合**预检通过后使用[参考候选发现模式](gmsl-deployment.md#fg12-reference-discovery)做一次可回退的识别启动。让 SDK 在已验证的 GMSL 链路上读出实际型号和序列号，再核对驱动的型号与固件支持、逐台取流。其它板或 BSP 直接沿上面的通用适配步骤取得证据及构建产物。

For the exact AGX Orin DevKit, L4T 36.4.3 and 5.15.148-tegra reference, use the JP6.2 1.2.16 patch as the module source baseline. Extract the FG12 DTS from the 6.0 patch and compile that file with the 36.4.3 headers, then test the merge with the actual boot DTB. Both published FG12 references encode the same PoC GPIO output. The 6.0 sync binding matches the target driver. The resulting DTBO and the eight compatible modules from the official JP6.2 archive were qualified together. For an authorized first boot where the attached model or target link is unknown, use discovery mode for this qualified payload. Identify the requested serial and its live GMSL UID before opening it for capture.

## 4. 编译、产物与部署路径

先按[缺项与公开模块候选](#gmsl-port-overlay)分别核对模块、NVIDIA 配套依赖和板级 DTBO。现有模块验证通过且只缺板级 DTBO 时，构建并验证 DTBO 即可。`build_all.sh` 前先查脚本实际构建的目标与依赖。只有客户要求完整 BSP 构建，或所需产物依赖该构建范围时，才启动全量编译。

Check the modules, NVIDIA dependencies and board DTBO separately before choosing a build. When verified modules are available and the board DTBO is missing, build and verify the DTBO. Inspect the targets and dependencies of `build_all.sh` first. Run a full BSP build when the customer requires one or the required artifacts depend on it.

按官方指南第2.1及第3–7节为目标BSP准备驱动源码和工具链，再执行该工程实际构建入口；第16.9节的`./build_all.sh 6.2 Linux_for_Tegra/source`只是JP6.2示例，不能在未取得该脚本及对应源树时当作本Skill命令运行。JP6.0、6.2、7.2的构建参数、工具链和DTBO输出路径不同，以目标版本及真实日志确认。

保留实际命令、首个有效错误、针对性修改与重跑结果；确认新DTBO被构建且不是陈旧文件。检查产物中的目标compatible、overlay-name、端点和修改项；若有模块修改，还需核对目标内核、配置、ABI/vermagic、模块依赖与部署路径。仅改文件名不能解决包与内核不匹配。

### 4.1 现成包不匹配时，建立客户工程的构建产物

同一参考板也可能因内核或驱动版本不符而没有可安装包，此时仍可按已公开源码建立适配工程；不必先修改硬件拓扑。先区分缺少可用发行物、目标BSP条件不全与真实硬件差异。保留原包的拒绝原因，在客户工程中生成独立候选；不要更改原包的哈希或支持矩阵来绕过检查。

1. 固定目标内核的实际release、BSP源码、配置、工具链及模块符号版本资料，再选择相应驱动补丁。已有源码目录和配置应先留存；仅匹配JetPack名称或模块文件名不足以保证ABI一致。构建主机采用该BSP要求的Linux环境，客户桌面的OS与目标系统分开记录。
2. 核对构建脚本对环境的覆盖。固定[JP7.2脚本](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/build_all.sh)直接赋值`LOCALVERSION=-tegra`，所以只在外层设置`LOCALVERSION`不会覆盖它；脚本还提示`BUILD_NUMBER`可能影响vermagic。按目标配置修订客户副本后保留补丁，并以真实构建结果核对完整release。不要只改版本字符串或强制加载模块来掩盖源码/配置不匹配。
3. 在构建输出与待交付目录分别核对每个模块的`modinfo -F vermagic <模块文件>`、架构、依赖、哈希，以及实际生成的DTB/DTBO；该命令读取文件信息，不加载模块。模块目录名与vermagic是两项独立证据。本步骤核对本次自行构建的产物。原 ZIP 是否适用，仍以该候选对目标机的 ABI 证据为准。
4. 将需要的产物放入本次新建的目录，列明每个源文件、目标位置、哈希和所服务的相机/端口。JP7.2打包路径不携带内核Image，不能默认它会替换运行内核；若客户任务还需要安装匹配内核，应单独明确该交付与启动恢复步骤。
5. 自建产物是新候选。现有B层部署器绑定已登记原ZIP，不能直接接受一个同名自建包；按本节下文建立独立部署清单、读回与恢复路径，完成目标验证后再登记支持组合。不能伪装成原SHA或把源码适配成功计成设备通过。

### 4.2 打包脚本的实际行为

三份原脚本的[固定来源摘录](../../upstream/official-guides/gmsl-packaging/source-notes.md)保留产物选择逻辑。先在客户工程中整理为明确的本机打包步骤；文件传输另使用客户指定目标。

| 原脚本条件 | 客户工程中需要处理的内容 |
| --- | --- |
| JP6.0/6.2按固定内核目录复制，且没有统一的失败即停止设置 | 逐项检查源文件与复制结果；最后命令退出0不能覆盖前面某次复制失败。 |
| JP7.2按字典排序选择最后一个`*-tegra`目录 | 显式选定本次目标release目录；它不是按目标内核或版本号进行匹配，多份旧输出不能混在一起由脚本猜选。 |
| JP7.2先取固定源码目录下的DTB/DTBO，再尝试rootfs的两个位置 | 使用本次构建的实际路径与哈希，避免优先取到另一个构建留下的文件；脚本的固定源码路径不自动继承传给build_all的自定义源目录。 |
| JP7.2把Thor部分overlay及`nvhost-nvcsi.ko`视作可选复制项 | 按本次目标板及运行依赖决定是否必需；“optional”只描述打包脚本分支，不能使客户必需的缺件变为可接受。 |
| 三版均可能复用已有`gmsl-driver-jetson`目录，末尾还有固定远端的`scp` | 使用本次独立空目录，检查文件集合和哈希；移除客户副本中的固定传输步骤。没有传输需求时只生成本地产物，有需求时再使用明确目的地。 |

这里只提供经源码核对的构建与打包用法，未执行BSP构建、网络传输、安装或内核加载。预编译原ZIP、客户自建候选及最终已加载驱动分别记录版本和哈希。

为客户变体明确安装文件清单和哈希、目标路径、启动项、备份与恢复路径。对采用 extlinux 的目标，使用[B 层本地候选入口](gmsl-deployment.md#local-candidate)登记实测 L4T、内核和设备树 compatible，核查完整模块集、合并 overlay，再部署到已确认的活动启动树。采用其他启动路径时，依实际 BSP 的启动和签名流程准备部署与恢复。部署后验证运行中的设备树、模块、解串器和相机负载，再记录该目标组合。

部署前核对本次操作授权、目标主机与设备归属、共享资源和恢复条件；保留其他用户的服务和相机。正常成功适配保留客户要求的配置。明确要求回滚演练时另执行恢复并读回，备份存在本身不证明可恢复。构建阶段先完成可审查补丁与部署产物，不因尚未拿到硬件而伪造运行结果。

## 5. 逐层定位，按完整请求验收

按第16.10–16.11节定位已失败的层：电源/复位/I2C身份 → 实际启用overlay → 解串器probe → G300解析与link → media/VI/CSI/video映射 → 有效负载。保留本次启动日志和实际加载版本；同条件已知问题直接复用既有结论。`missing deserializer i2c client`先查phandle和probe，`No vc-id/st-vc info`先查对应节点，节点存在但无帧再核对VC/lane/端点，避免无依据同时改多层。

video节点必须通过实际media拓扑、流类型与相机身份确定，不直接取教程的`/dev/video0`。先单机单流有界定位，再扩展到全部请求相机、并发流和原消费者；减少相机数、改profile或降低FPS仅作定位对照，不能据此交付原任务。

完成证据包括：客户工程补丁与构建输入、目标线路对应表、逐文件产物/部署读回、实际运行的内核/驱动/overlay、各相机身份及有效负载、请求与实际profile、约定持续窗口和退出结果。要求重启持久化时重启后重新取得这些数据；要求同步或空间对齐时另提供对应测量。处理IMU或其他子流时按实际公开支持条件核对，不从四路图像节点自动推导。

只有这些目标结果满足客户请求，才能将该精确组合记录为适配通过。仅完成补丁、编译或部署时分别报告当前阶段与剩余项；未取得目标原理图、驱动接口或必要数据时保留具名缺项，不能宣称相机本身不具备该能力。

<a id="gmsl-per-stream"></a>

## 从有节点、无帧定位到失败的子流 / Diagnose a registered node with no frames

在 335Lg 上，如果深度子设备完成 probe、RGB 的 probe 随后卡在等待 subdevice 节点，先沿 **RGB** 的 sensor → NVCSI → VI 检查实际加载的设备树、端点引用和每一段的 `status`。一个 Orin NX 移植案例中，维护者从日志和设备树定位到 RGB CSI 节点把 `okay` 写成了 `okwy`。同次启动出现的 dummy regulator 提示解释不了为何只有 RGB 路径没有绑定。若单流正常、第二台开流才失败，记录两台实际占用的 link、pipe、目标 VC 和流类型，核对该驱动版本允许的并发组合，再分别读取两路帧。双机可见或生成两个 video 节点都不足以判断这一步。[Orin NX 子流绑定案例](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/9) · [虚拟通道案例](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/11) · [公版并发限制](<../../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec GMSL相机限制说明.md>)

If the depth subdevice probes successfully but RGB stalls during probe, trace the active RGB sensor, CSI and VI endpoints, including each node's status. If each camera streams alone, compare the two stream combinations against the restrictions for that driver and deserializer. Verify simultaneous payloads before changing the power or capture configuration.

<a id="gmsl-kernel-wait"></a>

### 无输入信号、设备节点消失或调用卡在内核 / Missing input, missing video nodes, and blocked capture calls

相机曾枚举成功、GStreamer 报 `Signal lost` 或 `No input source was detected` 时，先保存首次错误、流和设备身份。在本次排障的证据目录执行下列命令。完整内核日志留在文件中，先读阻塞线程、节点和首个相关错误。 / Run these commands in the current incident's evidence directory. Start with the blocked threads, video nodes and earliest relevant log error. The commands never open `/dev/video*`.

```sh
uname -r
ps -eLo pid,tid,stat,wchan:32,comm | awk 'NR == 1 || $3 ~ /^D/'
journalctl -k -b --no-pager > kernel-boot.log
grep -Ei 'gmsl|g300|max96|seriali[sz]er|serialer|nvcsi|vi5_capture|tegra[_-]channel' kernel-boot.log
for node in /sys/class/video4linux/video*; do
    [ -r "$node/name" ] || continue
    printf '%s %s %s\n' "${node##*/}" "$(cat "$node/name")" "$(readlink -f "$node/device")"
done
```

| 现场结果 / Observation | 下一步 / Next check |
| --- | --- |
| 本次启动无目标视频节点，最早的驱动错误找不到解串器或串行器 / No target video node after a deserializer or serializer probe error | 按[驱动和载板](gmsl.md)核对实际生效的 overlay、驱动版本、供电、物理口和对应链路。用本次启动的 probe 日志确认节点注册到了哪一步。 / Check the active overlay, driver, power, connector and link. Find the first failed binding in the current boot log. |
| 节点存在，调用已返回但没有有效帧 / The node is present and capture returns without a valid frame | 先确认该节点确实属于目标 GMSL 子流，再核对实际 profile、触发模式和该路 CSI/VC。条件明确后用一个授权进程复验相同子流的首帧。 / Confirm the node, profile, trigger and CSI/VC for the intended stream before attempting one controlled read. |
| 本次采集的线程持续处于 `D` 状态，等待点例如 `max96712_read_reg` 或 `tegra_channel_open` / A capture thread remains blocked in the driver | 停止重复打开受影响的链路。保存 PID/TID、等待点、本次启动及首次故障日志，确认相关资源归属后交给工位维护者按该板的恢复流程处理。用户态超时可能已结束外层命令，仍需用原 PID/TID 核对实际状态。恢复后重新确认目标相机和有效帧。 / Stop adding opens on the affected path. Record the PID/TID, wait point and logs. A user-space timeout can expire while the kernel wait persists. Follow the board's authorized recovery procedure and verify the target payload after recovery. |

无法读取内核日志或等待点时，记录证据缺口，由有访问权限的操作者补采。等待函数只定位当时卡住的位置，定位到具体固件、线缆或载板需要同一链路上的独立读回。 / If the logs or wait point are unavailable, request the missing evidence from an authorized operator. A wait point identifies the blocked stage. Confirm the component at fault with a separate readback on the same path. [G300 驱动中的串行器查找与 MAX96712 I²C 读函数 / Serializer lookup and register read](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch)

### 双机同时开 RGB 和红外时第二路没帧 / Second GMSL stream has no frames when RGB and IR run together

两台相机的视频节点已注册时，按解串器组和驱动版本检查并发 RGB/IR 组合。 [共享 pipe 案例及附件](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/11)记录并发限制和驱动分配 pipe 的位置。同一 MAX9296，或 MAX96712 同组 A/B、C/D 的两台相机，合计最多四路，同时还要满足子流互斥。厂商限制表原文的版本写作 `v12.02`：变更前，一台 RGB 与另一台右 IR 互斥，深度与另一台左 IR 互斥；变更后，分别换为 RGB/左 IR 和深度/右 IR。版本标签不一致时，在实际 BSP 源码中核对目标 VC 到 pipe 的映射。Orin JP6.2 v1.2.16 在 pipe 已占用时打印 `No free pipe in Deser chip`、恢复原 streaming 状态，该分支仍返回 0。先保留第一路，关掉有冲突的子流再启第二路，按设备和流分别检查连续有效帧。

<a id="fg12-shared-vc"></a>

#### FG12-16CH A/C 双开案例 / FG12-16CH links A and C

在 AGX Orin、JetPack 7.2、G300 v1.2.21 的标准 FG12 overlay 上，同一颗 MAX96712 的 Link A 和 C 各接一台 Gemini 335Lg。实际设备树中两路深度均用 VC 0，两路彩色均用 VC 1；双开时第二台申请 pipe 0 和 1，内核打印 `No free pipe in Deser chip`。两台分别单开均取得 60 组有效 640×480 RGB/深度帧。需要双机同时取 RGB+深度时，按板上端口映射把相机分配到不同解串器，或按实际 CSI 拓扑构建独立的 VC/pipe 配置并复验。[固定 FG12 overlay 与 pipe 分配实现](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch)

On the stock JetPack 7.2 FG12 overlay, two cameras on one MAX96712's A and C links share depth VC 0 and color VC 1. Each 335Lg delivered 60 RGB-D pairs alone. The second camera failed to acquire pipes 0 and 1 in the concurrent run. Resolve the physical link and destination VC for each stream, then verify both single-camera and simultaneous payload. A separate deserializer or a validated VC/pipe configuration can give the cameras distinct resources. [Pinned driver source and FG12 overlay](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch)

For a two-camera pair on the same output group, match the requested RGB/depth and left/right IR combination to the installed driver. A successful stream-control return with **No free pipe in Deser chip** can still leave the second stream inactive. Check the kernel log and actual payloads from both devices. [工单及两张附件](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/11) · [中英文限制表](<../../upstream/MIPI_Camera_Platform_Driver/doc/Instructions for Using GMSL Camera.md>) · [JP6.2 v1.2.16 驱动](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.2/agx_orin_devkit_6.2_v1.2.16.patch)

若载板用 MAX96724，请核对完整器件后缀。维护者说明其公开 MAX96712 实现可作移植参考，MAX96724 的视频 pipe 数量和部分寄存器地址不同，并将 F/R 变体排除在这项兼容说明之外。该答复未提供 MAX96724 专用驱动或 DTBO。For a MAX96724 carrier, verify the exact suffix, pipe allocation and register map before adapting a MAX96712 reference. The published response provides no drop-in overlay for the reported board. [MAX96724 与 Gemini 335Lg](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/14)

<a id="gmsl-probe-power"></a>

### 335Lg 单机稳定、加第二台才丢 Link / A second 335Lg fails during probe

按单机 A、单机 B、同一解串器 A+B 三种拓扑记录首次异常。先对照实际原理图和设备树：解串器在主机 I²C 总线的地址、每条 link 锁定状态、串行器改址前后的别名、PoC/复位线由谁控制。MIC-FG-8G 参考板的 PWDN 还控制 PoC；这一路接法不能直接移植到其他板。在 #7 中，报告者同时更新了固件并调整板卡供电能力；上游没有据此确定一个通用延迟或单一根因。[复位和供电 #2](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/2) · [地址与 LINK #3](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/3) · [硬件预算 #4](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/4) · [现场结果 #7](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/7)

在 #7 的 MAX96712 工位，热接单机能看到默认串行器地址 `0x40`，重新 probe 后该地址消失，预期别名也未出现。按该工位的 DTS，Link A–D 的串行器别名依次为 `0x48–0x4b`，ASIC 代理地址为 `0x20–0x23`。调试时跳过 ASIC 上下电后，报告者看到了串行器别名，但 ASIC 通信仍失败。先沿同一条 link 核对改址前、改址后及 ASIC 上电后的响应，避免把“看见串行器”当成“相机已探测”。维护者确认该驱动正常 probe 时激光默认关闭；为解决这次启动失败去改激光设置没有依据。 / On this MAX96712 setup, distinguish the serializer alias from the camera ASIC proxy. If the alias responds but the ASIC does not, check the ASIC power sequence and proxy mapping against the actual board before changing probe delays. The emitter was already off during normal probe. [地址、供电对照及报告者回测](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/7)

When both links work separately, capture the first failed probe or stream transition with the same cable, port and firmware. Read the **loaded** driver's probe version. The Orin JP6.0 and JP6.2 v1.2.16 change lists describe serializer/deserializer retry handling, a MAX9296 splitter-mode fix when closing one camera's IR before starting the other camera's RGB/depth, and image/metadata pairing changes. Select the package for the actual BSP and retest the same stream transition. A later MAX96712 change specifically addresses MAX9295 configuration timing during multi-camera probe; applying a fixed sleep to the application would test a different stage. [JP6.0 变更](https://github.com/orbbec/MIPI_Camera_Platform_Driver/commit/badbc5fac) · [JP6.2 变更](https://github.com/orbbec/MIPI_Camera_Platform_Driver/commit/abb326b5c) · [MAX96712 probe 变更](https://github.com/orbbec/MIPI_Camera_Platform_Driver/commit/2b711138a)

<a id="gmsl-stream-evidence"></a>

### IMU 正常而视频无帧，或图像与 metadata 错一帧 / IMU works but video is missing or metadata is shifted

| 现象 | 用同一套配置检查 / What to check |
|---|---|
| 335Lg 能读 IMU，RGB 和深度均无帧 | 用对应版本 Viewer/SDK 读实际 IMU 样本，单独对照视频的解串器 PHY 到 CSI 接线。#5 的维护者要求核对 MAX96712 的 `map_phy_opt_2x4`；没有确认该案例的最终修复。IMU delivery tests a different path from image payload. [#5](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/5) · [#8](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/8) |
| 深度节点存在但只报 Y14 | 从该节点枚举 FourCC、分辨率和帧率；核对固件及驱动支持的 Z16/Y16 路径，读取真实帧和深度单位。老固件与驱动格式不匹配是原讨论的解释之一。Do not reinterpret a Y14 capture as a 16-bit metric image solely from its node name. [#6](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/6) |
| 一组 CSI 输出独有 `err_data`，其他组正常 | 核对该输出的 lane 数、布线、速率与所请求带宽；逐路比较实测负载。#10 在一块板上降低该 MIPI 速率后有效；具体时钟属于该板。During overlay selection, match board vendor, trigger source and actual metadata layout. [#10](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/10) · [命名与 overlay #1](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/1) |
| 图像与独立 metadata 的序号固定错一帧 | 分别记录 image buffer 与 embedded metadata 的 sequence。JP6.0 有一处 VI 修正把元数据缓冲释放移至图像序号与 payload 写好之后。Check that specific BSP change before tuning timestamp synchronisation. [JP6.0 VI 修正](https://github.com/orbbec/MIPI_Camera_Platform_Driver/commit/382d29793) |
| 多机 probe 时崩溃，或在第一帧后的 VI 恢复过程崩溃 | 保留首个错误，按 probe、首帧、错误恢复区分阶段。Thor JP7.0 的回调补丁仅为上游建议；FG96-8CH-V2 的维护者实测为 R36.4.3，报告者另以第三方 R36.5 驱动取流。Match the exact BSP, VI patch placement, driver and board before treating either route as a released fix. [Thor #12](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/12) · [VI 补丁位置 #13](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/13) · [FG96 #15](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/15) |

345Lg 若已通过 GMSL 出流，需要升级固件时仍须核对该载板与连接方式的升级及恢复说明。#16 没有上游确认的 GMSL 刷写步骤。The public firmware table identifies the image and required SDK; an image entry alone does not validate a GMSL recovery path. [升级问题 #16](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/16) · [345/345Lg 固件条目](../../upstream/github-history/OrbbecFirmware/firmware/Gemini340-Firmware-v1.9.03.md)


**先找失败阶段 / Distinguish a missing video payload from a VI recovery crash.** #5 的原始日志在视频 VC 1 报 2500 ms 超时、丢帧，之后多次报告捕获通道已复位，IMU 仍可用。核对板上 MAX96712 的 PHY 输出与实际 CSI 接线，然后验证同一路有效帧。#15 的 FG96-8CH-V2 在彩色和深度的独立运行中，首帧丢失后都能看到通道复位，随后发生 SMMU fault 或内核调用栈进入 `vi5_capture_dequeue`。记录首次丢帧、复位结果和随后调用栈，并按实际 L4T 构建对照。#12 则发生在多机 probe 期间，附件栈涉及 videodev 的 `ptr_to_user` 和读取 V4L2 控制。三例的日志出现相似错误时，按发生阶段选择相应的排查路径。 / A successful capture-channel reset message can precede a lost stream or a kernel fault. Keep the first discarded frame, VC, reset and the next stack together. Separate this from a control read while multiple devices are probing. [IMU 正常、视频超时 #5](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/5) · [probe 堆栈与候选补丁 #12](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/12) · [三个实际重启日志摘录 #15](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/15)

<a id="probe-and-vi-release-fixes"></a>

### 公开驱动里能确认哪些修复 / Which driver fixes are actually in the BSP?

- **#13，VI 回调注销顺序。** NVIDIA 原补丁先清空 `priv_context`，释放 `cb_ctx_lock`，然后才 `up(sem_ch)`。已逐行对照公版 **JP6.0 v1.2.21** 和 **JP6.2 v1.2.16**，两者都含正确顺序。旧源码若在持锁且清理前就释放信号量，可迁移相同 BSP 的修正或比对 NVIDIA 原补丁；已有正确顺序不应重复打补丁。This confirms the reported placement in those two source packages. Confirm the loaded kernel build and rerun the original camera restart workload to assess a board's fault. [原问题](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/13) · [NVIDIA 原补丁](https://forums.developer.nvidia.com/uploads/short-url/sm0AYCDsR7sqR6NeLirp9LyXCSJ.patch) · [JP6.0](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.0/nvidia_orin_platforms_6.0_v1.2.21.patch) · [JP6.2](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/6.2/agx_orin_devkit_6.2_v1.2.16.patch)
- **#12，Thor 多台 335Lg 在 probe 时崩溃 / Multi-camera kernel crash during probe.** 附件中的 `ptr_to_user` 调用栈位于 V4L2 控制读取路径。 Orin JP6.0/6.2 的 v1.2.12 变更第 9 项明确增加 probe 状态保护；Thor JP7.2 v1.2.21 补丁也在两个控制入口检查 `orbbec_probing`。若控制请求恰在 probe 期返回，待探测完成再读回控制并验帧。原报告是 Thor **JP7.0** 上三台及以上 335Lg，检查该平台对应驱动是否含保护；上游另给了该问题的候选补丁，未记录原工位复测。For the reported Thor JP7.0 case, compare the fix with the exact BSP. A newer Thor or Orin patch documents the mechanism but cannot establish that the original target is fixed. [原问题与候选补丁](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/12) · [Orin 变更记录](https://github.com/orbbec/MIPI_Camera_Platform_Driver/commit/56f6940a0ba78f1bb686b60b78ff5e470a987f4b) · [Thor 7.2 实现](../../upstream/MIPI_Camera_Platform_Driver/src/patch/NVIDIA/NVIDIA_Jetson_Platforms/7.2/jetson_jp7.2_g300_driver_v1.2.21.patch)
- **#16，345Lg 通过 FAKRA 升级。** SDK 曾禁用后恢复 GMSL 更新组件；v2.9.3 的 G330 实现含注册逻辑。公版固件行确认 345Lg 可用 v1.9.03、最低 SDK v2.7.6，变更栏为空。规格书确认机身有 USB 和 FAKRA 接口，FAKRA 使用时需保持 USB 密封盖锁紧，USB 连接的防护等级取决于所用防水线缆。旧提交、刷写入口、软件版本或产品接口规格均无法单独回答 Seeed J4012 + MAX96712 + 驱动 1.2.03 通过 FAKRA 中断后的恢复过程。Obtain the recovery method for that carrier and transport before an update; the release row provides no low-light or projector change details. [原环境](https://github.com/orbbec/MIPI_Camera_Platform_Driver/issues/16) · [恢复 SDK 功能的提交](https://github.com/orbbec/OrbbecSDK_v2/commit/cee4f201a729a25a1ce29e5f96c70afb24b7620f) · [v2.9.3 组件](https://github.com/orbbec/OrbbecSDK_v2/blob/v2.9.3/src/device/gemini330/G330Device.cpp) · [产品接口](../../upstream/manuals/manual-35e9d9a8397ed35c/page-0017.md) · [防护条件](../../upstream/manuals/manual-35e9d9a8397ed35c/page-0046.md)
