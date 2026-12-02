# USB 连接排查：相机不枚举、反复断连、被协商成 USB 2.0

## 适用条件

USB 接口的 RGB-D / ToF 相机在 Linux 或 Windows 主机的启动、开流或长时间运行阶段出现下列症状之一：

- 主机看不到设备，或只在部分端口可见；
- 设备在系统中反复出现、消失；
- 设备能出图，但链路速率明显低于设备设计带宽，高分辨率或多路流时卡顿、丢帧、停流。

本页只处理“主机能否稳定、以正确速率识别设备”。“已识别但帧率低/帧间隔跳变”请接 SDK 流诊断；“ROS 话题层面异常”请接 ROS 数据诊断。

实现应用热插拔恢复时，读[按SN恢复取流指南](../tasks/hotplug-recovery.md)：设备事件观察、旧对象清理、目标重开和真实数据恢复分别验收。Python事件示例只打印列表，不能单独完成恢复取流任务。

<a id="gemini-335lg-usb-mode"></a>

<a id="usb-after-gmsl"></a>

## 双接口相机从 GMSL 切回 USB 后不识别 / Camera not detected after switching from GMSL to USB

停止原采集，按铭牌查以下接法，再用支持数据传输的线直连供电充足的主机端口。 / Stop capture, confirm the exact model, then connect a data cable directly to a host port that can supply enough power.

- **Gemini 335Lg / Gemini 338Lg**：重新上电前将顶部同步口旁的拨档从 `M` 切到 `U`，合上盖。 / Set the switch beside the top sync port to `U` before power-up and close the cover. [拨档图 / Switch evidence](../tasks/gmsl.md#gemini-335lg-338lg-switch)
- **Gemini 345Lg**：换回该机的 USB 3.0 Type-C 数据口，核对 5 V、至少 1.5 A 供电。规格书接口章节未给出 `U/M` 档位。 / Use its USB 3.0 Type-C data port with 5 V and at least 1.5 A available. The interface section gives no switch setting. [接线依据 / Interface evidence](../tasks/gmsl.md#gemini-345lg-connections) · [供电 / Power](../../upstream/manuals/manual-2c41b6956d71fbdf/page-0040.md)
- **Gemini 305g**：用该机 Type-C USB 3.0 或 2.0。规格书将 USB 用于初始评估和配置，并列 USB 3 供电为 5 V、至少 700 mA。 / Use its Type-C USB 3.0 or 2.0 port for initial evaluation and configuration. The datasheet lists 5 V and at least 700 mA for USB 3. [接线依据 / Interface evidence](../tasks/gmsl.md#gemini-305g-connections) · [供电 / Power](../../upstream/manuals/manual-d5fe33370f40678e/page-0011.md)
- **Gemini 309g**：同步总表列 USB，SDK 规则有 PID `0845`。先按实机版本确认接法和切换条件。 / The sync overview lists USB and the SDK lists PID `0845`. Confirm the cable and mode selection for the hardware revision. [接口依据 / Connection evidence](../tasks/gmsl.md#gemini-309g-connections)
- **Gemini 301g / DaBai AL**：SDK USB 规则分别列 PID `0843` 与 `0A13`，接法与切换条件仍需实机版本或专用资料确认。 / The USB rules list PIDs `0843` and `0A13`, respectively. Confirm wiring and switching for the hardware revision. [枚举依据 / Enumeration evidence](../tasks/gmsl.md#gemini-301g-dabai-al-connections)

主机上用 Linux 的 `lsusb`、Windows 设备管理器或 macOS 的 `system_profiler SPUSBDataType` 检查该台设备。系统仍看不到时，先换已知良好的数据线和直连端口，核对供电。系统已枚举但应用看不到时，再检查匹配该型号的 SDK、权限和占用。恢复后按序列号核对身份并验证所需流的实际帧。

Check OS enumeration in Linux with `lsusb`, in Windows with Device Manager, or in macOS with `system_profiler SPUSBDataType`. If the OS cannot see the camera, check the cable, port and power. If it enumerates, check SDK compatibility, permissions and competing applications. Match the serial number and verify fresh frames.

## 分析已有 USB 断连记录 / Diagnose a recorded USB disconnect

将主机 USB 在位记录与同一设备、同一进程的逐流帧进度放在同一时间线上。两次采样之间只能给出断开或重新出现的区间。若设备重新枚举，先看原进程是否又收到了有效帧，再看是否只有重启后的新进程收到数据。缺少进程身份或帧记录时，报告能确认到哪一步。详见[按记录区分恢复方式](../tasks/hotplug-recovery.md#original-ros-subscriber)。

若记录从设备已经缺席时才开始，且后续缺少回归或数据推进观测，诊断结果应明确标为证据不足，并引用已有观测。用同一入口回放不同合法记录，按各自的事件定位；某次记录的固定行号仅用于引用该次结论。

If the recording starts with the device absent and ends before any return or progress is observed, explicitly report insufficient evidence and cite the observation. Derive citations from the recording under analysis.

Match USB presence samples to frame progress for the same camera and process. Use adjacent samples to bound a transition. Identify the first fresh frames in the original or replacement process, and record any gap that prevents a conclusion.

## 分层：先确认问题停在哪一层

USB 相机的可见性依次经过：**物理连接 → 操作系统枚举（描述符读取）→ 内核驱动绑定 → SDK 枚举并构建设备 → 应用打开设备**。每一步有各自的可观测证据，不要用后面的现象反推前面的结论。

| 层 | 只读观察 | 说明 |
|---|---|---|
| 物理连接 | 插头/触点是否松动、线缆有无破损 | 需目视；无法用命令代替 |
| OS 枚举 | `lsusb`、`lsusb -t`、内核日志 | 设备是否存在、端口、协商速率 |
| 权限 | `ls -l /dev/bus/usb/<bus>/<dev>` 与当前用户组 | 能看到设备但程序报打开失败 |
| SDK 枚举 | SDK 日志中的设备列表与“构建设备”记录 | 能看到但 SDK 不支持的型号或版本 |
| 应用 | 应用打开的序列号/端口 | 多设备时打开了错误的那台 |

## 症状 1：主机看不到相机

### 最小验证步骤

1. 固定一个端口，换一根已知良好的线，重新插拔，观察 OS 枚举：
   ```bash
   watch -n 1 lsusb -t
   ```
   应观察：设备节点出现后是否稳定保留、挂在哪个 Bus/端口、速率字段。

2. 查看枚举过程的内核日志（只读，保留时间戳便于与其它日志对齐）：
   ```bash
   dmesg --ctime | grep -Ei "usb|xhci|uvc" | tail -n 80
   ```
   应观察：是否有“new ... USB device”、“device descriptor read ... error”、“unable to enumerate”、“disconnect”。

3. 换端口：把主机前置口与后置口、Hub 与直连分别对比。变化若跟着**端口或 Hub**走，指向主机侧；若跟着**相机**走，指向相机或线缆。

4. 在能枚举的主机上用 SDK 自带枚举示例或 OrbbecViewer 看设备列表，并确认 SDK 版本声明支持该型号。系统能看到设备而SDK构建设备失败时，还需区分型号支持、运行库/扩展库、权限和占用；单凭该错误不能确定根因。

5. Linux 下若 `lsusb` 能列出、程序却打不开，检查设备节点权限：
   ```bash
   lsusb -d <VID>:<PID>            # 记录输出中的 Bus xxx Device yyy
   ls -l /dev/bus/usb/<bus>/<dev>  # 观察属主、组与权限位
   id                              # 当前用户所在组是否可读该节点
   ```
   应观察：核对实际进程的用户/组、设备访问错误码和容器设备映射；节点权限不足与明确的访问拒绝相符时，才进入权限分支。修改 udev 规则属于系统配置变更，应在取得上述权限证据后再做，改后重新拔插并重复 `lsusb`/应用打开验证。

Windows 下用设备管理器查看是否出现带黄色感叹号的未知设备或“USB 设备无法识别”，保存具体错误码、设备状态和拓扑；这些图标本身不能确定根因。

### 分支判读

- **换端口后出现**：主机端口或 Hub 问题。继续在该端口上换一台相机，确认问题是否只在端口层面。
- **换线后出现**：线缆或连接器。
- **任何主机、任何线都不出现**：相机侧供电或硬件。检查是否需要外部供电，供电是否接通。
- **系统能枚举、程序打不开**：优先检查权限、占用、运行库与SDK支持范围；必要时继续核对链路错误。

<a id="uvc-xu-control-failure"></a>

### UVC 控制请求失败（setXu） / UVC control transfer failure (setXu)

`setXu failed` 表示 SDK 向 UVC 扩展单元发送控制请求失败。它可能在相机打开后的初始化阶段出现。记录完整错误码、发生阶段、实际加载的 SDK、相机序列号和 USB 拓扑，立即复查系统是否仍能枚举目标。

- 如果同一台设备同时出现控制端点的 `transaction error`、USB 复位或描述符读取失败，或设备已从 USB 树消失，请用户检查相机和主机两端的插头及数据线。先在原端口重插目标，仍失败时换已知良好的数据线或主机直连口，每次只改一项。设备仍无法稳定枚举时，报告最后确认的状态及所需的物理操作。
- 恢复稳定枚举后，按序列号确认目标，保持原采集程序、SDK、参数和运行身份重试，确认取得真实帧并在释放设备后复查枚举。把重插后恢复与根因结论分开记录。
- 如果系统始终能稳定枚举，且没有同一设备的 USB 传输错误证据，先核对失败的控制请求、SDK 与固件兼容性及接口占用。

When the SDK reports `setXu failed`, record the exact error, stage, loaded SDK, serial number, and USB path, then recheck OS enumeration. If the same camera shows control-transfer errors, a USB reset, missing descriptors, or disappears, ask the user to check both connectors and the data cable and reseat the camera on the same port. Try a known-good cable or a direct host port one change at a time if needed. After enumeration returns, keep the same program, SDK, settings, and user identity, verify a fresh frame, and confirm the device remains enumerated after release. If enumeration stays stable without USB transfer errors, inspect the failed request, SDK and firmware compatibility, and interface ownership.

## Windows目标设备的PnP软件重启

适用于Windows原生任务：相机故障发生后，已保存失败现场、释放本任务SDK/Viewer/OpenCV对象，并确认系统中目标设备或其接口仍可定位。它是一次受控恢复操作，不是枚举步骤、固件修复或物理断电。WSL仍持有USB时先按[平台指导](../tasks/platform-installation.md)完成目标设备归还；不通过重启共享Hub、控制器或其它相机抢回设备。

先把客户指定序列号与Windows **device instance ID**、USB父子关系、物理端口对应起来；可从设备管理器“详细信息”的设备实例路径/父级开始，已有接口路径则按[接口到PnP映射](../tasks/lerobot.md#windows发现遗漏与实际相机身份)定位。复合相机的一个视频接口不等于整个物理设备，父设备重启会影响其所有子接口。只有友好名称或VID/PID不足以区分多台同型号；描述符失败变成未知设备时，须另有故障前的端口/身份对应证据，不能把任意未知USB设备当作目标。

下列查询用于核对**已经明确选择的单一实例**，不自动选择第一台。使用目标Windows上的PowerShell/PnpDevice模块，设置`$ObInstanceId`为完整实例路径后执行；把输出保存到本任务日志。

```powershell
if ([string]::IsNullOrWhiteSpace($ObInstanceId)) { throw 'Select an exact target instance first' }
$ObTarget = @(Get-PnpDevice -PresentOnly -ErrorAction Stop |
    Where-Object { $_.InstanceId -eq $ObInstanceId })
if ($ObTarget.Count -ne 1) { throw 'Target instance is absent or ambiguous' }
$ObTarget | Select-Object InstanceId, FriendlyName, Status, Class
Get-PnpDeviceProperty -InstanceId $ObInstanceId -ErrorAction Stop `
    -KeyName 'DEVPKEY_Device_Parent', 'DEVPKEY_Device_HardwareIds', 'DEVPKEY_Device_ProblemCode'
pnputil /enum-devices /instanceid "$ObInstanceId" /relations
if ($LASTEXITCODE -ne 0) { throw 'PnP relation query failed' }
```

核对父子范围、占用与本次恢复目标后，Windows10版本2004及以上可在具有系统所需管理员权限的终端对该实例执行以下**一次**重启。先查看目标系统`pnputil /?`确认语法；`/deviceid`表示匹配设备ID的多个设备，不可替代这里的单实例参数。不要加`/reboot`自动重启主机，也不把删除驱动或批量禁用设备夹带进此流程。

```powershell
pnputil /restart-device "$ObInstanceId"
$ObRestartExit = $LASTEXITCODE
if ($ObRestartExit -ne 0) { throw "PnP restart did not complete cleanly: $ObRestartExit" }
```

命令返回后，在客户允许的有界恢复时间内重新检查目标的存在、状态/问题码和父子关系；若实例路径变化，重新通过序列号与拓扑确认身份。友好名称出现、`Status=OK`或退出0都不足以确认恢复：重新枚举SDK，打开同一目标，恢复客户原请求，检查每路新时间戳与负载，再正常停止。超时、需要系统重启或身份不明时保留明确结果，停止自动重启循环；按目标环境安排进一步恢复。

分别保留重启前失败、实际PnP操作、恢复后结果和任何同时调整的停开间隔。重启后成功不能单独归因于增加等待，也不证明正常同对象重连已修复。不要将这条Windows流程套到Ethernet/GMSL、Linux接口重绑或固件恢复。命令版本与字段来源见[桌面访问来源说明](../../upstream/official-guides/known-public-fixes/desktop-camera-access.md)；当前候选仅完成文档检查，未执行PnP操作。

## 症状 2：反复断连重连

### USB2重试识别带来的固件复位

固定[Viewer说明](../../upstream/OrbbecSDK_v2/docs/tutorial/orbbecviewer.md)的`USB2 Repeat Identify`启用后，固件在检测到USB2连接时自动复位重试，最多三次。固定[C++属性](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)为`OB_PROP_DEVICE_USB2_REPEAT_IDENTIFY_BOOL`（141），用于避免USB3端口被误识别为USB2。该头文件还保留`OB_PROP_DEVICE_USB3_REPEAT_IDENTIFY_BOOL`兼容名称；固定[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp)只导出这个含`USB3`的名称，仍对应141及相同的USB2重试含义，不能按名称误当作另一种功能。

诊断时先按[属性流程](../tasks/parameters.md)核对目标设备是否可读该项，记录原开关、实际协商速率和复位时间，再与系统/SDK事件对照。此设置提供一种固件主动复位的可能原因，不凭几次断连就确定根因。只查询时不写开关；确需调整时保存原状态，处理本任务取流中断，按任务要求保留或恢复配置，并重新核对同一相机的协商速率和真实负载。文档中的三次是固件重试次数，不是应用反复写开关的次数，也不表示普通USB2端口或不合适的线缆能升级为USB3链路。实际型号/固件行为仍需目标组合验证。

### 最小验证步骤

1. 运行前开始持续记录内核日志，复现后停止：
   ```bash
   dmesg -T -w | tee /tmp/usb_event.log
   ```
   （若dmesg权限受限，使用获准的系统日志读取方式；加tail不会绕过权限。）

2. 同步记录 SDK 的设备事件日志（`Device removed` / `Device arrival` 等关键字），并记录复现时刻。

3. 对照观察：
   - 内核日志有 `disconnect` 且随后出现新的“new ... USB device”、SDK 同时报 removed/arrival → 总线层断开并重新枚举；固件复位、主机软件动作和物理连接异常都可能导致该现象。
   - 内核日志有 `reset` 但没有重新枚举 → 链路复位，可作为供电、线缆、主机控制器或设备复位的线索，不能据此确认某一个原因。
   - 内核日志有 `over-current` → 主机端口供电保护，先降低同口/同 Hub 的设备负载或改用带独立供电的 Hub。
   - 内核无 disconnect，但 SDK 报 removed → 需完整 SDK 日志确认是否是应用主动关闭或日志缺失，**不能直接定为物理断连**。

4. 交叉验证：同一相机换主机、同一主机换相机，各跑同样时长，看问题跟谁走。

### 分支判读与恢复条件

| 观察 | 优先方向 | 恢复条件（能证明方向正确） |
|---|---|---|
| 只在开流/升分辨率/多设备时断 | 供电、带宽、控制器或设备负载相关 | 改用独立供电 Hub / 减少同口设备后同样时长无重连 |
| 靠近某类无线设备、电源或大电流负载时断 | 电磁干扰 | 拉开距离或改用屏蔽更好的线后消除 |
| 跟某根线或某个端口走 | 线缆/端口 | 换件后稳定 |
| 跟同一台相机走 | 相机侧 | 换机后稳定 |

“重新拔插后恢复正常”只能作为一次已验证的恢复动作，不能当作根因；若相同条件下再次复发，根因仍未确定。

### 停流期间的USB队列错误

遇到`USB transfer queue exhausted`时，在客户原采集流程中记录开流、首帧、最后有效帧、`STOP_BEGIN`、`STOP_END`、对象释放及再次打开的时间；应用阶段标记使用同一主机单调时钟，同时保留SDK日志原始时间和时钟对应关系。不要为采日志在每帧回调中同步写盘，轻量记录方法见[ROS观测开销](ros-data-diagnostics.md#避免观测程序本身阻塞回调)。

先判断错误发生在持续采集、stop调用内部，还是stop返回后的释放阶段。分别检查该阶段是否退出/抛错、采集窗口内各目标流的帧号和时间戳、停流是否结束、下一轮是否取得新负载。macOS的C++ SDK2.10.6及Python实验替换SDK2.10.6组合曾在`STOP_BEGIN/STOP_END`之间记录该错误，随后仍能重新取帧；这说明错误与停流阶段相关，尚不足以认定无害、帧丢失或根因已修复。错误日志行数单独计数，不折算成丢帧数，也不能因进程退出0就忽略。

若同时怀疑设备掉线，将SDK设备事件、系统USB事件和采集阶段对齐。定时查询USB树只说明采样时刻是否在场，应记录轮询间隔；所有采样均在场仍可能漏掉两次采样之间的短暂事件。固件升级所要求的重启另列时间段，按[升级前后对照](../tasks/maintenance.md#升级前后的任务对照)复查原任务，不能把预期重启混入采集掉线统计。

## 症状 3：被协商为 USB 2.0

### 为什么不能只看“接口颜色”或“lsusb 有设备”

USB 2.0 / 3.x 的鉴定依据是**操作系统与设备协商出的链路速率和拓扑**。接口颜色只是主板或线缆的常见标识，不是协商结果；`lsusb` 能列出设备只说明设备完成了某种速率下的枚举，USB 3.x 的 SuperSpeed 差分对可能根本没有连通，此时设备依然会以 high-speed 枚举。

### 最小验证步骤（Linux）

```bash
lsusb -t
dmesg --ctime | grep -Ei "new .*speed usb device|SuperSpeed|high-speed" | tail -n 20
```

应观察：

- `lsusb -t` 中该设备所在树节点后的速率标记：`5000M`/`10000M` 为 USB 3.x，`480M` 为 USB 2.0；
- 同一 Hub/控制器下还挂了哪些设备（是否与其他高带宽设备共享）；
- 内核日志中该设备首次枚举时写的速率（`SuperSpeed` / `high-speed`）。

Windows下使用能显示实际连接速率的USB拓扑工具，读取目标设备的协商结果；设备管理器中仅有设备名称不够。

SDK 侧：开启 DEBUG 日志后，用枚举示例查看设备描述的连接类型或链路速率字段，作为辅助证据。OS协商速率是主要依据；SDK字段缺失或不一致时保留差异，不补造读数。

### 分支判读与恢复条件

| 证据组合 | 判断 | 下一步 |
|---|---|---|
| 同一相机换到另一 3.x 口为 `5000M` | 原端口或原口上的 Hub 不通 SuperSpeed | 使用已证实为 3.x 的端口，并记录对比 |
| 同一相机换线后变 3.x | 线缆不是 3.x 线或某一路差分对损坏 | 更换线缆后复测 |
| 任何口、任何线都只有 `480M`，另一台同型号相机正常 | 相机侧 3.x 通路问题 | 先确认不是驱动/BIOS 类设置，再做硬件层面的判断 |
| 所有相机在同一主机都只有 `480M` | 主机控制器驱动、Hub 或 BIOS 设置 | 对照另一台已知 3.x 主机 |

修改主机 USB 驱动、BIOS 中与 USB 相关的选项、xHCI 参数等属于系统级变更：应先保存改前证据（速率、拓扑、内核日志），一次只改一项，改后重新枚举并重复上面的验证，再决定是否保留。

## Linux反复开流：核对已有xHCI修复

在Linux的UVC bulk数据路径上，反复设置接口或清除端点halt后出现Transaction Error、`-EPROTO(-71)`或请求不完成时，除了链路证据，还应核对目标内核是否包含上游修复`25e531b422dc2ac90cdae3b6e74b5cdeb081440d`。[上游提交](https://github.com/torvalds/linux/commit/25e531b422dc2ac90cdae3b6e74b5cdeb081440d)说明：`xhci_endpoint_disable()`提前清空`host_ep->hcpriv`会让后续`endpoint_reset()`跳过主机端点状态复位。修复保留该指针，并补充带宽分配期间的生命期说明；[离线差异摘录](../../upstream/official-guides/known-public-fixes/linux-xhci-hcpriv.md)保留这两个文件的原始diff。

这一提交是匹配已知问题的入口，**单独一个-71不是根因证明**。它不是“ARM相机问题”的通用结论，也不适用于Windows原生WMF/DirectShow链路；其他传输、供电及设备侧错误仍按实际证据区分。

1. 记录实际运行内核、厂商BSP/构建身份、控制器与视频后端，取得与所启动内核和模块对应的厂商源/补丁清单。容器中的`uname -r`仍对应宿主；只检查容器软件包或某个未加载源码目录没有意义。
2. 核对上游提交是否已被合入、等效回移或在厂商分支中以另一实现修复；既检查`xhci_endpoint_disable`的控制流，也检查相应端点生命周期。不能全局搜索到别处的`hcpriv = NULL`就判定存在该问题，更不能把所有清空指针语句删除。只凭内核版本字符串也不能判断厂商是否回移过修复。
3. 已包含等效修复时不重复打补丁，沿实际错误条件继续诊断。确认为对应未修复路径时，优先使用匹配硬件/BSP且包含修复的正式内核；需要维护厂商内核时，围绕上述提交做受控回移，保留原镜像/模块、构建配置与恢复入口。内核、模块、设备树及启动项匹配由目标平台流程完成，不能使用另一平台的预编译文件。
4. 后续实机阶段先确认真正加载了目标镜像/模块，再按原任务相同相机、后端、流配置和停启次数验证；同时检查新帧/错误缓冲及内核日志。已有线程清理或等待间隔只能处理各自的问题，不能据“加等待后有图”宣称内核缺陷已修复。

软件重开成功、USB重插后恢复与根因修复分开记录。目标内核/正式包未知时列出具体缺失输入，保留已核对的上游修复，不要求Agent重新从零猜测同一问题，也不宣称原功能任务已经完成。

## SDK释放后UVC或HID接口未恢复绑定

仅在Linux目标相机仍存在、SDK客户端已停止，但原应由内核驱动管理的接口缺失时进入此分支。先按相机序列号在`/sys/bus/usb/devices`确认唯一父设备，并保存其VID/PID、拓扑和全部接口号/类/子类/当前`driver`链接；不硬编码旧总线号或视频节点。若匹配不唯一、仍有SDK/libusb客户端或接口由`usbfs`占用，先解决归属，不对它并发重绑。

按实际USB描述符确认相机的UVC控制/流接口组及HID接口。UVC控制类/子类为`0e/01`，流接口为`0e/02`；HID类为`03`。不能仅按相邻接口编号猜所有型号的分组，也不接管无关厂商接口。保留仍正常绑定的接口；HID确认无驱动时才考虑绑定`usbhid`。UVC控制接口无绑定时可绑定`uvcvideo`；若控制接口已绑定而所属流接口未恢复，需要在排他占用和已核对描述符条件下重绑该控制接口，由驱动重新管理其流接口。

绑定操作是将本次已核对的**USB接口名**（如从sysfs取得的`<device>:<configuration>.<interface>`，不是`/dev/videoN`）写入对应`/sys/bus/usb/drivers/uvcvideo/bind`或`usbhid/bind`；必要的解绑只写对应控制接口的`uvcvideo/unbind`。执行需要系统权限并限定目标，逐步检查返回结果和driver链接，设备重新枚举后重新核对身份，不继续使用旧路径。不要卸载全局模块、解绑整个USB控制器或重置共享hub。

最终检查目标接口的驱动、重新生成的视频/HID节点和普通用户权限，再让客户原消费者取得有效新帧并完成退出。sysfs写入成功不等于取流恢复；该流程只恢复主机接口绑定，不是设备断电复位，也不能声称解决所有持续USB事务错误。已进入持续错误的设备按其型号恢复流程处理。

## 独立验证与记录

任何“已恢复”的结论都要用与故障时**相同的配置**运行预先约定的复验时长后，再给出以下证据：

1. 连续的内核日志片段（含断连与重连时刻）；
2. 同一时刻的 `lsusb -t` 拓扑与速率；
3. SDK DEBUG 日志中的设备事件；
4. 应用层的帧到达是否连续（详见 SDK 流诊断）。

设备 VID:PID 可用于定位设备（产品公开信息），但不应把主机名、IP、序列号等环境专属信息写入可对外分享的文档。

## 相关公开资料

- SDK 安装与 udev 配置：[installation_and_development_guide.md](../../upstream/OrbbecSDK_v2/docs/tutorial/installation_and_development_guide.md)
- SDK 版本与设备支持：[OrbbecSDK_v2 releases](https://github.com/orbbec/OrbbecSDK_v2/releases)
