# USB热插拔：设备事件、指定相机恢复与收尾

对应T-C12-002。目标是在约定USB断开/重接后，恢复**同一指定相机、原请求的流配置和真实数据**。仅打印added/removed不算恢复。总线、供电和权限问题沿用[USB连接排查](../troubleshooting/usb-connection.md)，无需重新把已确认的问题从头排查。

固定来源为SDK `f5d59930ccb9a189f200e58fba4e2ae42664792d`与Python绑定`68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2`。本页是应用实现指南，未验证实际拔插、回调线程时序或所有设备组合；它不构成Ethernet断链或GMSL重新上电的通用恢复承诺。

帧队列和像素缓冲的释放规则见[帧所有权](frame-lifetime.md)。尤其是固定Python Pipeline的stop会记录并吞下部分底层异常，不能把没有Python异常当作恢复流程已完成清理。

## 原例能做什么

- Python [05_hot_plug.py](../../upstream/pyorbbecsdk/examples/advanced/05_hot_plug.py)只创建Context、注册事件、查询/打印设备列表和等待，没有创建Pipeline或启动流。源码中导入Pipeline、定义全局变量不代表执行了取流。
- C++ [common_usages.cpp](../../upstream/OrbbecSDK_v2/examples/3.advanced.common_usages/common_usages.cpp)演示插入后创建Pipeline，但在没有当前device时选择新增列表索引0；移除时按当前SN释放对象。它不能直接保证重开原目标SN，局部锁也不能当作所有线程和对象访问已完整串行化的证明。
- 本包[单次采集起点](../../examples/reused/python/sdk_capture.py)没有热插拔循环。客户要求在现有工程增加恢复能力时，按下面的控制流程组合官方接口并修改该工程；不以运行另一个专用程序代替集成交付。

## 入口、对象与身份

| 目的 | C++ | Python |
| --- | --- | --- |
| 注册并保存ID | `ctx.registerDeviceChangedCallback(callback)` | `ctx.register_device_changed_callback(callback)` |
| 注销该注册 | `ctx.unregisterDeviceChangedCallback(id)` | `ctx.unregister_device_changed_callback(id)` |
| 获取当前设备列表 | `ctx.queryDeviceList()` | `ctx.query_devices()` |
| 从列表按SN打开 | `list->getDeviceBySN(serial)` | `devices.get_device_by_serial_number(serial)` |
| 绑定已选设备 | `ob::Pipeline(device)` | `Pipeline(device)` |
| 打开后读回SN | `device->getDeviceInfo()->getSerialNumber()` | `device.get_device_info().get_serial_number()` |

<a id="device-list-identity"></a>

### 从设备列表识别原相机 / Identify the same camera in the device list after reconnect

On disconnect and reconnect, inspect the removed and added device lists. Match the serial number of the returning camera to the original target. A list index can change when the SDK re-enumerates the devices.

签名与所有权依据：[Context C接口](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Context.h)、[C++ Context封装](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Context.hpp)、[Python Context绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/context.cpp)、[Python设备列表绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)。回调参数顺序为**removed_list、added_list**；记录列表中的SN/UID/接口身份，不用到达顺序或索引作为固定身份。

新代码优先使用register/unregister这一对接口并保存返回ID。固定C++旧`setDeviceChangedCallback`实现先注销自身保存的legacy ID再注册新回调，虽然旁边注释仍写支持多次追加；Python旧set绑定调用的也是该封装。不要靠重复set叠加监听者，或用自己猜测的ID注销。C API检查error和声明的无效ID常量，C++/Python处理实际异常；不要凭整数是否非零猜注册成功。

C接口回调返回的两个DeviceList要求调用方释放；C++封装把它们交给共享所有权对象，Python沿用绑定对象管理，不能再照抄C的手动delete。回调中仅复制所需身份和事件时间到应用队列，尽快返回；不要打开相机、重配属性或等待stop/join。Python取得GIL只说明进入Python解释器的条件，不能据此推断回调在主线程或设备操作已串行。

## 控制流程

For USB reconnection, keep the Context and callback registration alive, but perform device operations on the control thread. After removal, stop the old pipeline and consumers, then release their frames and objects once no worker still uses them. After a fresh enumeration confirms the same serial, create a new device and pipeline, restore the requested profiles, and verify fresh payloads from every required stream. An added event alone does not prove recovery.

1. **准备**：固定目标SN、型号、固件、接口、SDK/wrapper与原请求profile。记录曝光/预设/对齐/滤波/时间配置中本任务需要恢复的项，以及原始payload验证方式。无SN、重复SN或身份矛盾时先明确额外身份规则，不能默默退回索引0。
2. **建立监听**：保持同一Context存活，注册回调并保存ID，然后查询当前设备列表。回调与初次枚举可能重叠；按目标身份和当前状态去重，并通过新鲜枚举确认事件，不把重复added当成第二次开流命令。
3. **启动目标**：由唯一拥有Device/Pipeline的控制线程按SN打开，读回设备身份，查询实际支持profile并绑定Pipeline。新建一次连接代号；帧回调将该代号与负载一起送到有界队列。启动成功后实际消费并核对目标帧，再标记“正在取流”。
4. **目标移除**：记录事件、流错误、最后有效帧和主机单调时间；控制线程结束旧Pipeline，停止该对象的消费者并收尾文件，释放旧Device/Frame引用。断连后的stop可能报错，要保存错误并完成可行的清理；不要持有回调需要的应用锁去等待停止。
5. **等待重接**：其他相机的added/removed不能改变目标身份。队列溢出、回调读取身份失败或事件与现态矛盾时，标记事件记录不完整并重新枚举核对；不能静默丢事件后仍宣称观察完整。等待和重试次数有预先约定的上限，不持续占用共享设备试错。
6. **重建**：新鲜设备列表确认同一目标SN后，创建新的Device/Pipeline；重新查询支持性、实际profile、标定和深度scale，按原请求恢复配置并读回。不要把旧句柄或旧支持列表直接用于重连设备；配置失败时保留具体缺项，不降低分辨率或减少流来宣布恢复。
7. **核对恢复数据**：消费新连接代号的真实负载，拒绝旧队列/显示缓存的尾帧；逐流核对格式、尺寸、帧率、内参/单位与有效数据。设备帧号、设备时间可能重置，保留原值并按连接代号分段；重置既不能当作新数据的唯一证据，也不能被改写成连续时钟。
8. **退出**：先设置退出状态，禁止新的打开/重试；从控制线程注销保存的回调ID，按目标版本的生命周期规则收尾在途回调、队列、Pipeline和消费者，最后释放Context。注销不等于应用已清空队列，也不能直接推断任何在途回调均已退出。禁止在该回调内等待自身结束。

`wait_for_frames`/相应等待操作使用有界超时，让控制线程能处理事件和退出；超时不等于设备一定拔出，需结合事件、当前身份和SDK错误。新增一条“设备已插入”日志不能绕过旧对象清理和新帧核对。

如果主线程负责等待退出，顺序是：主线程设置stopping并投递退出请求 → 控制线程完成回调注销及其拥有资源的清理 → 控制线程返回 → 主线程的有界join完成，再释放主线程仍持有的Context等引用。不能先等控制线程退出，再要求它执行注销。join或在途回调等待超时须记录为清理未完成，不伪造“已释放”，也不在回调中等待控制线程完成自身相关的清理。

超时分支不能继续执行依赖“线程已退出”的Context/队列释放。退出状态先阻止新的工作；应用须追踪仍在使用这些对象的回调和消费者，完成收尾后再释放。若本次期限内无法完成，保留资源所有权和未完成状态，不启动新的恢复循环，也不把旧线程尚存时的再次打开算作重开验证。

在Python工程中，属性写入前先保存可恢复的原值；缺少原值时不能声称可以恢复。固定[Pipeline绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp)的stop会捕获部分异常、打印停止错误后返回，因此需要保留该任务的SDK日志，并结合对象状态判断收尾。无错误打印、注销返回或进程退出均不证明原生资源释放。对可能阻塞的原生调用，可按客户工程的进程/线程模型采用有界监督；选择独立进程时，属性原值应持久化以保留故障恢复依据。

<a id="process-recovery"></a>

<a id="释放相机并验证新进程恢复取流--release-the-camera-and-verify-capture-in-a-new-process"></a>

### 连接中断后释放原相机并恢复取流 / Resume capture in a new process after a camera disconnect

连接恢复后先记录原采集进程是否收到了目标相机的新帧。如果工程允许通过新进程恢复，监督程序可观察指定序列号的离开与返回，由[控制线程完成回调收尾 / Stop callback capture from the control thread](frame-lifetime.md#callback-shutdown)，等自己启动的旧采集进程退出，再以相同序列号、原配置和新输出目录启动一次。ROS 2 同时检查旧 launch 的驱动和消费者都已退出。在 Linux 容器中，USB 设备号可能随重新枚举改变；以目标序列号找到当前节点，核对容器对该节点的访问。记录新消费者各流实际收到的数据窗口，将这种恢复标为“进程级自动重开”。保留[原始错误与设备读回 / original failure and recovered frame](diagnostics-and-time.md#reproduce-capture-failure)。

For [fresh frame checks after restarting capture](capture.md#verify-reopened-streams), keep the initial and recovered samples separate. To classify an existing log, [check original and replacement consumers separately](#original-ros-subscriber). For process-level recovery, wait for the owned capture process to exit, resolve the returning camera by serial, and reopen it with the original profiles and a fresh output path. A Linux container pinned to the previous USB device node may need access to the newly enumerated node. Check fresh frames from each requested stream and record whether recovery needed operator intervention.

<a id="original-ros-subscriber"></a>

### ROS 2 断开和重新枚举后检查原订阅者 / Check the original ROS subscriber after USB recovery

审阅已有断连记录时，按设备身份、进程和流对齐 USB 在位采样、应用日志与有效帧序列。最后一次正常与首次异常观测给出故障区间；恢复同样由最后一次停滞与首次新帧界定。时间来自不同钟域时先核对依据。

For recorded disconnects, [check the recorded frame counts, time range and sample provenance](record-replay.md#playback-sessions). Keep USB presence and per-stream data progress separate. Fresh data in the original process shows that capture resumed there. Data only after relaunch shows recovery in the new process. A reappearing USB device without fresh frames establishes enumeration only. If the recording ends or lacks process identity, report which conclusion remains unresolved.

ROS 2 采集中发生 USB 中断后，若日志出现 `device connection/initialization in progress, ignoring disconnect event`，[该版驱动的断开回调](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp)会在此分支提前返回。先按目标身份对齐断开、重新枚举及原订阅者各流最后一帧的时间。若原订阅停更，保留现场，再单独记录重启后首个有效负载，可区分自动恢复和人工重开。

在 WSL2 中，`usbipd detach` 会中断指定设备向来宾的 USB/IP 转发。重新附加后，按原设备身份找到新建的 USB 节点，核对运行 ROS 的用户对该节点的权限。先观察仍在运行的驱动是否重新匹配同一设备、原消费者是否收到新的彩色和深度，再决定是否重启。记录人工重新附加与应用自动恢复各自的时刻。主机端物理拔线属于另一种故障条件。[WSL2 设备附加与释放](platform-installation.md)

For a WSL2 USB/IP interruption, reattach the assigned device, resolve its new guest node, and check access for the ROS user. Inspect the original subscriber for fresh frames before restarting it. For process-level recovery, wait for the owned capture process to exit before restarting the same device and configuration. Record the reopen wait, the first fresh frame and the operator’s reattachment separately from the driver’s recovery.

## 输出与验收

保存`environment.json`、原请求/实际配置、目标身份、按连接代号分组的事件和帧记录、原始数据/读回结果、错误与收尾日志。真实SN等只放本地任务证据；可对外分享报告使用一致的替代标识，不写入通用Skill正文。

[时间线工具](stream-evidence.md)只检查其schema声明的逐流事件、计数与时间字段。属性恢复、物理插回到有效负载的截止时间、回调与线程收尾另由任务级证据判断；不能把该工具的`pass`当作整个热插拔任务通过。

| 检查 | 通过条件 |
| --- | --- |
| 断开前 | 指定目标的全部请求流已产生可独立解读的数据，具有基准配置与负载。 |
| 事件观察 | 目标移除、重接和SDK错误完整记录；列表参数顺序正确、身份一致。只观察日志不等于取流恢复。 |
| 身份保护 | 插入另一台相机、枚举顺序改变、重复通知均不打开错误设备，不创建重复Pipeline。 |
| 配置恢复 | 重接后的全部请求流/profile、必要属性与标定/单位核对完成；不能以默认值或部分流替代原目标。 |
| 数据恢复 | 新连接代号内有逐流真实有效帧，并在约定持续窗口满足原定帧率/丢失与质量要求；缓存旧帧不计。 |
| 时间 | 分别记录物理插回、SDK added、打开、start和第一份有效负载时刻；只有added时间时，不能将其耗时冒充从物理插回开始的恢复时延。阈值需事先约定。 |
| 收尾 | 注册ID被注销、控制线程不再重试、队列/文件正确关闭；后续同进程/新进程重开分别验证，不以析构或退出0替代。 |

T-C12-002保留原定断开5秒再插回的场景。增加第二相机干扰、重复事件、恢复中退出、目标未重现等必要边界；每项记录本次使用的操作系统和连接拓扑，不外推全平台。当前仅补齐使用和验收说明，匹配版本的恢复程序、真实事件和数据仍待执行验证。

图像质量判据要绑定测试场景。均匀目标、暗场或遮挡可能产生全黑/近似单色的有效彩色帧，不能把“非全零且非单色”无条件作为恢复成功门槛。结合格式/尺寸/负载、流身份和时间推进检查；需要排除旧画面或核对图像响应时，使用有预期变化的受控场景并保留原始帧。
