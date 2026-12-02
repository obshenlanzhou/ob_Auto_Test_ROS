# 诊断与恢复

按第一处有效错误收集环境、目标设备、实际配置和时间窗，分离资料缺项、网络下载问题、依赖冲突、产品bug和硬件状态。

- 运行时或依赖缺失：在实际运行采集程序的主机检查解释器、构建工具、包版本和架构。先使用客户已有项目环境或匹配的本地包，确有缺项且允许安装时按平台在项目目录准备。安装命令退出后检查实际解释器或库能否加载，再运行原采集入口。依赖准备的报错发生在开流前时，保留该阶段的错误和已经验证的结果。[依赖与版本选择](tasks/environment.md#sdk-source-selection) · [Windows 项目内 Python](tasks/platform-installation.md#native-windows-python-bootstrap)

- 找不到设备：核对物理接口、供电、OS枚举、权限、占用、SDK支持范围；不自动升级固件。
- 设备打开报权限错误：Linux USB 先按[官方 udev 规则与原用户复测](tasks/environment.md#linux-usb-permissions)检查；macOS 原生 SDK 按[原生 USB 打开检查](tasks/platform-installation.md#macos-native-camera-open)核对。
- 能打开但无帧：查实际profile、触发源、带宽、连接与首帧等待；Windows 网口相机已启动流但零帧时，核对[实际收包进程和入站 UDP 策略](tasks/network-camera.md#windows-ethernet-no-frames)。
- 首次可用但重开失败：分别核对同对象/新进程及后台线程、句柄与队列释放，再按[停开间隔诊断](troubleshooting/sdk-stream-diagnostics.md#首次能取流立即重开却无帧)区分真实间隔与首帧预算。恢复后必须实收数据。
- 实际帧已收到但写盘失败：按[输出卷、写入权限及读回验证](data-validation.md#capture-write-failure)处理。
- 文件已生成但不可用：按[保存与重跑](data-validation.md#saved-image-readback)检查容器校验、完整解码及同源像素，复用可靠编码器；保留原文件，不只修改检查器预期。
- SDK/wrapper版本错配：记录实际库/模块路径，按匹配资料更正；安装包标称版本不代替运行时。

When setup fails, check the runtime and the selected dependency on the camera host. Use a compatible project environment or local package when available. If installation is permitted, resolve the missing dependency in the project and verify the interpreter or library before retrying capture.

<a id="investigate-when-blocked"></a>

## 现成流程卡住时继续排查 / Investigate when the normal route stops

1. 在实际运行的主机、容器或来宾系统验证首个失败阶段。记录原命令、错误码、运行身份、设备标识、软件版本、已通过的前一步和当前仍未知的事实。用户没给环境清单时，先读本次可以直接取得的系统、项目、设备和日志信息。
2. 用准确报错和失败阶段查 Skill 随附的安装教程、故障指南和对应源码。阅读正文和适用条件。资料有缺口时，按实际设备、接口、版本或源码符号继续查官方文档、源码或发布记录。有已知原文路径可直接查，有缺页、索引不可用或网络受限时改用仍可用的资料入口。 [按证据检索](query-workflow.md#local-follow-up)
3. 从证据选一个能区分可能原因的检查。先做只读或可逆检查。保持其他条件一致，在原入口验证结果，再按新证据决定下一步。没有现成安装包时，核对客户项目或适用官方源码是否存在可验证的构建、适配或替代入口，并按原任务和已有授权执行。继续交付不依赖未知条件的部分。
4. 当授权或范围可能阻止下一步时，从客户要求确认目标、允许的操作和限制，核对具体是哪项操作受限。在许可范围内读取系统或 SDK 已提供的设备清单以确认目标。打开相机、启动流和变更配置按客户要求限定到目标设备、接口或进程。用实际操作或最小等价检查验证权限，并在范围内尝试仍可行的路径。
5. 对确实读不到、且会改变下一步的事实，说明已核对的证据和具体缺项，向用户索取最少的信息。记录权限、物理状态或资料访问受限的位置，以便提供信息后继续验证。

When a procedure stalls, identify the first failing stage and gather facts on the actual execution host. Follow the bundled guide to the relevant original source. Check matching official documentation, source or release notes for gaps. Use a discriminating check or an authorized alternative and verify it at the original entry point. If scope or permissions appear to block progress, identify the specific restricted action from the customer’s request. Use available inventory within scope to narrow the target, test permissions at the intended operation or its closest equivalent, and pursue a route within scope. Ask only for a fact that remains material and inaccessible.

## 先在客户实际后端定位 / Diagnose the selected backend first

先用工程选定的SDK/ROS/视频后端复现同一目标和配置，按[复现采集失败并验证恢复](tasks/diagnostics-and-time.md#复现采集失败并验证恢复--reproduce-a-capture-failure-and-verify-recovery)保留首个有效错误与重跑结果。原生SDK打开失败时，AVFoundation、OpenCV、Viewer或系统相机应用的结果属于另一条路径；只有为区分具体疑点而需要时才做对照，并先释放原采集端。系统相机索引0不保证是同一Orbbec设备，必须重新映射身份。权限调查见[macOS后端与授权](tasks/platform-installation.md#macos的相机授权与opencv打开失败)，管理员成功不直接证明TCC是根因。

枚举可见但第二次打开失败时，先核对原进程的句柄；网口设备可再按[访问状态与后端](tasks/stream-configuration.md#访问模式与后端)检查设备侧控制权。诊断命令也会持有相机、线程和子进程。启动外部采集工具时记录PID与子进程关系，在完成、异常或调用中断后结束并等待本次进程退出，再尝试原工程；SSH命令返回或管道末尾退出不证明采集子进程已结束。进程归属以本次启动记录、命令、工作目录和实际句柄共同判断，不能只凭名称匹配全局`pkill`。`lsof`中的只读项目文件访问也不单独证明它占用相机。共享相机/授权服务不是本次采集子进程，不能为了SDK开流而反复终止它们；涉及系统设置的干预沿用当前授权和明确恢复条件。

When a diagnostic command is interrupted, check its original process before launching another capture. Stop and reap only processes owned by this task; a successful command wrapper or an open project file is not camera-release evidence. Return to the requested application/backend and verify fresh payload after recovery.

复用已确认的恢复方法时保留原设置与适用版本。重复失败先诊断原因，不盲目改超时或加等待。普通依赖修复可按现有授权进行；固件、内核、网络和设备控制要有具体目标与恢复条件，不因Skill扩大授权。

输出：已观察事实、原因证据、修复/规避、实际重跑结果、未解决项。候选源码补丁与正式修复发布分开；不自动提交PR或发送外部消息。

[按症状选择相机技术诊断](troubleshooting/README.md)：连接、SDK数据流、ROS数据消费及资源/格式检查。

遇到“升级固件或 SDK 能解决吗”时，按[症状匹配发布修复 / Match a symptom to a released firmware or SDK fix](product-compatibility.md#upgrade-for-a-symptom)核对，并给出可复验的版本结论。
