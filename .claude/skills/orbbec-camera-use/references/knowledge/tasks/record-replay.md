# SDK 录制/回放 与 ROS 2 录包/回放

## 保存相机数据并验证离线回放 / Record and replay once

1. 选好工程实际需要的流和 profile，确认每路已有有效数据，输出路径可写、空间足够。首次部署或改配置后，可先用相同流组合短录一段并正常关闭，确认可以回放，再录任务要求的时长。
2. 正式录制时记录各必需流的帧数、首末时间和异常间隔。遇到掉帧或队列积压，先对照实时采集与录制两侧的计数，再查写盘吞吐和回调中的耗时处理。调整流配置后重新标明测试条件。
3. 按所用接口正常结束录制并释放相机。让原工程的消费者只从文件读取，按帧号或原始时间选取对应样本。彩色图检查解码后尺寸、颜色和原处理输出；深度图检查相同像素或 ROI 的有效性、数值及单位。是否需要逐帧无损或长时间连续性，由任务要求决定。

Use the requested stream profiles and check that each is producing usable data. For a new configuration, a short recording followed by a clean close and playback catches setup errors early. During the requested run, track per-stream counts, timing gaps and write errors. After release, feed the recording to the existing consumer. Compare representative decoded images and depth readings with their live counterparts, using the same frame, ROI and units.

### SDK 录制设备的文件路径与压缩选项 / Recorder output path and compression

C 函数 `ob_create_record_device` 通过 [录制设备的输出文件路径和压缩开关 / recording device file path and compression flag](../../upstream/OrbbecSDK_v2/include/libobsensor/h/RecordPlayback.h#L28)创建录制对象。传入已打开的设备，`file_path` 指定输出文件，`compression_enabled` 选择是否压缩。检查返回指针和 `ob_error`，结束时按[录制对象释放接口](../../upstream/OrbbecSDK_v2/include/libobsensor/h/RecordPlayback.h#L36)关闭该对象。

For the [C++ recorder constructor](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/RecordPlayback.hpp#L26) pass the opened device, output file and optional compression flag. The [Python recorder binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/record_playback.cpp#L27) names the arguments `device`, `file` and `compression`. Both wrappers enable compression by default.

## Python SDK recording and playback / 录制与回放

To record camera data, start the requested streams on the selected device with `RecordDevice` and close the recording normally. Use the matching sidecar for playback and save any required processing state separately.

**入口**：[advanced/01_recorder.py](../../upstream/pyorbbecsdk/examples/advanced/01_recorder.py)（`RecordDevice`、`.bag` + sidecar JSON 预设）、[advanced/02_playback.py](../../upstream/pyorbbecsdk/examples/advanced/02_playback.py)（`PlaybackDevice`）。

**先确认示例行为**：固定版本`01_recorder.py`只解析`--no-gui`，输出路径由标准输入提供，没有`--serial`、`--output`或录制时长参数。`main()`在解析参数前就创建Context并枚举设备，因此连`--help`也不是无设备访问的检查方式。默认`Pipeline()`选择设备，GUI的IMU又创建一个默认Pipeline；多机使用前必须改成同一明确Device对象并读回身份，不能把两个默认Pipeline当作已经绑定同一台相机。示例还会调用`timer_sync_with_host()`，会改变时间配置；与其它任务共享设备时不能直接运行。

**录制流程**：确认目标设备、合法流组合及输出目录 → 将所需Device/profile显式接入程序 → 创建`RecordDevice(device, file, compression=True)`并启动采流 → 按原示例的正常退出路径释放录制对象、导出同名JSON、停止Pipeline。`--no-gui`去掉显示，但仍导入OpenCV等依赖、尝试启用枚举到的sensor，不等于最小RGB-D模式。GUI和无GUI分支对IMU的处理不同；不能因示例标题写“全部流”就认定每路均录入。

`RecordDevice.pause()`暂停后续录入，Pipeline仍可取流，已排入写队列的数据也可能继续写入。恢复用`resume()`，不需要重启Pipeline；不要用bag文件大小暂时仍增长或预览仍更新判定暂停失败。暂停区间是否保留在媒体时间轴，要用录下的帧时间戳检查，不能假定自动剪掉时间间隔。结束时必须释放所有录制对象引用，不能只暂停后直接把文件当作已关闭。

**sidecar边界**：原例在关闭bag后、停止视频Pipeline前导出`.json`；它尝试重建ApplicationConfig中的sensor/profile，并把undistortion写成`False`。这里没有逐项复制D2C/HDR/点云/decimation状态，GUI另一个IMU Pipeline的配置也未由该视频Pipeline快照覆盖。`app_cfg_ok=False`、JSON导出异常只打印告警，不会自动使整个程序返回失败。需要复现处理结果时另存实际启用流、全部配置与滤波链；不能把“导出了JSON”写成完整恢复证明。

### 用原消费者离线回放 / Replay a Python SDK recording in the existing consumer

Open the file with `PlaybackDevice(file)` and load the matching sidecar before creating `Pipeline(playback)`. Select the recorded stream profiles from the playback device, register a short status callback and start the pipeline. Pass the replayed frames to the existing consumer, then stop the pipeline and release the playback objects.

**回放流程**：`PlaybackDevice(file)` → 在创建`Pipeline(playback)`前加载匹配sidecar → 从回放设备查询并选择录制流/profile → 注册简短状态回调 → 启动并实际消费帧 → 正常停止并释放。

固定`02_playback.py`是GUI自动循环示例，没有`--no-gui`和一次播放后自动退出选项；它没有提供代表帧保存或完整逐流计数功能，需要在消费者中补上，不能宣称直接运行已生成这些验收产物。

也可在构造时提供sidecar：`PlaybackDevice(file=bag_path, preset_path=json_path)`。固定[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/record_playback.cpp)明确声明这两个关键字，`preset_path`默认空字符串；查询`python_member / PlaybackDevice / __init__`可读取完整构造声明。按profile启用流使用`Config.enable_stream(profile)`，不要写成`enable_video_stream(profile)`。加载失败、默认配置回退和实际配置不符分别记录，不以构造成功代替配置复现。

JSON缺失、加载失败、ApplicationConfig无可用流时，原例会回退到枚举流默认配置；配置恢复文字不证明目标profile一致。预设加载成功后，示例显式收集已启用的recommended filters并逐个`process()`，只设置enabled不等于滤波已执行。单个滤波异常会被跳过，继续显示也不能算滤波正确。保留原始帧与处理后帧，分别检查参数、执行路径和数据效果。

<a id="playback-sessions"></a>

### 核对录制内容、帧数与回放进度 / Verify recorded samples, frame counts and playback progress

只读回放不需要枚举或打开在线相机。自动循环只用于展示；比较录制完整性时关闭自动循环，按一轮、逐流分别计数，并在新一轮重置时域滤波器与应用缓存。

录制与回放分别保存所选 profile、各流帧数和时间范围，以及原消费者处理代表样本的结果。任务要求完整交付时再检查漏帧与重复，允许的误差按原工程约定。若需冻结样本供后续复测，可用文件哈希标识版本。

绑定每个文件中的稳定设备标识与读取进度，分别保留输出。Keep the recorded device identifier with its reader. After reopening one recording, check that the other readers advanced independently. For ROS outputs, [verify the subscriber namespace and type](ros2-consumer.md#subscriber-topic-selection).

暂停、跳转、倍速和回调见[SDK回放控制](sdk-playback-controls.md)。

**输出**：SDK 录制文件、sidecar JSON、回放代表帧与逐流计数。

**文件限制与失败分支**：固定SDK写入器丢弃设备时间戳为0的帧；时间跨度达到六小时或结束写入发生错误时，会尝试将文件重命名为原路径加`_error`。读取器也拒绝达到六小时的媒体跨度。长录制应事先划分文件并独立读回，不把连续进程运行时间当作文件媒体时长。保留原文件、错误文件与日志，不能直接改回`.bag`后宣称恢复。sidecar缺失/失败只允许标为默认配置回放，不能通过配置复现验收；打不开文件还要核对格式版本与依赖，不能一律判断相机故障。

读写端的六小时限制使用相同量纲：[写端](../../upstream/OrbbecSDK_v2/src/media/ros/RosbagWriter.cpp)按设备微秒时间戳之差比较`6*60*60*1000000`；[读端](../../upstream/OrbbecSDK_v2/src/media/ros/RosbagReader.cpp)先把纳秒时长`count()/1000`换算为微秒，再与同一个数值比较。不能因读端内部保存nanoseconds就认定两个上限单位冲突。分段录制仍须留出关闭文件的余量，并以实际文件清单检查段间丢失、重复和元信息；没有完成边界验证时，不承诺切段无损。

<a id="ros-2"></a>

## ROS 2 话题录制并回放到原订阅者 / Record a rosbag and replay topics to the offline subscriber

先确认文件的生产者。当前SDK录制文件带有设备信息、profile及专用消息字段，不因为名称`.bag`或README称“ROS bag”就认定任意rosbag/rosbag2文件可互换。用 `ros2 bag record` 录制的话题走 `ros2 bag play`。支持内置 SDK 回放的驱动版本可用 `bag_filename` 从 Orbbec SDK 录制文件建立虚拟设备。该分支先于硬件发现执行，离线回放无需枚举相机。若输入来自驱动的 `bag_record_filename`，它也是 SDK 录制。回放后用原 ROS 订阅者核对实际收到的话题、配置和负载。多机录包按[命名空间和消息类型选择话题 / Select topics by namespace and message type](ros2-consumer.md#subscriber-topic-selection)。

Choose the playback path from the recorder that produced the file. Replay topics recorded with `ros2 bag record` using `ros2 bag play`. In the checked wrapper, `bag_record_filename` writes an SDK recording, and `bag_filename` opens an SDK recording as a virtual device before hardware discovery, so replay needs no connected camera. Verify the resulting topics, configuration and payload in the existing ROS subscriber. [Wrapper driver](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp)

**入口**：[ros2.md](../ros2.md) 与 [run 示例](../../examples/reused/ros2/subscribe_evidence.py)；`ros2 bag` 命令以本机发行版 `ros2 bag --help` 为准（本仓库不锁定具体选项）。

**执行骨架**

```bash
# 1. 启动驱动（指定序列号，实际参数以当前 launch 源码为准）
ros2 launch orbbec_camera gemini_330_series.launch.py camera_name:=cam1 serial_number:='<SERIAL>'
# 2. 记录所需话题（名称以实际 topic list 为准）
ros2 bag record -o /tmp/ob-bag <topics...>
# 3. 正常结束本次录制，停止本次任务的目标相机发布进程
# 核对目标话题没有实时发布者；保留其他相机和共享服务
```

上面是需要替换序列号和话题占位符的骨架。回放与订阅必须并发运行，不能在同一个前台shell先等待`ros2 bag play`结束再启动订阅器。本包订阅器每秒发现一次话题，不能在播放端尚未建立时就假定订阅已就绪。Jazzy可按下面的暂停启动流程操作；先核对本机`ros2 bag play --help`包含`--start-paused`。

```bash
# 终端A：先建立播放器及发布端，保持暂停
ros2 bag play /tmp/ob-bag --start-paused
```

```bash
# 终端B：与录制时命名空间一致；所需全局TF按消费指南显式指定
python3 examples/reused/ros2/subscribe_evidence.py --namespace /cam1 --out /tmp/ob-replay --seconds 20
```

在第三个终端用`ros2 topic info -v <完整话题>`核对播放发布端、消费者订阅端及QoS，或查看订阅器已写入的`report.json`中所需话题是否被选中；然后在终端A按空格继续播放。检查期间消费者仍须运行，采集窗口应覆盖准备等待及整段回放，20秒只是示例。无交互终端时使用该版本提供的播放器恢复服务，并核对实际服务名，不能猜固定名称。选项及播放器行为依据[rosbag2 0.26.10 CLI](https://github.com/ros2/rosbag2/blob/0.26.10/ros2bag/ros2bag/verb/play.py)和[播放器实现](https://github.com/ros2/rosbag2/blob/0.26.10/rosbag2_transport/src/rosbag2_transport/player.cpp)；当前仅核对源码，尚未执行ROS回放验收。

**输出**：bag 目录、订阅器 `report.json`（每话题计数、rate、时间戳、首条 CDR、图像/Ply）。

**证据要求**：录制包含消费者需要的全部话题与 QoS（sensor 数据通常 BEST_EFFORT）；CameraInfo/TF 一并记录；回放时原相机不得同时发布同名话题；消费者取得真实消息字段。

按实际发布端确认图像与CameraInfo的完整话题名；动态和静态TF通常为 `/tf`、`/tf_static`，存在重映射时使用真实名称。条件发布的未对齐图像、点云等只有任务需要且实际存在时才加入录制清单。记录发布端QoS，并核对录制和回放端的兼容性。

本包固定驱动在未重映射的`/cam1`命名空间内，深度点云为`/cam1/depth/points`，彩色点云为`/cam1/depth_registered/points`，不能简写为`/cam1/points`。相应启用参数、发布源码和单位见[ROS发布数据语义](ros2-consumer.md)。生成可执行命令时使用核对过的完整名称；资料引用使用包内真实相对路径，不用`docs/.../topics.md`等省略形式代替可打开的文件。

<a id="rosbag-message-comparison"></a>

### 比较回放消息的内容与时间 / Compare recorded message payloads and timestamps

比较 rosbag2 与回放订阅器保存的 CDR 消息时，序列化后的字节可能含不同填充。整段字节不同就按录包中的话题类型解码，再核对消息字段，包括原始时间戳、frame_id 和图像负载。分别记录 bag 存储时间和消息头时间。

For rosbag2 readback, compare a saved subscriber message with the same topic in the recording. CDR padding may differ after serialization. Decode using the recorded type and compare the header and payload fields before reporting a mismatch.

同一bag重算距离时，用消息时间戳/帧标识或原始字节确定是同一帧，固定ROI、标定、单位换算和算法配置。确定性计算应得到一致结果；允许数值误差时说明其来源和容差。传感器噪声适用于不同采集帧的比较，不能解释同一保存帧重算不一致。回放消费者可能因调度丢消息，应分别检查bag内容完整性与消费计数；使用仿真时间时另记录 `/clock`、`use_sim_time` 和播放速率，不能将重放到达时刻当作原始曝光时刻。

**失败分支**：只录到 `/tf` 无图像 → 驱动未出流或话题名不同；回放后无数据 → QoS 不匹配（RELIABLE 订阅 BEST_EFFORT 发布者收不到）；时间戳回退 → 记录 clock/时间源配置，见 [ros2-consumer.md](ros2-consumer.md)。

A RELIABLE ROS 2 subscriber cannot receive messages from a BEST_EFFORT publisher. Check the live and replay publishers independently with `ros2 topic info -v`, then select a subscription QoS compatible with the publisher you actually use.

<a id="c无界面录制与循环回放"></a>

## C++无界面录制与循环回放 / Stop streaming and close a C++ recording

In the [headless C++ example](../../upstream/OrbbecSDK_v2/examples/2.device.record.nogui/device_record_nogui.cpp#L146-L149), stop the pipeline first. Then release the recorder so it flushes and closes the file. Open the saved recording with the SDK playback device to check the streams.

固定 [device_record_nogui.cpp](../../upstream/OrbbecSDK_v2/examples/2.device.record.nogui/device_record_nogui.cpp)通过标准输入接收bag路径，以ESC/q/Q停止并释放录制对象；它不是一个已提供 `--serial`/`--output` 参数的通用CLI。原例选择第一个设备并尝试与主机对时，移植到多机应用时改为显式设备身份，记录目标和实际启用流。它先启动Pipeline再创建录制对象，因此采集回调计数的开头不保证都进入文件。使用新的完整输出路径，确认可写与剩余空间；按原例先停止Pipeline、再释放录制对象关闭文件，然后用SDK PlaybackDevice独立读回，不能强杀进程后只看文件存在。

分析已保存的 USB 观测、驱动日志与逐流帧号时，直接按[观测区间区分原进程恢复、重开和未恢复 / Classify a recorded disconnect](hotplug-recovery.md#original-ros-subscriber)核对记录。

循环回放分别记录一轮结束、再次开始的状态和时间戳/帧号重置。每轮计数与文件内容对照，重置不当作新相机重连或跨设备时钟事件；非循环任务在一轮结束后有界退出。SDK bag与rosbag2的运行入口、元信息及消费者分别核对。

固定C++回放[实现](../../upstream/OrbbecSDK_v2/examples/2.device.playback/device_playback.cpp)通过独立控制线程处理停止/重开，状态回调只更新状态并通知；其README仍有回调内直接stop/start的旧片段，移植时按实际源码分离控制与帧回调。

实现依据随包提供：[录制对象与队列](../../upstream/OrbbecSDK_v2/src/media/record/RecordDevice.cpp)、[文件写入与错误标记](../../upstream/OrbbecSDK_v2/src/media/ros/RosbagWriter.cpp)、[读取器与时间轴](../../upstream/OrbbecSDK_v2/src/media/ros/RosbagReader.cpp)。以上是固定源码行为核对，未执行SDK或验证真实录制文件。
