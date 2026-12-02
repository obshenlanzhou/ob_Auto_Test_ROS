# ROS 2 消费：话题、QoS、TF、CameraInfo、时间

条件发布的辅助话题另按本页末尾说明检查，不能从话题名称推断传感器支持或数据单位。

**入口**：[ros2.md](../ros2.md)；官方多机与同步示例见 [examples README](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/README.MD)。

## 接入客户已有节点

在原有彩色订阅中增加深度时，从 [Image 的编码、尺寸与行步长 / raw image encoding, dimensions and row stride](#image与压缩消息)确认像素位置，再用对应相机的标定与深度单位换算。

客户使用`rclcpp`、`rclpy`、image_transport、组件容器或已有ROS框架时，沿用对应工程和通信接口。先读其`package.xml`、CMake/setup配置、订阅回调和启动文件；依据任务选择消息、话题、重映射及依赖，不另起一个SDK程序替代原节点。C++不自动等于原生SDK路线，Python也不自动等于`pyorbbecsdk`路线。

1. 列出客户真正需要的输入与输出：例如RGB/深度图、CameraInfo、IMU、点云或TF，以及格式、时间和坐标约束。使用发布端实际话题名和消息类型；把话题名、帧名和参数所属节点名分别记录。
2. 在原节点中声明所需消息依赖，建立订阅与有界缓存；将数据传给原有算法、录制或界面。耗时解码/推理/磁盘写入避免无限阻塞订阅回调，跨线程保存消息/视图时保证原buffer生命周期或复制所需数据。
3. 按实际端点选择QoS，并分别检查图像、CameraInfo和IMU。`Image`使用`<stream>_qos`等设置，标定消息使用`<stream>_camera_info_qos`，不能假定两个话题策略相同。QoS兼容规则见下一节及[官方说明](https://github.com/ros2/ros2_documentation/blob/jazzy/source/Concepts/Intermediate/About-Quality-of-Service-Settings.rst)。
4. 按同一数据路径处理编码、行步长、字节序、单位、无效值和标定。增加新格式时同步检查原有白名单、处理、保存、状态报告与总体返回条件，避免新计算正确但旧校验仍拒收。相机重配置后重新核对消息尺寸与CameraInfo，不继续套用旧缓存标定。
5. 多输入算法需要明确配对条件：消息时间域、允许偏差、最大等待/队列及缺帧处理。收到两路最新消息不保证同一采样时刻；message_filters或本地配对成功也不证明物理曝光同步。只在任务实际需要时做配对，不通过伪造相同时间戳隐藏差异。
6. 停止或异常时清理本节点订阅、线程、队列与输出文件，保持原工程其他功能。重开驱动后检查原消费者能否恢复，不仅检查另一份验证程序能否收到数据。

数据语义与验收沿用下文。独立检查器可辅助保存消息与检查结果；它成功不能替代客户节点自身完成请求。

<a id="端点与qos检查"></a>

## 接收图像与 CameraInfo 时的 QoS 匹配 / Match subscriber QoS to the image and CameraInfo publishers

在实际运行阶段先用`ros2 topic list -t`确认完整话题和类型，再用`ros2 topic info <完整话题> --verbose`读取发布/订阅端点。命令应在正确ROS发行版与工作区环境中执行；没有消息时先分辨未发布、未匹配、传输和消费者处理，见[ROS数据诊断](../troubleshooting/ros-data-diagnostics.md)。

对于reliability，BEST_EFFORT发布者不能满足RELIABLE订阅者，而RELIABLE发布者能匹配BEST_EFFORT订阅者。对于durability，VOLATILE发布者不能满足TRANSIENT_LOCAL订阅者；TRANSIENT_LOCAL发布者与VOLATILE订阅者虽兼容，后加入的订阅者仍不能靠这个组合取得旧的静态样本。接收已发布的静态TF应使用匹配的TRANSIENT_LOCAL订阅，并确认发布端仍在。其他兼容策略也须满足，不能只比较reliability。

Check the offered QoS on each publisher and the requested QoS on its subscriber using `ros2 topic info --verbose` with the resolved topic name. A reliable subscriber cannot receive from a best-effort publisher. A best-effort subscriber can receive from a reliable publisher when other policies are compatible. Check CameraInfo separately from Image. Once both arrive, compare their [frame stamps and clock domain](#frame-timestamp-domain).

不要把“双方QoS文本必须完全一致”作为判断；history/队列深度主要控制缓存，不能靠无限加大队列消除持续处理不足。记录客户的时延、内存与丢失要求，再配置有界队列。固定wrapper在部分进程内通信路径会调整有效QoS，实际端点比launch传入字符串更接近运行行为；本阶段不据此宣称零拷贝支持。

<a id="subscriber-topic-selection"></a>

<a id="可选独立消息检查器"></a>

## 按相机命名空间与消息类型选择订阅 / Select subscriber topics by camera namespace and message type

此独立检查器的选择规则：`--namespace /cam1` 只取 `/cam1/...` 下且实际类型为 Image/Imu/CameraInfo/PointCloud2 的话题；`--topic` 必须精确匹配且类型符合；无参数、根命名空间 `/`、非法名称在 import rclpy 之前报错退出。静态 TF 用 RELIABLE+TRANSIENT_LOCAL，其他 sensor 数据 BEST_EFFORT。`--include-tf` 只允许 `<namespace>/tf`、`<namespace>/tf_static` 或你显式给出的 `--topic /tf`、`--topic /tf_static`；不带 `--include-tf` 时即使写了 `--topic /tf` 也不会订阅 TF。**不假定**这些 frame 属于目标相机，需用户核对 `frame_id`。若驱动把 TF 发到全局 `/tf`、`/tf_static`（例如未用命名空间的单机），命令需额外加 `--topic /tf_static --topic /tf --include-tf`。

For multiple cameras or recordings, keep a distinct namespace for each source identity and check the topic type under that namespace. The optional inspector accepts an exact topic or a camera namespace.

在该系列launch中，`camera_name:=cam1` 形成 `/cam1` 命名空间，同时参与 `cam1_depth_optical_frame` 等frame_id的拼接；不要把订阅范围 `/cam1` 原样作为camera_name传入。订阅器使用 `--namespace /cam1`。这里的20秒命令是采样示例，持续时间按任务要求确定，不构成稳定性验收门槛。

复用[subscribe_evidence.py](../../examples/reused/ros2/subscribe_evidence.py)可在独立进程保存所需消息供检查；它不是客户工程适配的必选实现。

**输入**：ROS 发行版与驱动版本、**目标命名空间或话题**（必填）、所需 profile、持续时间。订阅器不选设备、不需要序列号，只接受显式范围，避免同机其他相机混入。

**执行**

```bash
# 目标相机在自己的命名空间下（推荐）
python3 examples/reused/ros2/subscribe_evidence.py --namespace /cam1 --out /tmp/ob-consume --seconds 20
# 或精确话题（可重复）
python3 examples/reused/ros2/subscribe_evidence.py --topic /cam1/color/image_raw --topic /cam1/depth/camera_info --out /tmp/ob-consume
# TF 只在显式要求时记录
python3 examples/reused/ros2/subscribe_evidence.py --namespace /cam1 --include-tf --out /tmp/ob-consume
```

<a id="exact-image-info-pair"></a>

**同帧图像与标定 / Check exact Image–CameraInfo pairs.** 对同一发布器给两条消息填写同一采集时间的流，传入实际图像和标定话题。For a publisher that copies the same acquisition stamp to `Image` and its own `CameraInfo`, use exact topic names:

```text
python3 examples/reused/ros2/subscribe_evidence.py --image-info-pair /cam1/depth/image_raw /cam1/depth/camera_info --out pair-evidence
```

`report.json` 记录两路消息、未配对及有效同帧的数量、首个有效同帧的时间戳和图像布局。无有效同帧或观察到重复、尺寸、光学帧、负载不符时，退出状态为 `incomplete`。`--image-info-pair` 可按流重复。Use the reported pair count and first matched stamp, rather than the independent first sample on each topic. This verifies pairing for co-stamped messages. Apply a separate timing policy to independently stamped streams.

上述订阅器的QoS：传感器数据 BEST_EFFORT/VOLATILE；`/tf_static` RELIABLE+TRANSIENT_LOCAL；动态 `/tf` BEST_EFFORT/VOLATILE。可靠性要求是兼容而非字面相等：BEST_EFFORT订阅者可接收RELIABLE或BEST_EFFORT发布者，RELIABLE订阅者不能接收BEST_EFFORT发布者。结合实际端点检查durability等其他策略，不能仅因两个配置字符串不同就判定不兼容。

退出码：`0` 仅当所有请求的精确话题都被选中、每个选中话题都收到≥1条消息且样本解析成功；否则`report.json`中`status=incomplete`（`selection`列出`missing_requested_topics`、`selected_without_frames`、`invalid_topics`），退出 `3`。部分数据不算目标满足。保存计数、`header.stamp`+frame_id、message CDR、图像原始字节与统计、PointCloud2 字段与 PLY；任何异常都会在 finally 中关闭 CSV、订阅、节点与 rclpy。

**输出**：`report.json`、`timestamps.csv`、每话题样本文件。

图像样本解码支持 `16UC1`/`mono16`、`mono8`/`8UC1` 和 `rgb8`/`bgr8`。8 位 IR 样本按实际 `step` 去除行填充后另存 PGM，原始 `.bin` 仍保留完整消息字节。其他编码会报告 `unvalidated`；这表示此辅助订阅器未实现相应解码，不表示驱动或相机不支持该格式。

**证据要求**

- 每所需话题有真实负载，持续时间和实际接收率满足客户要求；图像width/height/encoding/step与实际输出配置一致。报告接收率与请求profile帧率的差异；客户未规定最低吞吐时，不把标称帧率自动变成额外验收门槛。
- `frame_id` 与 `/tf_static` 一致；CameraInfo 的 K/P 与所用 profile 对应。
- PointCloud2 单位米，深度点云检查 `x,y,z`，彩色点云另检查 `rgb`/`rgba` 字段，`valid_points>0`；颜色与源彩色帧或已知多色目标比对（颜色种数受场景影响，不能单凭“非单一”判定有效）。
- 时间：记录`header.stamp`首末范围、重复/倒退和到达速率，按消息时间语义及客户要求判断是否影响使用；不能把所有重复时间戳一律视为无效数据。比较时间戳与宿主时钟只作旁证，同一时间域内单话题无倒退不证明物理同步。
- 服务/配置变更（曝光等）要检查真实流恢复。

**失败分支**

- 话题存在但计数 0：QoS 不匹配、话题不在所选范围或未出流；`/tf` 只有动态 0 条不等于缺 TF，查 `/tf_static`（需 `--include-tf`）。
- 选错相机：检查启动时的命名空间与 `serial_number` 是否对应；订阅器不会替用户找到设备。
- IMU 与图像时间域混用（例如参数被接受但实际时间域未改变）：记录驱动版本，更换版本后仍须实采验证，不能只凭参数被接受。
- 静态 TF 收不到：订阅 QoS 未用 TRANSIENT_LOCAL。
- 压缩话题：若发生CVBridge或压缩插件启动异常，保留实际错误和版本；确认原图话题后再用压缩话题。
- 下游 SLAM/导航：基础消息通过只证明输入层。

<a id="image与压缩消息"></a>

## 从原始图像消息读取像素、行步长与编码 / Read raw ROS Image pixels, encoding and row stride

保存原始图像时，从同一条消息保留 `header.stamp`、`frame_id` 和图像布局字段，并配对相应的 CameraInfo。对齐图像按[实际尺寸、裁剪与标定来源](#cloud-units)核对 CameraInfo 和坐标系。

固定驱动的 `getFrameTimestampUs` 按实际 `time_domain` 选择device/global/system；配置默认global，OpenNI路径会改为system。时间有效性和回调到达时钟见[图像和 IMU 的消息时间戳](#frame-timestamp-domain)。

对未压缩的彩色或红外 Image，按消息编码核对[通道顺序与 IR 样本 / color channel order and infrared samples](image-formats.md#color-infrared-layout)。若实际消息为 JPEG、PNG 或 `compressedDepth` 传输，按[压缩话题解码与检查](ros-advanced.md#压缩图像)选择订阅插件与解码器。

Read the ROS Image encoding, width, height, byte order and row stride from the received message. `step` counts bytes per row including padding. For an uncompressed image, the payload length is height times step.

`sensor_msgs/msg/Image`保存未压缩像素，`step`是每行的字节数，`len(data)=height*step`，包括行padding。JPEG等压缩数据通常由`CompressedImage`承载，其字段为format和data，需用相应解码器验证尺寸；不能给Image套用“压缩长度不满足公式”的例外。消息定义见[随包 Image 原文](../../upstream/common_interfaces/sensor_msgs/msg/Image.msg#L21-L26)与[随包 CompressedImage 原文](../../upstream/common_interfaces/sensor_msgs/msg/CompressedImage.msg)。

对`16UC1`或上游提供的`32FC1`，像素字节偏移为`y*step+x*itemsize`。`step`按字节定义，不能默认它是2或4的整数倍；先把整个buffer解释成像素再用`reshape(height, step//itemsize)`，会对非整元素行填充报错或错位。先验证正尺寸、`step >= width*itemsize`及总长度，再按字节步长构造视图：

```python
# np是numpy；raw是保留行填充的完整bytes；两种编码之外另行处理
dtype = np.dtype(('>' if is_bigendian else '<') + {'16UC1': 'u2', '32FC1': 'f4'}[encoding])
assert width > 0 and height > 0 and step >= width * dtype.itemsize
assert len(raw) == height * step
pixels = np.ndarray((height, width), dtype=dtype, buffer=raw,
                    strides=(step, dtype.itemsize))
```

宽 3、高 2 的 `16UC1` 图像每行有 6 个像素数据字节。行填充到 `step=8` 时，完整消息应有 16 字节，下一行从偏移 8 开始。这里直接检查收到的 `len(data) == height * step`。固定 wrapper 的[紧排深度发布路径](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L6145-L6150)按宽度计算步长，其他发布者仍以自己的消息步长为准。

A 3×2 `16UC1` frame contains 6 pixel bytes per row. With a received `step` of 8, the full payload is 16 bytes and the second row starts at byte 8. Use the received `step` for the byte-count check. The pinned wrapper's tightly packed depth publisher illustrates one layout.

此片段只解释布局，不决定深度单位；单位按下文的发布路径及上游约定确认。返回视图仍引用原buffer，跨回调保存时应保留其生命周期或复制有效像素。帧级统计和单像素读数都要采用相同布局语义，补充检查两种字节序、行填充与整个消费者的返回状态。依据：[ROS Jazzy Image定义](https://github.com/ros2/common_interfaces/blob/jazzy/sensor_msgs/msg/Image.msg)、[NumPy 1.26 ndarray的buffer/strides参数](https://numpy.org/doc/1.26/reference/generated/numpy.ndarray.html)。

只查看单条消息的头、尺寸、编码和步长时，可用下列Jazzy命令；实际执行前核对所用发行版的`ros2 topic echo --help`及话题名：

```bash
ros2 topic echo /cam1/depth/image_raw sensor_msgs/msg/Image --once --no-arr
```

`--no-arr`省略像素数组，仍显示同一条消息的标量字段；它不检查像素负载。完整数据检查使用上述订阅器保存的同一条消息。`--field`只选择一个字段路径，例如`encoding`或`header.frame_id`，不能写成`encoding/width/height/step`来选择多个字段，也不要把多次单字段订阅取得的不同帧拼成一条消息。参数定义和逐字段访问逻辑见[ROS 2 Jazzy echo实现](https://github.com/ros2/ros2cli/blob/jazzy/ros2topic/ros2topic/verb/echo.py)。

## 固定版本的深度、点云与时间语义

比较原始与增强深度的话题及滤波开关时，见 [ROS 深度滤波状态 / original and filtered depth](data-processing.md#ros增强深度与滤波状态)。

以下来自仓库固定的ROS 2驱动提交 `ffba347cadc96d0457a91af59fc06cdf86052728`，不是对任意第三方话题的推断。具体发布逻辑见 [ob_camera_node.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)，SDK比例定义见 [DepthFrame::getValueScale](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)。部署版本不同时重新核对相应发布路径。

### 深度与彩色点云发布话题 / Depth and colored PointCloud2 topics

For XYZ subscribe to `depth/points`. For XYZ with color subscribe to `depth_registered/points`. Resolve the actual namespace and remappings and check that the corresponding publisher is enabled. For a colored cloud, verify the PointCloud2 color field against [the aligned color and depth inputs](data-processing.md#先确定客户需要的数据). [彩色发布 / Colored publisher](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L5914-L5918) · [XYZ publisher](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L5926-L5929) · [未对齐深度发布条件 / Conditions for `depth/image_unaligned`](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L6069-L6087) · [保存读回 / Saved file checks](#save-point-cloud)

`setupPublishers` 中深度点云的相对话题为 `depth/points`，彩色点云为 `depth_registered/points`，分别受 `enable_point_cloud`、`enable_colored_point_cloud` 控制。在 `/cam1` 下且没有重映射时，它们是 `/cam1/depth/points` 和 `/cam1/depth_registered/points`；不是 `/cam1/points`。图像与标定分别为 `<stream>/image_raw`、`<stream>/camera_info`。生成录包清单时沿用这些确切来源并核对实际端点，不能把示意图中的简称当作可执行话题。

### ROS 2 未对齐深度图与点云开关

发布未对齐深度图可以关闭两类点云。See the [software alignment conditions](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L6069-L6078) and [unaligned topic creation](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L6080-L6087).

`depth/image_unaligned`由`syncSoftwareAlignment`在`depth_registration=true`、`align_mode=SW`且目标为COLOR时建立。处理帧时在软件对齐之前调用`publishRawDepthImage`，还要求有效深度帧及该话题存在订阅者；不以`enable_point_cloud`或`enable_colored_point_cloud`为前提。不能把该话题与点云开关绑定，也不期待它在HW D2C或C2D路径下出现。此话题保留未对齐几何，但数值仍经过下面的毫米转换。

<a id="cloud-units"></a>

### 原始深度、ROS 2 深度 Image 与点云各用什么单位 / Depth image and PointCloud2 units

表：按来源解读数值。In the pinned driver the default numeric depth image is already in millimetres. Divide by 1000 for metres. For SDK raw pixels use the original depth frame scale. When saving a timestamp with a depth reading, retain its [frame timestamp and clock domain](#frame-timestamp-domain). Read a pixel from the actual [Image layout and row stride](#image与压缩消息). Resolve the encoding before interpreting a saved sample. 对齐输出使用其实际CameraInfo和frame_id，不能仅因话题名称含depth或color就从另一图像替换参数。目标相机内参可能是对齐后参数的来源，应核对输出profile/尺寸/裁剪及标定覆盖配置，而不是一律拒绝或直接套用彩色内参。

| 消费的数据 | 该版本语义 | 计算与检查 |
|---|---|---|
| SDK原始DepthFrame | 原始像素乘 `getValueScale()` 得到毫米 | SDK消费者应用一次比例；不要把这一公式直接套到已转换的ROS消息 |
| 默认 `depth_colorizer_mode=none` 的深度Image | `onNewFrameCallback` 在发布前执行 `image = image * depth_scale`；默认编码 `16UC1`，数值已为毫米 | 米值为 `pixel / 1000.0`，不再乘SDK比例。核对实际encoding、无效码和量化；`enable_depth_scale` 的Pipeline配置不取消此发布转换 |
| 条件发布的 `depth/image_unaligned` | `publishRawDepthImage` 也执行 `convertTo(..., depth_scale)` | “未对齐”描述几何处理状态，不代表SDK未缩放原始字节 |
| 开启深度伪彩色后的Image | gray为MONO8，jet等为RGB8 | 展示用数据不能直接当数值深度测距 |
| PointCloud2 | 米 | 按[点云输出单位和布局](#pointcloud2-units-and-order)核对 XYZ、有序性和行步长 |

For a publisher using [REP 118](https://github.com/ros-infrastructure/rep/blob/11ca24a41f31480dfb9562ba99f2a5b93d3ebda5/rep-0118.rst#L23-L46), raw `16UC1` samples are millimetres with zero marking invalid depth. Canonical `32FC1` samples are axial metres, and non-finite values carry special status. Keep those samples outside finite distance measurements. Confirm the observed encoding and invalid-value convention in other publishers. The [pinned Orbbec publish path](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L7547-L7552) already applies the SDK scale to the numeric image, so the ROS subscriber converts valid millimetres to metres once.

遵循 REP 118 的发布端，`16UC1` 用毫米且 0 表示无效，`32FC1` 用米且非有限值有特殊语义。测距时单独保留无效或特殊状态，按当前发布者的实际编码核对单位与量化。

先明确所求是光学轴向Z还是三维欧氏距离。Z深度配合对应内参反投影得XYZ后，欧氏距离为 `sqrt(X*X+Y*Y+Z*Z)`；不能仅按“ToF/双目”标签追加余弦修正。测距前必须读[标定与像素投影](calibration.md)，核对当前像素是否已去畸变以及CameraInfo的`distortion_model/D/K/R/P`；针孔公式不能直接用于未校正的畸变像素。

<a id="pointcloud2-units-and-order"></a>

### ROS 点云的 XYZ 单位和有序布局 / ROS PointCloud2 units and organized layout

固定驱动的 PointCloud2 发布前XYZ除以1000，单位米；`ordered_pc` 默认 false，会删去无效点并输出 `height=1`。逐像素比较须确认有序布局、抽样比例、相同 profile、对应帧与坐标系。其他布局用标定投影建立对应关系。 / The pinned driver converts XYZ from millimetres to metres before publishing. The default `ordered_pc=false` removes invalid points and produces `height=1`. Verify organization, sampling, frame and geometry before using pixel indices.

点云的实际坐标系取 `header.frame_id`。只有光学坐标系才直接按 [REP 103 光学轴](../../upstream/official-guides/ros-tf/rep-0103.rst#L127-L132) 核对，其他坐标系按实际 TF 换算。颜色字段见[消息布局与文件读回](#pointcloud2-rgb-and-ply)。

<a id="pointcloud2-rgb-and-ply"></a>

### ROS 2 PointCloud2 RGB 字段与 PLY 颜色读回 / PointCloud2 RGB fields and PLY readback

`ros2 topic echo /camera/depth_registered/points --once --field fields` 可读回实际节点的字段清单，按工程的话题名替换示例。固定节点的预期 `PointCloud2.fields[].name` 是 `["x", "y", "z", "rgb"]`，四项均为 `FLOAT32`（`datatype: 7`），各含一个值。The pinned publisher declares exactly these four fields. [ROS 2 构造器](../../upstream/common_interfaces/sensor_msgs/include/sensor_msgs/impl/point_cloud2_iterator.hpp#L206-L215)将驱动传入的 `"xyz"` 展开为三个独立字段，驱动再[注册打包的 `rgb`](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L6416-L6420)。

`r/g/b` [字节迭代器](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L6425-L6427)是访问 `rgb` 内三个通道的[别名](../../upstream/common_interfaces/sensor_msgs/include/sensor_msgs/impl/point_cloud2_iterator.hpp#L378-L390)。The `r`, `g`, and `b` iterators address channels in the packed field. 读回该节点保存的彩色 PLY 时使用独立的 `red/green/blue` 8 位属性，见[PLY 文件头](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp#L185-L191)。

PointCloud2按实际`fields/offset/datatype/count`、字节序和行步长解析：`len(data) = height * row_step`，每行至少容纳`width * point_step`字节，字段末端不得越过`point_step`。点`(u,v)`的字段偏移为`v*row_step + u*point_step + field.offset`，不能忽略padding或默认字段连续。固定驱动当前生成紧密行，不代表客户现有工程或下游处理始终没有行填充；定义依据[PointCloud2 5.3.7](../../upstream/common_interfaces/sensor_msgs/msg/PointCloud2.msg#L9-L23)和[PointField](../../upstream/common_interfaces/sensor_msgs/msg/PointField.msg#L3-L16)。packed rgb/rgba按字段类型与位表示解释，不把浮点颜色位模式直接数值转换成整数RGB。

<a id="save-point-cloud"></a>

### `save_point_cloud`服务与落盘读回

驱动注册的相对服务名是 `save_point_cloud`，用 `ros2 service list -t` 确认命名空间及重映射后的实际名称。固定[服务回调](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp#L2335-L2345)仅在`enable_point_cloud`为真时置位深度点云保存，仅在`enable_colored_point_cloud`为真时置位彩色点云保存；[发布函数](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)在没有对应话题订阅者时提前返回。因此`std_srvs/srv/Empty`的空响应只表示请求已处理，不表示文件已经写出。调用前启用相应点云，并在`depth/points`或`depth_registered/points`上保留订阅者，随后按日志打印的实际路径确认文件，并[独立读回 PLY 的坐标、单位和颜色](developer-tools.md#verify-exported-cloud)。

写出位置为节点进程当前工作目录下的`point_cloud/`，文件名为`points_<YYYYmmdd_HHMMSS>.ply`或`colored_points_<...>.ply`；时间只到秒，同一秒内多次写盘可能使用同名文件并覆盖。文件由[utils.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp#L193-L196)写为ASCII PLY，坐标取自已发布PointCloud2（米），每轴以`%.3f`写出（0.001 m量化），且跳过XYZ中含NaN的顶点（此检查不排除无穷值）。独立读回时仍须检查坐标有限性、点数、单位、`frame_id`来源及该量化误差，不能把服务返回、日志或文件存在当作几何精度通过。

The driver registers the relative service name `save_point_cloud` (`std_srvs/srv/Empty`). Use `ros2 service list -t` to resolve the deployed name. The callback only latches one-shot save requests; an empty response does not prove that a file was written. The callback sets the depth flag only when `enable_point_cloud` is true and the colored flag only when `enable_colored_point_cloud` is true. The write happens on the next point-cloud callback, and both publish functions return early when their topic has no subscriber. Keep a subscriber on `depth/points` or `depth_registered/points`, then check the path printed in the log. Files are written to `point_cloud/` under the node process's current working directory as `points_<YYYYmmdd_HHMMSS>.ply` or `colored_points_<...>.ply`. The timestamp has one-second resolution, so multiple writes in the same second may reuse and overwrite the same name. The [ASCII writer](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp#L193-L196) emits the published PointCloud2 coordinates in metres with `%.3f` (1 mm quantization) and skips vertices with NaN XYZ; it does not reject infinity. Read it back independently and check finite coordinates, vertex count, units, frame provenance and this quantization; a service response, log line or existing file does not establish geometric accuracy.

### CameraInfo 与深度到彩色外参 / CameraInfo and depth-to-color extrinsics

CameraInfo和`depth_to_color`外参的单位、方向及错误回退见[标定核对](calibration.md#5-ros-camerainfo外参消息与tf)；后者的平移已经转换为米，不能重复除1000。外参话题存在也可能是查询错误后的身份变换回退，须结合日志和目标profile确认。

<a id="frame-timestamp-domain"></a>

<a id="消费图像和-imu-的消息时间戳--image-and-imu-header-timestamps"></a>

### ROS 图像、深度与 IMU 的时间来源 / Timestamp provenance and clock domain for ROS image, depth and IMU messages

解释图像与 IMU 的时间戳语义时，先确认驱动选择的时钟域。记录像素深度或 IMU 读数时，从收到的消息读取 `header.stamp`。整数纳秒为 `sec * 1_000_000_000 + nanosec`，C++ 先将秒转换为 64 位整数。深度值按[实际消息编码与单位](#cloud-units)解释。深度图及其配对 CameraInfo 使用同一帧的时间和光学 frame_id；记录回调到达时间时另存其时钟来源。

For each saved reading, retain the received message's `header.stamp`. In the pinned driver, `getFrameTimestampUs` selects the SDK device, global or system clock. The publisher converts microseconds to ROS time. The configured default is global, and the OpenNI path selects system time. Preserve the accompanying CameraInfo and optical frame ID for the depth image. Keep subscriber arrival time separate when measuring delivery. [Driver implementation](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp).

global值为0时，该global时间不能参与延迟或配对计算；若图像有效且使用另一个有效时间域，并不因此丢弃全部图像。若当前header取自无效global值，则单独报告时间有效性失败，不默认为已经回退system。参考 [时间指南](diagnostics-and-time.md)。

## LRM辅助距离话题

型号规格查询可读[Gemini 330 USB V1.6物理20页](../../upstream/manuals/manual-d8013fc4df34fb98/page-0020.md)：单点 LRM 与立体深度流分开，典型波长940nm、Tx/Rx DFOV分别19°/37°、容差±2°；表内距离/精度及原图给出具体条件。这些模组参考值不证明当前固件/节点已开放读取，也不替代下文的话题支持性与数据核验。

[LRM Obstacle Distance 话题说明](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/topics.md#lrm-obstacle-distance)中的 `/camera/lrm/obstacle_distance` 为 `std_msgs/msg/Int32`，单位毫米。先确认目标设备支持读取 `OB_PROP_LDP_MEASURE_DISTANCE_INT`；有launch参数不代表该型号支持。按实际命名空间设置 `enable_lrm_obstacle_distance_publish=true` 和需要的 `lrm_obstacle_distance_publish_rate`，保存启动前的LDP配置。固定 [节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)会在此发布选项启用时把 `enable_ldp_` 设为true，不能把启用该话题描述成完全不改变相机配置。

程序只有在存在订阅者时才定时读取上述属性并发布；默认10 Hz是轮询设置，不是独立传感器的新测量速率。非正频率回退10 Hz，定时器按整数毫秒计算且最短1 ms，应记录实际到达频率。失败时保留支持性、读取错误与日志，不把没有消息填成0毫米。

使用匹配的Int32订阅器，保存原始数值、接收时钟和窗口计数，并与SDK属性读回及已知距离场景核对。该消息没有header或采样帧号，不能据它计算曝光时间、逐帧配对或绝对测距精度；本仓库的通用图像订阅示例不会自动接受Int32类型，需要明确选择对应消费者。
