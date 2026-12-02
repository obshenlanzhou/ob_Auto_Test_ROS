# SDK时间戳、资源基准与批量升级工具

这里描述固定SDK提交 `f5d59930ccb9a189f200e58fba4e2ae42664792d` 的三个工具。完整 `tools/` 子树已保存：41个文件，包含源码、构建文件与公开样例图片。它们调用SDK、自动打开设备，有的会改参数或升级固件；不能当作普通只读环境检查运行。当前只核对了源码和文件完整性，未运行设备工具。

## 构建与选择入口

从匹配的完整SDK工程构建，或按所选发行包的开发方式接入相同头文件/库。三个目标为`ob_timestamp_tracker`、`ob_benchmark`和`ob_multi_devices_firmware_update`，见 [tools/CMakeLists.txt](../../upstream/OrbbecSDK_v2/tools/CMakeLists.txt)。子目录CMake依赖上层定义的`ob::${OB_SDK_LIB_NAME}`；时间戳工具还需要`jsoncpp::jsoncpp`与Threads。仅将`tools/`复制到空目录执行CMake并不是完整构建入口；资料包也不包含全部平台依赖。

SDK的`ob_benchmark`与ROS包内同名工具是两个程序，启动前记录完整可执行路径、来源版本和参数，避免从PATH误选。保留原始工具；需要加入目标序列号筛选或改变测量项时，在独立应用中明确改动并重新验证，不把改过的程序当作原工具。

<a id="mipi-aarch64-timestamp-tracker"></a>

## MIPI 历史 Timestamp Tracker（SDK v2.4.3 aarch64）

MIPI 工具页所指的 `OrbbecSDK_v2.4.3_20250523_linux_aarch64.zip` 固定于 MIPI 仓库提交 `931a2d2414a0ac1afc959c6b125b2208c153d235`，Git blob 为 `50abe7bf7ef911529a37dba7ae2c2cdb8b99d692`，SHA-256 为 `815e2d3e3585121432c2c83fb3987059943b39cec8966fc1db6fb980710b707d`。运行前按实际可执行文件的版本选择对应说明。历史包的时长和输出以归档内 `examples/src/3.advanced.timestamp_tracker/timestamp_tracker.cpp` 为准，见第 151、253–269 和 501–510 行。此处核对的是源码，尚无该制品的现场运行记录。 [历史工具页](../../upstream/MIPI_Camera_Platform_Driver/tools/timestamp_tracker/ReadMe.md) · [固定官方归档](https://github.com/orbbec/MIPI_Camera_Platform_Driver/blob/931a2d2414a0ac1afc959c6b125b2208c153d235/tools/timestamp_tracker/OrbbecSDK_v2.4.3_20250523_linux_aarch64.zip)

历史 Tracker 取默认 Pipeline 的设备，CSV 写入相对工作目录的 `./output`，默认 **30 分钟**到点退出；工具页称默认持续到手动停止。可用 `-t 10` 指定 10 分钟。源码在初始阶段调用 `enableDeviceClockSync(60000)`（毫秒）和设备的 `timerSyncWithHost()`。选定采集时钟后记录这两项对时操作，并用独立工作目录保留 CSV。下文固定的新 SDK 工具打开全部设备，默认 60 分钟，CSV 写入当前工作目录。

归档提供示例源码和 CMake 入口。使用归档自己的 `examples/CMakeLists.txt` 构建 `ob_timestamp_tracker` 目标，再核对实际链接的 SDK。源码第 83–85 行在初始化时关闭深度、彩色和 IR 自动曝光，第 137–142 行依次请求彩色、深度、左右 IR、加速度计和陀螺仪六类档位。预先确认目标组合具备所需档位与属性写权限，授权后记录原 AE 状态。原样例仅停止 Pipeline，没有还原 AE。开流失败或采集退出后按实际目标核对并恢复原值。若某类流或 AE 设置不可用，或任务需要保持属性原状，使用只开启所需流且控制属性变更的采集程序。

The historical MIPI aarch64 archive uses the SDK's default device, writes CSVs under `./output`, and exits after 30 minutes by default. Its source also requests periodic device-clock sync at 60,000 ms and calls `timerSyncWithHost()` during setup. The current pinned SDK tool described below has different device, duration and output defaults. Identify the binary before collecting or interpreting timestamps.

Build `ob_timestamp_tracker` from the historical archive's example source. The example requests six stream profiles and disables depth, color and IR auto-exposure during setup. Check profile support and permission to change AE before use. Record the original settings, then restore and read them back after a completed or failed run. Use a task-specific capture application when the stock example's streams or property changes are unsuitable.

## Timestamp Tracker：范围与状态变化

[README](../../upstream/OrbbecSDK_v2/tools/timestamp_tracker/README.md)和[主程序](../../upstream/OrbbecSDK_v2/tools/timestamp_tracker/timestamp_tracker.cpp)的默认行为是打开**所有已连接设备**，持续60分钟。`deviceOverrides`只是按序列号覆盖流配置，不是允许设备名单；没有`--serial`筛选参数。只在本任务独占的目标环境使用，不能因只写了一台的override就认为其他相机不受影响。

| 选项 | 含义与单位 |
| --- | --- |
| `-t / --time` | 分钟；CLI覆盖JSON中的duration |
| `-i / --sync-interval` | 秒；0为开流前一次设备对时，正数为周期对时；SDK底层接口另用毫秒 |
| `-c / --config` | JSON流配置，包含全局streams与逐设备deviceOverrides |
| `-g / --generate-config` | 写默认配置并退出；使用新的输出路径，原实现可能覆盖同名文件 |
| `-l / --ldp` | 轮询间隔毫秒，夹到1000–10000ms；同时启用相关LDP/激光控制 |

`--help`与`--generate-config`在主函数创建Context前处理；正常采集会对时、关闭支持的深度/彩色AE，并写深度曝光3000us、彩色曝光30×100us，尝试启用global时间。参见 [collector](../../upstream/OrbbecSDK_v2/tools/timestamp_tracker/src/timestamp_collector.cpp)。停止流程恢复另行保存的LDP/激光值，但没有保存并恢复原AE、曝光或global开关。操作前记录这些实际值，结束后按目标型号恢复并读回；对时造成的时间轴变化也须单独记录。

LDP轮询只调用`getIntProperty(OB_PROP_LDP_MEASURE_DISTANCE_INT)`并丢弃返回值，读取异常也在该循环内捕获后忽略。它不将距离写入时间戳CSV，启用日志或程序持续运行不能证明有有效测距数据。客户要保存距离时，按[距离读取流程](parameters.md#ldp-distance-and-polling)在实际应用中保存返回值、读取时刻及错误；不要直接复用这个忽略结果的循环作为数据采集器。

选择明确合法profile；空宽高/FPS/格式是自动选择，不是某个固定性能配置。IMU选项同时开accel与gyro，采样率允许3.125HZ等字符串；不要用整数视频FPS假装所有IMU速率。部分collector启动失败时主程序可继续其他设备，最终退出0不能证明每台都取到数据；逐设备、逐流核对开始结果、CSV及实际帧。

## 时间戳CSV解释与回读

[CsvWriter](../../upstream/OrbbecSDK_v2/tools/timestamp_tracker/src/csv_writer.cpp)在第一帧到达后才按实际profile建文件，输出到当前工作目录；重跑同一命名组合可能覆盖旧文件，使用新的任务目录。每1,024,000条数据换卷，后缀`-2/-3`，约每100帧flush。每台所需流没有文件、仅有表头或末尾未正常关闭，都须保留为具体缺失。

| 字段 | 含义 |
| --- | --- |
| FrameIndex | SDK索引；不能自动等同硬件计数器 |
| FrameNumber | 设备metadata帧号，不支持时`n/a` |
| RecvTS(us) | Pipeline callback入口的应用接收时间，与SDK所选host clock同源 |
| SysTS / GlobalTS / DevTS | 分别为SDK接收、映射后帧时间、设备或host fallback帧时间，均为微秒 |
| SensorTS(us) | 仅视频列；缺metadata时`n/a` |
| Diff_SG / Diff_SD | 原程序计算的差值；global/device值为0时分别写`n/a` |

用原始列重新计算差值，先检查global有效性、时钟域和曝光参考点；不能只信差值列。`Diff_SD`在host fallback设备上不是采集到主机的延迟。文件名中的profile FPS只是配置帧率，实际吞吐需要事件计数及完整时间窗。队列为逐帧入队后后台写盘，磁盘慢或排队不能当作设备时钟漂移。

这些CSV不直接符合本仓库 [stream-evidence合同](stream-evidence.md)：缺少独立采集窗口、明确host/时钟身份及完整的任务环境记录；默认REALTIME的RecvTS也不能改列名就冒充monotonic_ns。需要转换时保留原CSV，记录字段/单位、计数器语义与时钟映射，再交独立工具检查。[官方样例图片](../../upstream/OrbbecSDK_v2/tools/timestamp_tracker/samples/README.md)属于公开示例结果，不是客户设备或本仓库实测。

## SDK Benchmark：资源消耗和数据效果分开

[性能配置](../../upstream/OrbbecSDK_v2/tools/benchmark/config/PerformanceConfig.hpp)固定轮换四组：深度/彩色/双IR、软件D2C、点云、RGB点云；每组约5分钟，前有2秒稳定等待。大量profile字段使用ANY，选择结果随设备变化，不适合直接比较两次不同配置的性能。它也遍历全部连接设备，并改变曝光、硬件降噪和处理链。

输出`summary.csv`和`0.csv`等当前目录文件，CPU/内存是本进程的采样统计。[Linux实现](../../upstream/OrbbecSDK_v2/tools/benchmark/src/SystemInfosManager.cpp)解析`top`进程CPU及`/proc/self/status`的VmRSS；Windows用进程CPU时间并除以逻辑处理器数，不能不说明归一化方式就跨OS比较百分比。负值、命令失败或空采样不应参加有效平均值。

资源CSV没有验证每台每流的实际FPS、深度负载、点云几何或物理同步。时差日志与tracker也不同：benchmark未对global=0作同样的无效保护。保留各阶段实际配置、独立负载/帧率读回与资源采样，再报告是否满足[多机合同](multi-camera.md)；不用低CPU或生成CSV替代相机任务通过。

## 多设备固件更新：目标与结果逐台确认

[升级工具](../../upstream/OrbbecSDK_v2/tools/multi_devices_firmware_update/README.md)接受一个`.bin/.img`路径，顺序处理全部枚举设备，没有目标序列号白名单。传参检查只检查扩展名，不证明文件存在、来自正式发布或适配型号。普通诊断不默认运行；仅在明确授权批量升级、所有连接设备都属于该批任务、匹配固件及恢复条件齐备时使用。

原文排除Femto Mega、Femto Mega I和Femto Bolt，不能推广为通用批量升级器。`STAT_DONE_REBOOT_AND_REUPDATE`触发重启/重连和第二次更新，最后还会重启成功列表中的设备。具体实现见 [源码](../../upstream/OrbbecSDK_v2/tools/multi_devices_firmware_update/multi_devices_firmware_update.cpp)。保存逐台状态、Mismatch/Failure及二次更新结果；主函数打印汇总后可返回0，即使失败列表非空，不能据退出码判断整批通过。

最终逐序列号重新打开，读回实际固件/ISP版本并按[维护流程](maintenance.md)确认配置和真实RGB/深度负载。源码中的Success状态及发出reboot指令都没有提供这一独立验证；重连失败时保留现场并按该型号正式恢复流程处理。
