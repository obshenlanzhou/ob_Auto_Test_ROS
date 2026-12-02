# 支持组合的部署执行与失败恢复

入口是[部署工具](../../runtime/gmsl_deploy.py)，使用[A 层匹配计划](gmsl.md)、对应的驱动 ZIP 和一个新的独立运行目录。默认只读预检。在使用 Jetson-IO 的公版路径，`--apply`在目标Jetson上以root运行，执行文件部署、Jetson-IO配置和depmod；工具不会重启、加载模块或启动相机。本地候选按目标启动项部署。两条路径均需按任务安排重启，核对模块、设备树、解串器和实际相机负载。

部署前明确任务的最终状态。普通安装成功后保留目标驱动/启动配置和备份，不为满足一个通用“恢复原值”步骤立即撤销安装。失败恢复仍按本页既有条件执行；若任务包含回滚演练或声明已验证可恢复，则另外实际执行约定恢复及读回，最后停在任务指定的安装态或原始态。只有备份和恢复命令不能证明回滚已通过。

<a id="gmsl-deployment-preconditions"></a>

<a id="当前执行范围"></a>

## 当前执行范围 / Match the deployment package, L4T and kernel ABI

计划必须仍为`matched_candidate`，实际kernel、L4T、architecture、model、compatible须与计划一致。旧的简化计划若缺model或compatible，需要重新取得目标系统信息。载板/转接板/overlay选择仍来自已确认的任务输入，不能由CPU名称推断。

在公版目录路径，现有执行器只接受已登记的精确支持包，不能改包名、哈希或计划状态来绕过匹配。对于未通过目标 ABI 核查的公版包，归档原有的内核vermagic冲突和相机最低驱动版本限制仍然有效。通过内核 ABI 核查后仍须满足相机最低驱动版本。缺少公版组合时按下方[本地候选流程](#local-candidate)使用该板及 BSP 的模块与 overlay。本地候选需要独立核对相机及固件支持、本地文件来源与目标 ABI。

Use the registered package for an exact catalogue match. For an unlisted target, qualify a local module set and overlay against the running kernel and the actual board. Establish camera and firmware compatibility from the driver sources or release records in either route.

执行器支持当前根分区就是活动APP或APP_b的布局，以及通过`--active-boot-root`明确指定、已经挂载的另一活动分区。若`/usr/lib/modules/<kernel>`与`/lib/modules/<kernel>`是独立目录，两者均纳入备份、状态记录和失败恢复；合并目录只备份一次。`prepared.json`记录实际范围与`transaction_options`，手动恢复时须保留这些选项。

尚未挂载的活动分区仍在写入前拒绝；工具不会自行建立挂载、切换槽位或卸载调用方的目录。公版路径还需要处理已有默认项中的其他 overlay、Image 路径不一致及辅助程序来源不匹配。两条路径都核对目标文件和权限。

如果目标已挂载 EFI 系统分区，公版预检会要求使用本地候选的 extlinux 路径。核对实际启动树，再从已通过归档验证的公版包取得模块和 DTBO，按该归档的安装映射和目标文件构建本地候选，重新执行目标 ABI 核查和部署预检。在 FG12-16CH、L4T 39.2.0、`6.8.12-1021-tegra` 上已验证这条路径。

Jetson-IO 包版本须与 L4T 精确对应，其 Python 成员须匹配[固定来源](../../manifests/platform-helpers.json)。带 ABI 证据的 FG12 计划在预检时重新计算 ABI，在获取部署锁后再次检查。目标、归档或 ABI 证据发生变化时，重新生成计划。

已登记的 FG12 若返回 `abi_check_required`，按[驱动 ABI 核查](gmsl.md#gmsl-module-abi)在目标机取得计划。本地包统一走以下流程。

<a id="local-candidate"></a>

## 目标本地候选包 / Qualify and deploy an unlisted Jetson combination

先按[板卡身份确认](gmsl.md#gmsl-board-identity)和[新载板与源码构建指南](gmsl-adaptation.md)确认 SoC、载板、解串器、线路、BSP 和相机支持。已有客户或板厂提供的同板同 BSP 候选时，核对来源、完整模块集合、实际板级 DTBO、归档哈希和负载验收记录，再以本次目标机重新做 ABI 检查和部署预检。缺少匹配候选时，按目标 BSP 构建并记录来源、版本和哈希。以下工具可为公版矩阵未收录的 AArch64 Jetson 生成候选，对板型和 L4T 号采用实测值。模块、DTS 和固件支持取决于目标 BSP 与驱动资料。

`spec.json` 中的 `target` 使用实际取值，`platform`、`adapter`、`deserializer`、`overlay_variant` 和 `driver_variant` 与 `request.json` 一致。请求还应列出实际 `camera_models` 并在确认板卡身份后设置 `identity_confirmed`。以下字段值展示布局，实操须填完整模块集和目标路径。

```json
{
  "schema_version": 1,
  "target": {
    "platform": "my_jetson_carrier",
    "adapter": "my_gmsl_board",
    "deserializer": "MAX96712",
    "overlay_variant": "board-rev-b",
    "driver_variant": "full",
    "kernel": "5.15.148-tegra",
    "l4t": "36.4.3",
    "compatible": "vendor,my-carrier-rev-b"
  },
  "camera_models": ["Gemini 335Lg"],
  "modules": {
    "g300.ko": "/lib/modules/5.15.148-tegra/updates/drivers/media/i2c/g300.ko"
  },
  "overlay": {"file": "my-camera.dtbo", "destination": "/boot/my-camera.dtbo"}
}
```

若默认启动项没有 `FDT`，经目标 BSP 核实后在规格补填 `base_dtb`，指向实际启动树的 `/boot/…/*.dtb`。部署器预演现有 overlays 与候选 DTBO，核对合并前后的板级 compatible。预检会给出选定启动项、基础及合并 DTB 的哈希和写入范围。显式已挂载的另一活动 boot 树只在其活动路径更新启动文件。仅单根分区时用 `--active-boot-root /`，并核对 extlinux 的 `root=`、实际内核命令行和根文件系统指向同一分区。另有已挂载活动分区时指定该挂载根。每次预检和写入使用同一参数。

已经启用同一 GMSL overlay 时，对比默认启动项中的现有文件与候选 DTBO 的 SHA256。内容相同就把规格中的 `overlay.destination` 指向现有路径，并在预检的 `boot_review.entry.OVERLAYS` 确认该 overlay 只列一次。其他有效 overlay 保持原有顺序，合并后再核对目标 compatible。

```bash
python3 runtime/gmsl.py local-package --spec spec.json \
  --directory verified-payloads --output local-candidate

sudo python3 runtime/gmsl.py abi-check --request request.json \
  --candidate local-candidate/candidate.json --archive local-candidate/candidate.zip > plan.json

sudo python3 runtime/gmsl_deploy.py --plan plan.json \
  --candidate local-candidate/candidate.json --archive local-candidate/candidate.zip \
  --workspace /path/to/new-deployment-run
# After reviewing plan_only, repeat with --apply in the approved maintenance window.
```

本地路径需要经过确认的 ext4 启动树、目标可读的模块版本与符号证据，以及 `depmod`、`fdtoverlay` 和 `fdtget`。部署锁内复核目标和候选、保存备份，写入后读回文件及启动项。遇到 ABI 证据缺失、强制模块签名、签名启动项或厂商专用启动器，按实际 BSP 补齐证据或确定专用部署恢复步骤。重启后读回活动内核、驱动和设备树，确认解串芯片 ID，并在实际布线下验证全部请求流和并发。

A local candidate may use trusted prebuilt modules for the same board and BSP. Retain its manifest and archive, qualify them on the intended Jetson, and preview the selected extlinux entry and DTB merge. Activation requires post-boot readback and payload validation. Use the target BSP's deployment and recovery procedure for a different boot mechanism.

<a id="fg12-reference-discovery"></a>

### 精确 FG12 参考候选的首次相机识别 / First camera discovery on the qualified FG12 reference

[FG12-16CH / JP6.2 参考流程](gmsl-adaptation.md#fg12-jp62-reference)给出了可用公开模块与编出的 DTBO。使用本组合做发现启动须先确认实际载板、已知 FG12-16CH 型号、BSP 和启动树，并取得部署、恢复及相机识别授权。候选 `spec.json` 的 `camera_models` 填参考已验证的适用范围 `["Gemini 335Lg"]`。实际机型还读不到时，将 `request.json` 设置为 `reference_discovery: true`，省略 `camera_models`，`identity_confirmed` 记录已核实的板级组合。

目标字段使用 `platform=jetson_agx_orin_devkit`、`adapter=fg12_16ch`、`deserializer=MAX96712`、`overlay_variant=standard`、`driver_variant=full`、`kernel=5.15.148-tegra`、`l4t=36.4.3`、`compatible=nvidia,p3737-0000+p3701-0005`。已安装模块的目的目录取目标 `modinfo -n`，新增的 `g300` 和两个 `obc_max` 取公版安装脚本的内核 `updates/drivers/media/i2c`，`obc_cam_sync` 取 `updates/drivers/misc`。以基础 DTB 实际位置填写 `base_dtb`，overlay 目的文件为 `/boot/tegra234-p3737-camera-g300-fg12-overlay.dtbo`。

编包后执行本节的 ABI 核查和可回退部署预检。若实际设备从 APP 启动且当前根就是活动分区，在预检和应用命令中指定 `--active-boot-root /`。工具检查精确板级字段、8 个公开模块及 DTBO 的字节哈希，产出 `verification_purpose: camera_discovery`。按预检确认备份/恢复入口后执行，重启到原系统先检查实际 overlay 和解串器绑定，再用 [SDK 逐台读取 GMSL 身份并取流](gmsl-capture.md#gmsl-select-by-serial)。取得实际型号后按支持条件确认运行结果；遇到不匹配按预检的恢复方式回到原启动。时钟、固件、metadata 与真实帧仍须在本轮确认。

The opt-in discovery plan applies only to the exact qualified FG12/JP6.2 payload. Keep actual camera identity unknown in the request while listing verified compatibility in the candidate spec. The planner checks all payload hashes and target paths and labels this as camera discovery. After a reversible discovery boot, enumerate and verify each physical GMSL camera and its output before marking the task complete.

<a id="dual-system-slots"></a>

## 双系统槽位盘点 / Dual-system slot inventory

在实际 Jetson 上运行[槽位检查](../../runtime/gmsl_board.py)，保存当前运行的根分区、当前槽和下次启动槽。若另一槽已挂载，记录其盘上 OS 和 L4T；盘上版本和模块目录可用于选择候选，运行内核、设备树和相机仍以实际启动后的读回为准。已有多个挂载点时用 `--alternate-mount` 指定具体挂载根目录。另一槽未挂载时，报告保留缺项。已有切换脚本的机器先阅读脚本并核对目标槽和重启行为，按维护安排切换后重新采集。

```bash
python3 runtime/gmsl_board.py slots > slots.json
# If an alternate rootfs is already mounted and needs an explicit selection:
python3 runtime/gmsl_board.py slots --alternate-mount /mnt/other-app > slots.json
```

Before deployment, record the live root and both slot selections. Reconcile these with the intended system and the deployer's `prepared.json` write scope. Resolve a pending reboot into a different JetPack before relying on that reboot to activate the new driver. The alternate root's OS metadata describes its installation. Boot that slot to establish runtime behavior. [NVIDIA rootfs slots](https://docs.nvidia.com/jetson/archives/r39.2/DeveloperGuide/SD/RootFileSystem.html#managing-rootfs-slots-with-nvbootctrl)

<a id="fg12-chip-id"></a>

## FG12 解串器 ID 读回 / FG12 deserializer ID readback

加载驱动并启用 FG12 设备树后，先用 `identify-fg12` 枚举实际 mux 分支和绑定的 MAX96712。具备设备访问权限且本次操作独占相关相机节点时，加 `--read-id`。从 TCA9546 的 `channel-0` 至 `channel-3` 动态解析 Linux I²C 适配器。每条已确认分支上的目标地址为 `0x29`，通过一次组合事务选择 `0x004a` 并读取一个字节，MAX96712 的期望 ID 为 `0x20`。保存四条逐芯片结果。FG12 板级通过需要四个 ID 均匹配，可以在未接相机时验证。

```bash
python3 runtime/gmsl_board.py identify-fg12
sudo python3 runtime/gmsl_board.py identify-fg12 --read-id > fg12-id.json
```

The targeted read uses the already bound driver address while GMSL capture is idle. Serialize this operation with camera applications. A published driver can return success from probe after logging a serializer error. Use the four hardware reads for board acceptance. If cameras are attached, verify the required payload for each camera and the requested concurrent configuration. For shared VC failures, see the [FG12 A/C case](gmsl-adaptation.md#fg12-shared-vc). [ID value and probe test in Linux v6.1](https://github.com/torvalds/linux/blob/v6.1/drivers/staging/media/max96712/max96712.c)

## 检查与执行

在目标Jetson上准备计划和对应的已核验ZIP。运行目录应位于Skill安装目录之外，具有备份整个`/boot`和目标内核模块树的空间，且不能在这些保护目录内部。一次操作使用一个新目录。

```bash
# 只读检查；读取启动槽位等信息需要相应系统权限。
python3 runtime/gmsl_deploy.py \
  --plan plan.json --archive /path/to/driver.zip \
  --workspace /path/to/new-deployment-run

# 任务已授权系统部署、目标资源由本次维护独占后执行。
sudo python3 runtime/gmsl_deploy.py \
  --plan plan.json --archive /path/to/driver.zip \
  --workspace /path/to/new-deployment-run --apply
```

`--timeout`是每个外部辅助命令的秒数，默认120，可在1–3600之间明确指定。部署锁防止本工具并发运行，但不替代维护窗口；包管理器和其他管理员不能同时更改保护目录。

工具从精确脚本提取有限的复制、删除、条件和辅助命令，不把脚本交给任意shell解释。新语法或未登记改动会拒绝。所有源行、条件、实际目的路径和期望哈希保留在`prepared.json`。文件先写同目录临时文件，再替换目的项；保留已有目的文件的权限和所有者，新文件按当前umask及目录组继承规则设置。部署后再次核对文件字节、权限、所有者和启动项。

Jetson-IO直接由系统Python调用，禁用用户site和字节码写入，并使用独立缓存位置；不会经sudo加载另一套用户Python环境。随后执行指定内核的depmod。原有LINUX、INITRD、APPEND须在新的JetsonIO启动项中保留，overlay引用必须与本次复制目标一致，FDT必须实际存在。

## 已挂载的另一活动启动分区

只有核对目标机的实际挂载后，才把下面的示例路径替换成其挂载点。默认检查不创建运行目录或修改目标文件；检查与执行须使用相同参数。

```bash
python3 runtime/gmsl_deploy.py \
  --plan plan.json --archive /path/to/driver.zip \
  --workspace /path/to/new-deployment-run --active-boot-root /mnt/active-app
```

执行时在本次已授权的维护窗口内添加`--apply`并取得必要系统权限。核对包括活动槽位、APP/APP_b标签唯一性、块设备号、PARTUUID、文件系统UUID、ext4类型、完整分区挂载、可写性，以及目录句柄实际解析到的mount ID和inode。子目录挂载、遮蔽boot的其他文件系统、重复身份或只读挂载会拒绝。路径须无空白或shell特殊字符。`lsblk`的`MOUNTPOINTS`包含`/`不足以证明原辅助程序使用的单个`MOUNTPOINT`也是`/`，两种观察不一致时停止。

部署器将归档中的Image、DTB和DTBO复制动作明确扩展到活动分区，记录`active_boot_mirror`与原动作编号；不把当前根目录的`.orig`文件覆盖到活动分区。两处不同的原始文件由事务分别备份。以活动分区的默认启动项为基准，预检LINUX/INITRD目标文件，完成后核对两处extlinux内容一致，并在活动boot树读回LINUX、INITRD和FDT。

[适配层](../../runtime/gmsl_jetson_io.py)重新核对固定源码哈希，在独立进程内替换辅助程序的三个分区函数，通过持有目录句柄复用现有挂载。原厂源码文件保持不变；适配层不调用其挂载/卸载实现，延迟析构也不卸载现有目录。`logs/jetson_io.binding.json`保留选择依据，执行后再次核对绑定；出现漂移时保留现场并停止自动恢复。该机制仍要求独占维护，不保证能与其他管理员或包管理器并发修改启动文件。

这些路径已通过合成辅助程序、隔离文件树和独立进程检查；原生Jetson-IO在目标板上的实际行为仍待实机验证。挂载关系与字段说明参见Linux mountinfo及lsblk。

## 已登记的脚本修订

JetPack 6.2的两份Orin NX FG96脚本中，旧`max96712_orb.ko`清理条件缺少`]`前的空格。Bash将其解释为缺少结束参数的`[`命令；该错误在if条件内，即使`bash -e`也可能继续并跳过清理。

[修订记录](../../manifests/gmsl-script-repairs.json)锁定两个脚本的原SHA256、行号、原行和替换行。执行器只对这两个精确匹配应用已登记的条件修订，上游文件保持不变。不能把同一修订应用到另一版本或直接宣称厂商原脚本已修复。`runbook.json`中的`vendor_install_argv`仅保留源命令供核对，执行入口使用本工具。

同一载板在不同支持包中的header序号也可能不同：当前固定的JetPack 6.0 Orin NX脚本为1，JetPack 6.2对应脚本为2。执行器保留实际源参数，不能统一改成2或按`/dev/videoN`编号解释。

## GMSL 驱动安装失败后的恢复

使用本页部署工具时，先读本次运行目录里的状态。若为 `failed_file_state_restored`，核对读回记录和原失败原因；若为 `failed_recovery_required`，保留现场，按本次 `prepared.json` 记录的活动启动分区、模块目录和备份执行对应恢复，再读回。手工安装或其他安装器须使用各自的备份与记录。

## 运行记录和状态

| 状态/产物 | 含义及下一步 |
|---|---|
| `plan_only` | 输入与当前条件通过只读检查；没有安装 |
| `prepared.json`、`backup/` | 动作、来源和完整文件备份；每次写入前保存阶段记录 |
| `logs/*.started.json`、stdout/stderr | 外部命令PID、参数及输出；超时会处理本任务的原进程组 |
| `installed_files_verified_reboot_pending` | 磁盘文件、权限/所有者及启动字段读回通过；仍未重启、未验相机 |
| `failed_file_state_restored` | 部署失败，但本次明确范围的文件状态已恢复；命令仍返回失败 |
| `failed_recovery_required` | 有未预期改动、取消、进程状态不明或恢复失败；保留现场，不自动覆盖 |
| `blocked_before_mutation` | 尚未开始安装动作，前置条件或准备步骤失败 |

`receipt.json`在动作开始前标记`mutations_may_have_occurred`，不能把缺少完成记录解释成没有改动。辅助命令退出0也不作为成功证据；文件或元数据读回不符仍按失败处理。

只有确认没有未预期路径变更、没有检测到并发漂移且原辅助进程组已停止，工具才会尝试自动恢复。发现状态漂移、取消或未知进程状态时不自动恢复，以免把其他任务的变化一并覆盖。`after-failure.json`是现场观察，不表示其中所有变化已获准回退；应先核对回执与实际原因，再使用[文件恢复工具](gmsl.md)。不要重新记录状态来绕过漂移拒绝，也不要覆盖原运行目录重试。

安装成功后按维护安排重启，再读取实际内核/已加载模块、链路日志和每台相机的真实数据，并继续[多机验收](multi-camera.md)。文件恢复不恢复运行中的内核状态，也不是断电恢复或实际救援介质的验收。当前执行器已做隔离文件树与脚本行为对照，目标板上的原生Jetson-IO、depmod、重启和取流仍未实测。
