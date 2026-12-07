# ROS 1 camera workflow / ROS 1 相机流程

For version-specific regressions, exact release evidence and customer reports, use the [ROS 1 field guide](../tasks/ros1-field-experience.md). 版本变更、客户故障和升级依据见 [ROS 1 现场指南](../tasks/ros1-field-experience.md)。

Use this guide for an existing ROS 1 deployment, especially Noetic. It covers the pinned Orbbec ROS 1 Wrapper v2 snapshot only; do not reuse ROS 2 launch files, parameters, QoS instructions, or topic names here. The upstream README explicitly lists Kinetic, Melodic, and Noetic. That is the vendor's compatibility statement, not evidence that this checkout was built on every distribution or tested with a camera.

本指南用于维护已有 ROS 1 部署，尤其是 Noetic。内容只对应锁定的 Orbbec ROS 1 Wrapper v2 快照；不要套用 ROS 2 的 launch、参数、QoS 或话题名称。上游 README 明确列出 Kinetic、Melodic、Noetic，但这只是厂商兼容声明，不代表本工作区已在每个发行版编译，也不代表已连接相机实测。

## Identify the wrapper / 识别驱动分支

The pinned README labels repository branch `v2-main` as the SDK v2.x ROS 1 wrapper and branch `main` as the SDK v1.x wrapper. This import pins only `v2-main` at commit `3be4b7f0c2eed8c2537d8980442e47f70e2a9931`; it does not pin `main` or import v1 source. The README's comparison table recommends v2 for new designs, but for a deployed system choose the branch that matches its SDK/application generation and migrate deliberately.

锁定版 README 将仓库 `v2-main` 标为 SDK v2.x ROS 1 wrapper，将 `main` 标为 SDK v1.x wrapper。本次只固定 `v2-main` 的提交 `3be4b7f0c2eed8c2537d8980442e47f70e2a9931`，没有固定 `main` 或导入 v1 源码。README 对新设计推荐 v2；已有部署应先匹配 SDK/应用代际，再单独规划迁移。

The pinned README directs legacy OpenNI devices to `main` and lists Gemini 2 XL, Astra+ and Astra Pro Plus as unsupported in `v2-main`. Compare the exact model, firmware and protocol with the target branch's table before changing the wrapper. On an existing Noetic deployment, source the existing underlay and overlay in a fresh shell, then record `ROS_VERSION`, `ROS_DISTRO`, `rospack find orbbec_camera`, `rosversion orbbec_camera`, and the device serial. If the running node comes from another workspace, correct the active environment before replacing packages. [Pinned model table](../../upstream/OrbbecSDK_ROS1/README.MD#L103-L159)

固定 README 将旧 OpenNI 设备指向 `main`，并将 Gemini 2 XL、Astra+ 和 Astra Pro Plus 列为 `v2-main` 不支持的型号。切换前按准确型号、固件和协议查目标分支的设备表。维护现有 Noetic 部署时，在新 shell 加载项目原有的 underlay 和 overlay，记录 `ROS_VERSION`、`ROS_DISTRO`、`rospack find orbbec_camera`、`rosversion orbbec_camera` 和设备序列号。若实际加载的是另一工作区，先纠正环境，再判断是否需要换包。

<a id="ros1-migration"></a>

## ROS1 Noetic 从 main 迁移到 v2-main / Migrate the ROS 1 wrapper from main to v2-main

1. **Freeze the existing deployment / 保留旧版基线。** 记录旧 wrapper 和底层 SDK、工作区路径、型号、序列号与固件、旧 launch 及参数覆盖、实际话题与服务类型。先确认该型号与协议列在目标版本表，再在独立 catkin overlay 构建明确的目标标签。Keep the original workspace and launch configuration available for rollback.
2. **Compare launch and parameters / 对照 launch 与参数。** 按官方迁移表和目标源码逐项核对自定义 include、参数名、类型、默认值及传递位置。例如 Gemini 330 两代都有 `gemini_330_series.launch`，`v2-main` 还列出低 CPU 入口。迁移表把 `enable_hardware_d2d` 指向 `disparity_to_depth_mode`，后者在目标 Gemini 330 launch 中是 `HW`、`SW` 或 `disable`，需要按旧配置意图选值。对 `laser_on_off_mode` → `enable_laser` 也先核对语义和设备是否支持。Match settings against the target launch and avoid copying values unchanged across parameter types. [Pinned migration table](https://github.com/orbbec/OrbbecSDK_ROS1/blob/5ea6f0fcf29ae74a01a8bbf50d18f35d9694dc40/docs/en/source/camera_devices/7_developer_guide/migration_guide.md) · [Gemini 330 launch](../../upstream/OrbbecSDK_ROS1/launch/gemini_330_series.launch#L27-L36)
3. **Validate the original consumer / 复验原有消费者。** 用 `rosnode info`、`rostopic info` 和 `rosservice type` 对照迁移前后的命名空间、消息类型及服务签名。v2.10.6 改了 `device_status` 消息结构，旧客户端更新后需要重新构建。核对同一序列号的实收图像、配套 CameraInfo、原工程需要的服务读回及退出重开。Check the original downstream process against the observed graph, message fields and payloads. [v2.10.6 compatibility notes](https://github.com/orbbec/OrbbecSDK_ROS1/releases/tag/v2.10.6)

v2.10.6 removes the `upgrade_firmware` and `preset_firmware_path` camera launch arguments. Move firmware updates and preset flashing to the [standalone ROS 1 tool](../tasks/ros1-field-experience.md#ros1-firmware-update-tool). v2.10.6 起，从相机 launch 移除这两个参数，固件和预设分别交给[独立工具](../tasks/ros1-field-experience.md#ros1-firmware-update-tool)。迁移表中两参数列在历史新增项下，实际接口以目标标签的发布说明和源码为准。

<a id="ros-one"></a>

## ROS-O (ROS One) / ROS 1 社区发行版

ROS-O continues the ROS 1 toolchain on newer Ubuntu releases, including Jammy and Noble. Reuse the Noetic workflow below for choosing a wrapper branch and model-specific launch, matching the camera serial, checking topic traffic, and decoding image and CameraInfo. Use the ROS-O dependencies and its own underlay when building the wrapper. Check the community repository for the Ubuntu codename, architecture, and available `ros-one-*` packages. [ROS-O project](https://github.com/ros-o/ros-o) · [Community package repository](https://ros.packages.techfak.net/) · [Available Ubuntu distributions](https://ros.packages.techfak.net/dists/)

ROS-O（ROS One）把 ROS 1 工具链延续到 Jammy、Noble 等较新的 Ubuntu。下文 Noetic 的 wrapper 分支选择、按型号启动、设备身份核验、话题检查和深度读回可以复用。编译时按目标 Ubuntu 代号和 CPU 架构选 ROS-O 软件源及 `ros-one-*` 依赖，使用该环境单独构建。源入口和包名随实际安装核对。[ROS-O 项目](https://github.com/ros-o/ros-o) · [社区包源](https://ros.packages.techfak.net/)

For a distribution-package install with that prefix, load `/opt/ros/one/setup.bash` in a fresh shell and verify `ROS_VERSION=1` and `ROS_DISTRO=one` before loading the workspace built for it. Substitute that setup path for the Noetic prefix in the examples below. Confirm the wrapper can build and load against the target toolchain and read back a real frame before accepting that combination. [ROS-O workspace example](https://github.com/jsk-ros-pkg/jsk_aerial_robot#ubuntu-2204-2404-ros-o)

发行包安装在默认前缀时，在新 shell 加载 `/opt/ros/one/setup.bash`，核对 `ROS_VERSION=1` 和 `ROS_DISTRO=one`，再加载专为该环境构建的工作区。下文示例中的 Noetic 路径换成实际 ROS-O 路径。验收时核对 wrapper 编译、加载和有效帧读回。当前指南提供复用流程，ROS-O 的目标设备组合仍需实机确认。

## Build a Noetic workspace / 构建 Noetic 工作区

The upstream package metadata identifies package `orbbec_camera`, package version `2.10.6`, and `catkin` as its build tool. The README's example uses `catkin_make` and lists ROS packages and system libraries. Begin in a Noetic environment and pin the imported revision when reproducing this snapshot:

上游包元数据将包名标为 `orbbec_camera`、版本 `2.10.6`，构建工具为 `catkin`。README 使用 `catkin_make`，并列出 ROS 包和系统库依赖。在 Noetic 环境中按此快照复现时，先固定提交：

```bash
mkdir -p ~/ros_ws/src
cd ~/ros_ws/src
git clone https://github.com/orbbec/OrbbecSDK_ROS1.git
cd OrbbecSDK_ROS1
git checkout 3be4b7f0c2eed8c2537d8980442e47f70e2a9931
cd ~/ros_ws
source /opt/ros/noetic/setup.bash
catkin_make
source devel/setup.bash
```

Install the dependencies for the selected ROS distribution from the package metadata and upstream README; do not substitute ROS 2 packages. The README also documents installing the package's udev rules with `sudo bash ./scripts/install_udev_rules.sh`. Only do that on the target host as part of its approved device setup. A clean build and udev installation are separate checks; neither demonstrates that a camera streams.

按包元数据和上游 README 安装所选 ROS 发行版的依赖；不要替换成 ROS 2 包。README 还记录了通过 `sudo bash ./scripts/install_udev_rules.sh` 安装 udev 规则。仅在目标主机已授权的设备部署步骤中执行。编译成功与安装 udev 规则是两项不同检查，都不能证明相机正在出流。

## Select a launch and identify the device / 选择 launch 并指定设备

Choose the launch listed for the exact model in the pinned README's supported-device table. For the Gemini 330 family, that table names `gemini_330_series.launch`. The imported launch defaults `camera_name` to `camera`, `serial_number` to empty, and `device_num` to `1`; it also accepts `usb_port`. For a multi-camera or fixed installation, set a stable camera name and the observed device serial number, then confirm the resolved ROS node parameters and topic namespace after launch. Do not treat enumeration order alone as camera identity.

按锁定版 README 的支持设备表为准确型号选择 launch。Gemini 330 系列对应 `gemini_330_series.launch`。导入的 launch 默认 `camera_name=camera`、`serial_number` 为空、`device_num=1`，并提供 `usb_port`。多相机或固定部署应设置稳定的相机名和已读取的设备序列号；启动后再核对 ROS 节点实际参数和话题命名空间。不要仅凭枚举顺序判断相机身份。

Start the selected launch after sourcing Noetic and the workspace:

完成 Noetic 和工作区环境加载后启动所选 launch：

```bash
source /opt/ros/noetic/setup.bash
source ~/ros_ws/devel/setup.bash
serial="SERIAL_FROM_DEVICE_LIST"
roslaunch orbbec_camera gemini_330_series.launch camera_name:=camera serial_number:="$serial"
```

Replace the launch and serial with values supported by the actual model. An empty `serial_number` leaves device selection to the driver's default selection logic. Verify the actual node and parameters with `rosnode list`, `rosnode info <node>`, and `rosparam get <resolved-parameter>`.

按实际型号替换 launch 和序列号。`serial_number` 留空时由驱动默认选择逻辑选择设备。用 `rosnode list`、`rosnode info <node>` 和 `rosparam get <实际参数名>` 核对运行中的节点与参数。

<a id="ros1-first-capture"></a>

## First Noetic capture / Noetic 首次取帧

In another terminal, source the same environment and inspect the live ROS graph. This pinned source builds depth image names as `<camera_name>/depth/image_raw` and CameraInfo as `<camera_name>/depth/camera_info`; resolve names from `rostopic list` rather than assuming namespace remaps did not occur.

在另一个终端加载同一环境并检查运行中的 ROS 图。锁定源码按 `<camera_name>/depth/image_raw` 发布深度图，按 `<camera_name>/depth/camera_info` 发布 CameraInfo；实际名称以 `rostopic list` 为准，不能假设 namespace 没有被重映射。

```bash
source /opt/ros/noetic/setup.bash
source ~/ros_ws/devel/setup.bash
rosnode list
rostopic list
rostopic info /camera/depth/image_raw
rostopic hz /camera/depth/image_raw
rostopic echo --noarr -n 1 /camera/depth/image_raw
rostopic echo -n 1 /camera/depth/camera_info
```

These commands check message headers and topic flow only; they do not inspect pixel values. Verify matching image/CameraInfo stamps, dimensions and frame IDs separately from the center-pixel readback below. Confirm an image publisher, a subscriber connection, and increasing message stamps. The first command that subscribes to the depth image also matters: this wrapper creates/publishes streams in response to subscriber demand. `rostopic echo --noarr` shows message metadata without flooding the terminal with the pixel array. Save a representative message or record a rosbag only when the task needs an artifact; include the matching CameraInfo topic and keep the sample timestamps.

以上命令只检查消息头和话题流转，不检查像素值。应单独核对图像与 CameraInfo 的时间戳、尺寸和 frame ID，再进行下面的中心像素读取。确认图像发布端、订阅连接和递增的消息时间戳。订阅深度图的动作本身也很重要：该 wrapper 会按订阅需求创建/发布流。`rostopic echo --noarr` 可查看消息元数据而不把像素数组刷满终端。只有任务需要保存产物时才保存代表消息或录制 rosbag；同时记录匹配的 CameraInfo 话题和样本时间戳。

To read and validate an actual center pixel on Noetic, use a small subscriber after the launch is active. The header-only checks above are not a pixel readback:

Noetic launch 正常运行后，用小型订阅程序读取并检查真实中心像素。上面的 header 检查不等于像素读回：

```python
import rospy
from sensor_msgs.msg import Image

def read_one(msg):
    if msg.encoding != "16UC1" or msg.is_bigendian:
        raise RuntimeError(f"unexpected layout: {msg.encoding}, endian={msg.is_bigendian}")
    if msg.step < msg.width * 2 or len(msg.data) != msg.step * msg.height:
        raise RuntimeError("inconsistent step or image payload length")
    u, v = msg.width // 2, msg.height // 2
    i = v * msg.step + 2 * u
    value = int(msg.data[i]) | (int(msg.data[i + 1]) << 8)
    print(f"stamp={msg.header.stamp} frame={msg.header.frame_id} center=({u},{v}) raw={value} mm")
    rospy.signal_shutdown("one image checked")

rospy.init_node("orbbec_depth_pixel_check", anonymous=True)
rospy.Subscriber("/camera/depth/image_raw", Image, read_one, queue_size=1)
rospy.spin()
```

The printed `mm` interpretation follows the pinned wrapper conversion described below. This script validates one center sample and its payload layout only; it does not establish a calibrated range, valid-depth sentinel, sustained frame rate, or camera acceptance. Compare its header with the corresponding `/camera/depth/camera_info` message, then inspect CameraInfo dimensions and frame ID separately.

上例打印的 `mm` 解释依据下文固定版本 wrapper 的单位转换。脚本只验证一帧中心样本及其 payload 布局；不代表标定距离、有效深度哨兵、持续帧率或相机验收。将图像消息头与对应的 `/camera/depth/camera_info` 消息对照，再分别检查 CameraInfo 的尺寸和 frame ID。

## Read a depth pixel / 读取深度像素

The pinned v2.10.6 main image callback scales numerical depth before publishing `depth/image_raw`. With `depth_colorizer_mode:=none` (the pinned Gemini 330 default), it publishes little-endian `16UC1` millimetres. Divide valid samples by 1000 for metres. A successful colorizer output on the same topic is `MONO8` with `gray` or `RGB8` with `jet` and `jet_inv`. Those outputs contain display intensity or color. Check the active mode and actual message `encoding` before selecting a decoder. [Main publisher](../../upstream/OrbbecSDK_ROS1/src/ob_camera_node.cpp#L2841-L2860) · [Gemini 330 default](../../upstream/OrbbecSDK_ROS1/launch/gemini_330_series.launch#L216-L218)

固定 v2.10.6 的常规图像回调在发布 `depth/image_raw` 前对数值深度乘 SDK 深度比例。Gemini 330 固定 launch 默认 `depth_colorizer_mode:=none`，输出小端 `16UC1`，单位毫米，有效值除以 1000 得米。启用颜色映射且成功生成图像时，同一话题的 `gray` 输出 `MONO8`，`jet` 和 `jet_inv` 输出 `RGB8`。这些编码用于显示。按实际 `encoding` 和模式选择解码方式，数值深度无需再次乘 SDK 深度比例。

`publishRawDepthImage()` instead feeds the separately advertised `depth/image_unaligned` for software depth-to-color alignment when the unaligned output has a subscriber. It applies the SDK scale to its own unaligned sample with the depth optical frame. Use calibration matching that unaligned geometry. `publishRawDepthImage()` 负责软件 D2C 下的独立未对齐话题，订阅后才输出，使用该路深度坐标系和内参。 [Publisher setup](../../upstream/OrbbecSDK_ROS1/src/ros_setup.cpp#L4003-L4027) · [Unaligned callback](../../upstream/OrbbecSDK_ROS1/src/ob_camera_node.cpp#L1596-L1637) · [Pre-alignment call](../../upstream/OrbbecSDK_ROS1/src/ob_camera_node.cpp#L2386-L2391)

To read pixel `(u,v)`, first verify `0 <= u < width`, `0 <= v < height`, `encoding == 16UC1`, `step >= width*2`, `len(data) == step*height`, and `is_bigendian == false`. Its byte offset is `v*step + 2*u`; decode those two bytes as a little-endian `uint16`. Keep the raw value and report whether it is zero. The wrapper code does not establish one universal invalid-depth sentinel, so do not convert zero or any other value into a range without the exact camera's documentation. Pair the image with the `CameraInfo` whose header stamp, frame ID, width and height match that image; recalibrate/recheck after a profile or resolution change. An aligned depth image may use another frame ID and geometry, so do not pair it with unaligned depth intrinsics by assumption.

读取像素 `(u,v)` 前，先检查 `0 <= u < width`、`0 <= v < height`、`encoding == 16UC1`、`step >= width*2`、`len(data) == step*height` 且 `is_bigendian == false`。字节偏移为 `v*step + 2*u`，按小端解码两个字节为 `uint16`。保留原始值并注明是否为零。wrapper 源码没有规定适用于所有型号的无效深度哨兵值；没有对应相机的文档依据时，不要把零或其他值直接当成测距结果。配对 header 时间戳、frame ID、宽高一致的 CameraInfo。profile 或分辨率变化后重新核对标定。对齐深度图可能使用不同 frame ID 和几何关系，不要默认它可配未对齐深度内参。

## Troubleshoot a deployed Noetic camera / 排查已部署的 Noetic 相机

1. **No node or topics / 没有节点或话题** — check that `/opt/ros/noetic/setup.bash` and the correct workspace `devel/setup.bash` were sourced in the launch terminal; inspect `rosnode list`, `rosnode info`, and the resolved launch parameters. Confirm the ROS master and package path before changing camera settings.
2. **Node exists but no depth samples / 节点存在但没有深度样本** — subscribe and inspect `rostopic info`/`rostopic hz`; confirm `enable_depth`, the selected model's launch, device serial/USB port, and current USB connection. Check whether another process owns the device before restarting it. Compare requested stream dimensions/FPS to the model manual and the selected USB 2/3 connection.
3. **Permission denied or device open fails / 权限拒绝或设备打开失败** — inspect the device node and udev event/logs; verify the vendor udev rules were installed for this host and that the active user session has refreshed its device permissions. Avoid broad permission changes. Check `dmesg` and the actual USB device identity.
4. **Unexpected camera or namespace / 相机或命名空间不符** — read back the launched `serial_number`, `usb_port`, and `camera_name`; compare them with the connected device and resolved topic names. Enumeration order is not persistent identity.
5. **Build or stream profile failure / 编译或流 profile 失败** — match dependencies to Noetic, inspect `package.xml` and the build's first error, then choose the exact model launch and a mode enumerated by the target device. The README warns that USB 2.0/3.0 differences can require launch resolution/parameter changes; do not change several profiles together.
6. **Image topic appears idle / 图像话题空闲** — confirm a live subscriber is connected, then check image header stamps and CameraInfo separately. This wrapper's source gates stream work on subscribers; a topic name in `rostopic list` alone does not establish delivered frames.

1. **没有节点或话题** — 检查启动终端是否加载 `/opt/ros/noetic/setup.bash` 和正确工作区的 `devel/setup.bash`；查看 `rosnode list`、`rosnode info` 与 launch 实际参数。先确认 ROS master 和 package 路径，再改相机参数。
2. **节点存在但没有深度样本** — 订阅后查看 `rostopic info`/`rostopic hz`；确认 `enable_depth`、型号对应 launch、设备序列号/USB 端口和当前 USB 连接。重启前确认是否有其他进程占用设备。对照型号手册核实请求的分辨率/FPS 与 USB 2/3 连接。
3. **权限拒绝或设备打开失败** — 检查设备节点、udev 事件/日志；确认本机已安装厂商 udev 规则且当前用户会话已刷新设备权限。避免扩大设备权限。查看 `dmesg` 和实际 USB 设备身份。
4. **相机或命名空间不符** — 读回 launch 的 `serial_number`、`usb_port`、`camera_name`，并与已连接设备和实际解析的话题名对照。枚举顺序不是持久设备身份。
5. **编译或流 profile 失败** — 确保依赖对应 Noetic，检查 `package.xml` 和编译首个有效错误，再选择准确型号的 launch 和当前设备实际枚举的档位。README 提醒 USB 2.0/3.0 差异可能需要调整 launch 分辨率/参数；不要同时改多种 profile。
6. **图像话题存在但无样本** — 确认已连接活跃订阅者，再分别检查图像 header 时间戳和 CameraInfo。wrapper 源码会按订阅者控制流处理；`rostopic list` 中出现话题本身不能证明已有帧送达。

<a id="ros1-profile-and-image-encoding"></a>

## 开流档位与深度消息编码 / Capture profile and depth image encoding

按当前 ROS 1 包所用 SDK 枚举目标相机。`depth_format` 是开流档位的一项，ROS `sensor_msgs/Image.encoding` 是收到的图像编码。固定 wrapper 对 `Y11`、`Y12`、`Y16` 等档位可发布 `16UC1` 数值深度。需要 16 位深度数据时，用当前设备支持的组合开流，再按上文的订阅和像素读回核对编码、尺寸、步长及单位。硬性指定的开流格式应逐项匹配实际档位。 If profile matching fails, enumerate with the active ROS 1 SDK and follow the [shared profile recovery](../tasks/stream-configuration.md#stream-profile-vs-output-format). For a 16-bit image requirement, validate the received `16UC1` messages and pixel payload. [档位匹配 / Profile matching](../../upstream/OrbbecSDK_ROS1/src/ros_setup.cpp#L3292-L3309) · [图像编码 / Image encoding](../../upstream/OrbbecSDK_ROS1/src/ros_setup.cpp#L3758-L3780)

For runtime properties and compressed images, use the ROS 1 [service readback](../tasks/ros1-field-experience.md#ros1-property-readback) and [compressed subscription](../tasks/ros1-field-experience.md#ros1-compressed-images) procedures. 运行参数和压缩订阅分别按 ROS 1 [设备属性读回](../tasks/ros1-field-experience.md#ros1-property-readback)及[压缩图像接收](../tasks/ros1-field-experience.md#ros1-compressed-images)操作。

## Evidence boundary / 证据边界

This guide and imported files are a pinned source review, not a build or hardware acceptance report. No Noetic build, udev installation, USB capture, pixel sample, or camera validation was run for this change. Verify those steps on the deployed host and record the camera model, firmware, serial number, launch parameters, message samples, image layout, and matching CameraInfo before treating the integration as accepted.

本指南和导入文件是固定版本源码审阅，不是编译或硬件验收报告。本次未执行 Noetic 编译、udev 安装、USB 取流、像素读取或相机验证。应在部署主机执行并记录相机型号、固件、序列号、launch 参数、消息样本、图像布局和匹配的 CameraInfo，再判定集成验收。

## Exact source references / 精确源码引用

- [README distribution and branch identity](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/README.MD#L7-L25), [build steps](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/README.MD#L200-L260), and [supported models/launch names](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/README.MD#L290-L425).
- [Noetic package version and catkin metadata](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/package.xml#L1-L30); [Gemini 330 launch defaults and serial selection](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/launch/gemini_330_series.launch#L1-L15) and [device identity arguments](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/launch/gemini_330_series.launch#L204-L212).
- [Depth encoding and pixel width](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/ros_setup.cpp#L1524-L1530), [image topic construction](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/ros_setup.cpp#L3881-L3888) and [CameraInfo topic construction](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/ros_setup.cpp#L3955-L3965); [main depth scale and encoding](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/ob_camera_node.cpp#L2841-L2860), [unaligned depth publisher](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/ob_camera_node.cpp#L1596-L1637).
- [Apache-2.0 license](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/LICENSE).

## Pinned upstream files / 固定的上游文件

All imported repository files are pinned to [`orbbec/OrbbecSDK_ROS1` v2-main commit `3be4b7f0c2eed8c2537d8980442e47f70e2a9931`](https://github.com/orbbec/OrbbecSDK_ROS1/tree/3be4b7f0c2eed8c2537d8980442e47f70e2a9931). In the [bundled source manifest](../../manifests/sources.json), find this repository and commit to check file hashes and redistribution records.

所有导入的仓库文件均固定到 [`orbbec/OrbbecSDK_ROS1` v2-main 提交 `3be4b7f0c2eed8c2537d8980442e47f70e2a9931`](https://github.com/orbbec/OrbbecSDK_ROS1/tree/3be4b7f0c2eed8c2537d8980442e47f70e2a9931)。在[包内来源清单](../../manifests/sources.json)中按仓库和提交定位文件哈希及再分发记录。
