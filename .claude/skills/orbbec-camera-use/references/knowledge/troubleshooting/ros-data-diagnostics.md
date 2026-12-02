# ROS 数据诊断：发布端、传输层与订阅端分开看

## 适用条件

使用 `orbbec_camera` ROS 2封装时出现：`ros2 topic hz` / `rostopic hz` 显示的频率偏低或抖动、运行一段时间后停流、延迟变大、订阅程序收到空帧或尺寸不符的图像。

ROS 看到的频率是**订阅端收到消息的频率**，它同时受发布端、DDS/传输层、订阅端消费能力影响，不能单独作为“相机丢帧”的依据。先在**同一进程外的独立观测**下把这三段分开。

## 分层：一条图像消息经过的路径

| 段 | 内容 | 证据 |
|---|---|---|
| 发布端 | ROS 封装内部从 SDK 取原始帧、可能做对齐/点云/编码，再在回调中发布 | 发布端日志、发布端 CSV |
| 传输 | ROS 1 TCP/UDP 或 ROS 2 DDS（含共享内存与 QoS） | 同机订阅是否正常、QoS 是否兼容 |
| 订阅端 | 订阅 QoS、队列深度、回调耗时、序列化 | 订阅端独立统计 |

发布端又依赖于 SDK 原始流。如果发布端在 ROS 收到帧之前就异常，应转到 [SDK 原始流诊断](sdk-stream-diagnostics.md)。

## 第 0 步：固定“异常”的定义

先确认观测方式：是 hz 工具、图形化监视工具、自研订阅程序还是业务算法；记录采用的分辨率/FPS/格式以及观测到的具体数值和持续时长。不同工具对丢帧、延迟、跳号的统计口径不同，“看起来掉帧”可能是统计问题。

## 第 1 步：发布端证据

在 launch 参数中开启发布端丢帧日志与逐帧 CSV（以下命令针对固定的ROS 2源码；旧版本以所安装launch文件为准，ROS 1不直接套用此命令）：

```bash
# ROS 2
ros2 launch orbbec_camera gemini_330_series.launch.py serial_number:=<SERIAL> camera_name:=cam1 \
  enable_frame_drop_log:=true \
  frame_timestamp_csv_file:=/tmp/ob_frame_ts.csv
```

同时把 `log_level` 设为 `debug`。应观察：运行期间是否出现 `stage=SDK_RECEIVE`（ROS 收到 SDK 帧时已检测到不连续）与 `stage=ROS_PUBLISH`（ROS 发布前检测到不连续）两类记录，以及日志目录中新增的日志。

CSV 每路流有一组列，列前缀为流名（如 `depth_`、`color_`）：

| 列 | 判读 |
|---|---|
| `<流>_hardware_frame_number` | 逐帧检查连续性；跳号表示接收样本中的计数不连续，先查计数器/触发语义，不直接定位丢失层 |
| `<流>_sdk_frame_index` | SDK 帧序号；硬件连续而它跳号，需要核对两种计数器定义及采样窗口，不能仅凭两者差异确认丢失层 |
| `<流>_device_ts_delta_us` / `<流>_sensor_ts_delta_us` | 设备侧相邻帧时间差；约为N倍是缺帧候选，需排除触发间隔、曝光变化、重同步和采样问题 |
| `<流>_arrival_steady_delta_us` | 相邻两帧到达 ROS 回调的主机单调时间差 |
| `<流>_publish_steady_delta_us` | 相邻两帧发布前的主机单调时间差 |
| `<流>_arrival_to_publish_steady_us` | 收到帧到发布之间的耗时，增大说明封装内部处理或排队变慢 |
| `<流>_sdk_delay_from_system_us` / `<流>_sdk_delay_from_global_us` | 按帧计算的ROS接收时刻分别减SDK系统采样/全局映射时间。system项不是设备采集延迟；各项只在时钟同域、字段有效时有意义 |

判据与 SDK 一致：30 FPS 约 33333 us 一帧，15 FPS 约 66667 us；相邻间隔超过约 1.5 倍帧间隔记为一次异常。这是可调的监测阈值，不是统一验收指标；需排除曝光、触发、计数器重置等因素。

## 第 2 步：订阅端独立统计

用**独立进程**订阅并统计，不混在业务代码里。最小统计程序在每个消息上记录：收到时刻（单调时钟）、`header.stamp`、序号（ROS 1 用 `header.seq`，ROS 2 自行按流计数）、图像宽高、编码、`len(data)`：

```python
# ROS 2伪代码片段；ROS 1应使用stamp.secs/nsecs，勿直接照抄字段名
import time
from collections import deque
rows = deque(maxlen=4096)  # 示例上限；按窗口、消息率和内存预算选择
seq = overwritten = 0
def cb(msg):
    global seq, overwritten
    seq += 1
    now = time.monotonic()
    h = msg.header
    img = msg  # sensor_msgs/Image；CompressedImage 改看 msg.format 与压缩后长度
    if len(rows) == rows.maxlen:
        overwritten += 1
    rows.append((seq, h.stamp.sec, h.stamp.nanosec, now,
                 img.height, img.width, img.encoding, img.step, len(img.data)))
# 停止订阅后再批量输出rows，并报告seq/overwritten；环形记录不是全量日志。
```

建议同时比较三个间隔序列：相邻 `header.stamp` 之差、相邻到达时刻之差、以及两者之差随时间的变化。若前两者同时变大，上游变慢或丢帧；只有到达间隔变大而 `header.stamp` 间隔正常，说明消息已在发布端生成但传输/调度滞后。

订阅时避免因队列过小丢消息：ROS 1的subscriber queue和ROS 2的QoS深度应依据已测突发量及允许的内存/延迟预算设置有限上界，且 QoS 需与发布端兼容。不要预设所有图像发布者都使用best-effort；先用 `ros2 topic info -v <topic>` 确认实际端点。如果发布者为best-effort而订阅者要求reliable，两者不兼容时收不到消息；CameraInfo还可能使用独立QoS设置，具体见[消费指南](../tasks/ros2-consumer.md)。ROS 1 的 `header.seq` 在 ROS 2 中不存在，接收端本地计数只能记录收到了多少条，不能作为发送帧号来判定网络丢包。

### 避免观测程序本身阻塞回调

采集窗口内先做计数、主机单调时刻和消息header等轻量记录；把点云逐点解码、颜色统计、PNG/PLY编码与文件写出移到窗口结束后，或放入有容量上限的独立消费者。保存少量原始消息作为内容样本时，保留消息所有权并给每话题样本数及总字节数设上限。首个样本能检查布局与内容，不能代替持续负载、丢失、停启或全部帧有效性的检查。

每帧打印和同步写盘也会影响回调，示例采用有限环形记录；窗口超出容量时明确记录覆盖数。需要全量时间戳时采用有界批量写出并测量其开销，不能因优化统计程序而静默丢记录。队列和记录丢弃、DDS接收缺失、发布端缺失分别报告，单纯将耗时后移不能证明链路没有丢帧。

若用向量化替换逐点解析，先以同一份保存负载对照结果，核对`fields`的datatype/count/offset、`point_step`、`row_step`、端序、padding和实际长度；XYZ与packed RGB分别按真实字段解释。不得为提速写死连续float32布局，也不能把某个样本的颜色解析成功推广到其它PointCloud2布局。处理方法见[数据验证](../data-validation.md)。保留观测器版本、采集与解析各自耗时；对照时保持相机、发布器、profile及采样窗口一致，历史慢观测器的结果不重写为新版本通过。

## 第 3 步：传输层与订阅端应用

- **同机、缩小范围**：先在本机用最简订阅测试，排除跨机网络因素；
- **ROS 2 同机**：优先确认是否使用共享内存传输（如所用RMW支持的Fast DDS SHM；以实际版本与配置为准），再比较网络传输时的表现，对照结果仍须排除CPU/线程和配置差异，不能只凭两次结果归因；
- **减少订阅端负载**：只订阅一个话题、不保存、不画图，观察 `hz` 是否恢复，以区分订阅端处理能力；
- **多发布者/多设备**：多相机同时发布时的频率下降，需与 USB 控制器/Hub 带宽、CPU 负载一并核对。

### 大消息的Fast DDS进程配置

适用参考为macOS arm64、RoboStack Jazzy、Fast DDS 2.14.7、rmw_fastrtps_cpp/shared_cpp 8.4.4、Fast CDR 2.2.8。先核对实际加载版本；其它发行版按其XML schema和RMW处理逻辑另核。使用配置的目的是恢复目标消息传输，不以换RMW、缩小图像或收到少量消息替代客户原要求。

| 本地配置 | 用途与边界 |
| --- | --- |
| [shm-64m.xml](../references/fastdds/shm-64m.xml) | 选择一个64MiB的SHM段，关闭builtin transport。仅作为同机大消息的条件性参考，不是通用最佳值或全部传输路径的证明 |
| [udp-loop-rcv4m.xml](../references/fastdds/udp-loop-rcv4m.xml) | 显式UDPv4、127.0.0.1白名单、请求4MiB接收缓冲。只适用于同机回环对照，不能用于跨主机ROS通信；请求值不等于实际socket读回值 |

两份XML只配置participant传输，不替客户选择topic QoS。先核对发布/订阅实际可靠性、durability及队列；discovery返回UNKNOWN或depth=0时保留未知，不拿头文件类默认值填充实际端点值。

为相机节点与客户消费者分别传递同一绝对路径的`FASTRTPS_DEFAULT_PROFILES_FILE`和`RMW_IMPLEMENTATION=rmw_fastrtps_cpp`；同一机器使用同一正常用户、相同ROS域。限定在任务子进程或子shell，退出即撤回，不写全局shell配置、不改sysctl，也不清理其它任务的SHM文件。配置加载错误立即保留原日志；仅XML可解析不代表DDS实际采用了它。

**发现范围也是配置的一部分。** 在固定RMW 8.4.4中，LOCALHOST分支会追加自身的SHM/UDP并关闭builtin；因此`ROS_LOCALHOST_ONLY=1`与上述SHM文件配合时，不能称为“纯SHM”。此时设置`FASTDDS_BUILTIN_TRANSPORTS=LARGE_DATA`也不能证明生效。做UDP回环单独对照时，须按实际RMW确认没有LOCALHOST追加分支及继承的发现范围/静态peer配置；保留127.0.0.1白名单。XML选定传输、出现SHM文件或TCP连接，都不是逐消息路径证据。固定实现与字段定义见[版本来源说明](../../upstream/official-guides/known-public-fixes/macos-dds.md)。

先用与业务**相同或更大的实际序列化负载**比较，再检查真实图像/点云。不要把2,764,800字节图像或14,745,600字节合成消息的结果外推为约17.84MB的PointCloud2已通过；点数、`point_step`、`row_step`、实际data长度及CDR开销分别保留。SHM段需要给并发和在途消息留余量，不能只按一帧大小设置。64MiB也须结合实际流数、最大消息、队列、内存和观察窗口复验。

判定至少包含发送/接收数量、缺失序号、逐流新时间戳、消息内容、延迟及正常退出/再次启动。IMU可能早于首张图像开始接收，按每路实际首末时间计算，不能统一除图像窗口。只统计收到消息的延迟时同时报告丢失数量；主机UDP全局计数不能逐条归因为某相机帧。原始图像通过不补记压缩插件通过。需要跨主机或其它RMW时重新建立对应配置与负载对照。

## 症状分支

### A. “丢帧”或频率偏低

1. 发布端 CSV：`_arrival_steady_delta_us` 是否大于约 1.5 倍帧间隔。
2. 若发布端正常而订阅端 `hz` 偏低：查 QoS、队列、网络/DDS、订阅回调耗时。
3. 若到达也异常：看对应流 `_hardware_frame_number` 是否连续。
   - 连续 → 该观测计数器未见缺口，优先检查延迟或排队，检查 CPU 调度、封装内部对齐/点云处理、订阅端持帧；
   - 不连续 → 转 SDK 原始流的设备/链路分支。
4. 只对有证据的层做优化：自动曝光引起的触发时机变化、CPU 满载（降分辨率/FPS/流数、减少回调耗时）、ROS 2 传输压力、USB 共享带宽。优化后须用同一时长和同一观测工具复测。

缩小分辨率、FPS或流数可用作定位对照；最终仍需恢复客户原请求检查完整任务。对照通过不等于原规格已经满足，不能以永久降规格掩盖未完成的功能适配。

### B. 运行一段时间后停流

1. 订阅端停止收到消息后，**不能等下一帧才告警**。在订阅进程里用独立定时器记录最后一次收到消息的单调时刻，超过预设阈值打印一次（连续流可从3～5个帧间隔评估；外触发按预期触发周期设定）“无新帧”并记录当前 `header.stamp`。
2. 同时看发布端是否仍有该流的记录；发布端仍发布而订阅端无消息 → 传输、订阅进程或订阅端应用；发布端也停止 → 查 SDK 与内核日志。
3. 停流时段的 `dmesg` 是否出现 disconnect/reset；如有，先按 [USB 连接排查](usb-connection.md) 处理。

### C. 延迟变大

`_arrival_to_publish_steady_us` 或 `_sdk_delay_from_system_us` 增大时，重点看封装内部处理、编码/压缩、CPU。发布端正常而订阅端延迟增大时，重点看传输与订阅端缓冲。两者都要与消息到达间隔一起看，否则无法区分“消息晚了”和“队列积压”。

## 图像内容核对

- `sensor_msgs/Image`：`len(data) == height * step`，`step` 为每行字节数，可能大于 `width * 每像素字节数`（行对齐）。保存文件后回读核对上述等式与首末行内容。
- `sensor_msgs/CompressedImage`：`data` 是压缩数据，长度不等于 `height * step`，必须用独立解码器解出后再核对宽高；`format` 字段表示编码。
- `camera_info` 的宽高、畸变与图像话题变化应同步记录，图像属性变化需要回查发布端与链路本身，而不是只调整订阅。

## 时间戳与同步的常见误解

- `FrameSet` 中 depth 与 color 的帧时间戳相近或在同一个集合中，**不代表二者物理曝光同步**；设备配置和时间戳只能验证配置/时钟一致性；物理曝光同步还需独立光学或电气测量。
- 话题频率不等于设备曝光率：丢帧、重复发布、帧汇聚/同步等待都会改变发布频率。
- `header.stamp` 取决于封装配置使用设备时间还是主机时间，比较延迟前先确认它与 `arrival` 统计所用时钟的关系。

## 多设备时

多相机运行时，先建立单机基线，再按实际需求的启动时序进行多机对照；错峰仅为诊断变量，不能替代同时启动验收；对比单机与多机的发布端 CSV。多相机时间同步、验证的方法可参考 [multi_camera_synced_verification_tool](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_synced_verification_tool/multicamera_sync/Python/README.md) 与 [多相机时间同步示例](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_time_sync/image_sync_example_node.cpp)。

## 性能基线

[benchmark 示例](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/benchmark/gemini_330_series_benchmark.launch.py) 可在不修改业务代码的情况下建立发布端基线。参数与话题名以所安装版本中的 launch 文件为准。

## 相关公开资料

- [orbbec_camera 源码](https://github.com/orbbec/OrbbecSDK_ROS2)（`src/frame_timestamp_csv_logger.cpp` 中的 CSV 列定义与丢帧日志格式）
- [SDK timestamp.md](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md)
- [SDK performance_tuning.md](../../upstream/OrbbecSDK_v2/docs/tutorial/performance_tuning.md)
