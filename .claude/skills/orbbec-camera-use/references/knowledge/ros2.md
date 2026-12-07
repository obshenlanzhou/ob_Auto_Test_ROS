# ROS 2安装、工作区与工程接入

按客户项目已有ROS接口接入相机。资料依据固定wrapper提交`ffba347cadc96d0457a91af59fc06cdf86052728`的[README](../upstream/OrbbecSDK_ROS2/README.MD)、[package.xml](../upstream/OrbbecSDK_ROS2/orbbec_camera/package.xml)、[CMakeLists](../upstream/OrbbecSDK_ROS2/orbbec_camera/CMakeLists.txt)及[安装页](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/build_the_package.md)。不同发布物使用对应资料；本Skill参考快照不是包含全部SDK二进制和依赖的ROS工作区。

<a id="固定环境与选择安装路线"></a>
<a id="select-wrapper"></a>

## 选择 ROS 2 工作区、已安装的相机驱动与依赖 / Select the ROS 2 camera wrapper and workspace

复用已有 ROS 2 underlay，相机驱动和依赖作为项目的 overlay 安装或构建。Reuse the project's ROS 2 underlay and install or build the camera driver and its dependencies in an overlay. Source both in order and use `ros2 pkg prefix orbbec_camera` to locate the active wrapper. Check its SDK dependency before installing another copy. If loading fails, [inspect its resolved libraries](#loaded-component).

先按[SDK来源选择](tasks/environment.md#sdk-source-selection)定位客户已有工作区/安装包及实际加载前缀，保留其wrapper与底层SDK组合。找不到适用输入时，再选择当地可用的完整源码或官方包。

**Ubuntu / WSL2。** 在目标 Linux 环境用 `apt-cache policy` 核对二进制包，或用 `colcon build --packages-up-to` 构建选中的相机包及依赖。Check apt availability or build a camera overlay in the target Linux environment. See [official installation](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/build_the_package.md#linux-binary-package-installation) and [WSL2 device access](tasks/platform-installation.md#wsl2-与-usb).

### Windows 原生 ROS 2 驱动 / Native Windows ROS 2 wrapper support

固定 wrapper 2.10.7 用 `uname/getconf` 选择 SDK，随附 Linux x64 库且使用 POSIX 同步。Windows 原生使用已适配的 `orbbec_camera` 构建，或用 Windows SDK 自建发布节点。Check the installed port via `ros2 pkg prefix orbbec_camera` and its package version. Confirm its actual parameters and topic types before applying the pinned wrapper's configuration.

对任一发布端，在收到的 raw `Image` 上核对 `len(data) == height * step`，`step` 包含行填充。Treat `width * 2` as the pixel bytes per row for `16UC1`; the received message supplies the full row stride. [原始负载与标定配对 / Image payload and paired calibration](tasks/calibration.md#ros-image-and-calibration-checks) · [Windows 原生安装 / Native Windows setup](tasks/platform-installation.md#windows-原生)

固定版本的依据：[CMake 平台选择 / Build platform selection](../upstream/OrbbecSDK_ROS2/orbbec_camera/CMakeLists.txt#L118-L134) · [POSIX 共享内存 / POSIX shared memory](../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp#L363-L368)。Windows 原生移植的实际版本和适用参数以项目的已装节点为准。

### macOS 原生驱动 / Native macOS wrapper

固定 wrapper 的公开支持表列出 Linux。可复用适配过的原生安装。使用随包候选时，检出 `c153462` 后运行 `prepare_macos_overlay.py`，由它校验并应用 `macos-c153462.patch`，再用 `-DORBBEC_SDK_DIR` 构建。The SDK directory override belongs to that patched build. [完整准备命令和版本条件 / Native preparation and build](tasks/ros2-macos.md#隔离环境与构建入口)

### 接入检查 / Verify the selected wrapper

记录目标OS/架构、宿主/容器/WSL关系、ROS发行版、已有工作区和驱动来源。使用项目依赖或完整源码构建，安装包内的 `upstream/OrbbecSDK_ROS2` 用于查阅。其他平台见[平台指引](tasks/platform-installation.md)。

首次接入彩色、深度和标定时，用适配驱动的型号 launch，核对 `enable_color` 和 `enable_depth`。若使用原生 SDK 自建节点，每路发布 `sensor_msgs/msg/Image` 和对应的 `sensor_msgs/msg/CameraInfo`。For first capture, enable both streams in the model launch or publish an Image and its paired CameraInfo per stream from the SDK node. [启动与实收验证 / RGB-D start and verify](#ros2-rgbd-start-and-verify)

需要联网安装时先看[下载源与依赖范围](tasks/environment.md#dependency-downloads)：中国网络可选择官方Gitee源码入口，Ubuntu/ROS的APT源另行选择；安装前查看包候选与依赖计划，避免为无界面采集默认拉取整个桌面环境。

在新终端先加载所选ROS环境，例如项目明确使用Jazzy时`source /opt/ros/jazzy/setup.bash`；核对`ROS_DISTRO`和实际路径，不只设置这个变量来假装切换发行版。切换发行版或构建基线时使用新的终端/工作区，避免保留另一个ROS环境和已构建的旧overlay。

生成bash启动脚本时，在开启`set -u`之前加载ROS及工作区setup，或对加载部分暂时关闭nounset；部分setup引用未定义的环境变量，会在此模式下报`AMENT_TRACE_SETUP_FILES: unbound variable`而尚未启动相机。`set -e`与`pipefail`不等同于nounset，无需为保留错误退出而同时开启`-u`。

<a id="ros2-binary-or-source"></a>

### Linux 软件包与源码构建 / Linux binary package and source build

Keep the distribution, platform architecture and delivery route separate. The pinned `v2-main` README lists Foxy, Humble, Jazzy, Lyrical and Rolling. The official Developer Guide marks Rolling experimental. The SDK v1 wrapper's legacy `main` README lists Foxy, Humble and Jazzy. [Pinned v2 README](../upstream/OrbbecSDK_ROS2/README.MD#L48-L54) · [Pinned Developer Guide](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/1_overview/introduction.md) · [Legacy main README](https://github.com/orbbec/OrbbecSDK_ROS2/blob/0ea4ab68f5b8ddf22998b7c45d251dc58ea2779e/README.MD#L1-L12)

| 目标发行版 / Target distro | v2.10.7 GitHub 发布资产 / Release assets | 选型 / Selection |
| --- | --- | --- |
| Foxy | 该标签无 Foxy 附件 / No Foxy asset | v2.10.7 发布说明记录了 Foxy 依赖修复。核对目标 apt 候选，或在 Foxy underlay 构建匹配源码。 |
| Humble、Jazzy、Lyrical | 各有 amd64 与 arm64 两份 ZIP / Each has an amd64 and an arm64 ZIP | 用 `dpkg --print-architecture` 核对平台，按 distro 和架构选同一标签的附件，或独立核对 apt 路线。 |
| Rolling | 该标签无 Rolling 附件 / No Rolling asset | 官方开发指南标为实验性。核对目标 Rolling underlay 的实际依赖与 apt 候选，需要源码时记录构建提交。 |

[Release v2.10.7 and assets](https://github.com/orbbec/OrbbecSDK_ROS2/releases/tag/v2.10.7) · [Published asset names](https://api.github.com/repos/orbbec/OrbbecSDK_ROS2/releases/tags/v2.10.7)

GitHub 附件和目标系统 apt 源是两条独立渠道。实际编译、加载与取流按部署组合记录。既有 Jazzy 客户任务回执对应 Ubuntu 24.04 x86_64 容器用户态、wrapper 2.10.7、SDK 2.10.6，以及固件 1.8.10 的一台 Gemini 335 USB。

- Use the matching binary package when the target Linux distribution and architecture have an apt candidate. Check it with `apt-cache policy`. For a source overlay, build the selected camera packages and their dependencies with [colcon package selection](#依赖与源码构建).
- **deb路线**：用`apt-cache policy ros-${ROS_DISTRO}-orbbec-camera ros-${ROS_DISTRO}-orbbec-description`查看目标源实际候选，记录apt源、候选与安装版本，再按固定README安装。没有候选先区分发行版、架构和源配置，不直接判为相机不支持。二进制包不需要先在另一个SDK目录重新编译。
- **源码路线**：选择完整wrapper源码和明确提交；官方文档的`v2-main`是移动分支，复现时记录实际commit。只在本任务工作区构建，保留原有客户工程。系统已有旧deb并不要求先全局卸载，关键是明确选择的overlay、包前缀和实际库。
- **版本解释**：此固定提交三份[驱动](../upstream/OrbbecSDK_ROS2/orbbec_camera/package.xml)、[消息](../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/package.xml)、[描述](../upstream/OrbbecSDK_ROS2/orbbec_description/package.xml)清单均为2.10.7，驱动声明消息包至少2.10.7。它不是任意apt源当前版本，也不自动等于实际加载的SDK版本；不要将另一次2.10.6源码结果或旧deb行为直接用于本组合。

## 依赖与源码构建

先使用目标发行版对应的ROS环境，并检查所选包的`package.xml`、CMake及README。rosdep的key不一定是apt包名，例如`nlohmann-json-dev`与Ubuntu的`nlohmann-json3-dev`不能只按字符串照抄。rosdep解析是安装入口，实际CMake要求和启动依赖也要齐备。

在完整工作区根目录，可按目标环境使用rosdep解析选定源码的依赖；已有rosdep初始化时不要重复初始化或重写系统配置。没有网络或内网规则源时先准备依赖清单，不能通过忽略未解析key宣称依赖已完整。常见形式为`rosdep install --from-paths src --ignore-src --rosdistro "$ROS_DISTRO" -y`；这是工作区范围的操作，包含哪些源码包必须预先明确。[rosdep选项定义](https://github.com/ros-infrastructure/rosdep/blob/master/src/rosdep2/main.py)说明`--ignore-src`跳过已发现的源码包key，不代表其他外部依赖也可省略（2026-11-12核对）。

固定README还列出以下Ubuntu依赖入口，系统包和目标ROS前缀必须按项目环境核对：

```bash
sudo apt install libgflags-dev nlohmann-json3-dev \
  ros-${ROS_DISTRO}-image-transport ros-${ROS_DISTRO}-image-transport-plugins \
  ros-${ROS_DISTRO}-compressed-image-transport ros-${ROS_DISTRO}-image-publisher \
  ros-${ROS_DISTRO}-camera-info-manager ros-${ROS_DISTRO}-diagnostic-updater \
  ros-${ROS_DISTRO}-diagnostic-msgs ros-${ROS_DISTRO}-statistics-msgs \
  ros-${ROS_DISTRO}-xacro ros-${ROS_DISTRO}-backward-ros \
  libdw-dev libssl-dev mesa-utils libgl1 libgoogle-glog-dev
```

这不是完整离线依赖包。CMake还要求OpenCV、Eigen3、message_filters、tf2、rclcpp组件/Action、yaml-cpp、camera_calibration_parsers等，具体以固定依赖列表为准；不能因它们在已安装的ROS环境里恰好存在就漏记。`orbbec_description`另依赖robot_state_publisher、RViz2、xacro等；只检查驱动包不代表描述/显示路线已准备好。RK/NVIDIA硬件解码开关有独立系统依赖，默认相机接入不要求擅自启用这些开关。

源码构建可以按原README构建独立工作区，或在明确包范围后使用以下选择方式：

```bash
colcon build --packages-up-to orbbec_camera orbbec_description \
  --event-handlers console_direct+ --cmake-args -DCMAKE_BUILD_TYPE=Release
```

`--packages-up-to`包含所选包的递归依赖，避免仅选驱动而漏掉同工作区消息包；它不下载缺失依赖。依据[colcon官方参数说明](https://colcon.readthedocs.io/en/released/reference/package-selection-arguments.html)。保留各包构建结果、首个有效错误和实际产物。失败时针对依赖/编译错误修正，不反复清空客户工作区，也不将`aborted`包算构建成功。

<a id="实际加载包与sdk"></a>
<a id="loaded-component"></a>

## 组件加载失败时检查实际库 / Diagnose an undefined symbol when loading a ROS 2 camera component

构建成功后，新终端先加载对应ROS环境，再加载本工作区`install/setup.bash`。使用下列查询确认实际前缀，并读取前缀下的`share/<包名>/package.xml`及`share/orbbec_camera/launch/`：

```bash
ros2 pkg prefix orbbec_camera
ros2 pkg prefix orbbec_camera_msgs
ros2 pkg prefix orbbec_description
```

`ros2 pkg list`中有同名包只证明可发现；编辑源码后仍加载旧deb或另一工作区时，参数表和修改不会按预期生效。固定CMake从`orbbec_camera/SDK/x64`或`SDK/arm64`选择头文件和库，32位ARM分支报错；不是默认`find_package`任意系统OrbbecSDK。安装阶段复制对应`.so`和extensions，并包含来源库路径的RPATH设置，因此保留目标库和扩展的来源，避免混入另一套SDK。

Linux 上若 `component_container` 报 `Failed to load library ... undefined symbol`，先看失败的组件路径和符号。对日志中实际的组件运行 `ldd -r /path/to/liborbbec_camera.so`，核对其链接的 ROS 库是否来自当前环境。若驱动是在另一套 Jazzy 二进制环境中构建，使用匹配的运行环境，或在当前 underlay 的新构建目录重新编译驱动，再用原订阅器确认收到图像。相同的 ROS 发行版名不能保证两套二进制兼容。

If the ROS component fails to load with an undefined symbol, check the component and ROS library paths in the active environment. A matching underlay or a fresh driver build against it can resolve a binary mismatch. Verify the repair by receiving camera images.

常规接入以真实相机消息验证运行，记录驱动日志可直接取得的版本。仅在指定版本、迁移或库冲突诊断需要时，核对实际进程/组件加载的库；Linux的`ldd`只辅助检查依赖解析，不单独证明组件已加载。不要因为容器进程存在就断言相机组件正常。固定节点既注册`orbbec_camera::OBCameraNodeDriver`组件，也提供`orbbec_camera_node`可执行入口，二者启动方式与节点名不必相同。

若正常停止后仍出现 `process has died`，核对报错的子进程、退出码和崩溃栈。驱动与订阅器都应正常结束，并能在新进程中重新取流；外层 `ros2 launch` 的退出码有时仍是 0。若问题出现在组合容器销毁阶段，可在相同流配置下用随驱动安装的独立节点复核。

If shutdown reports a child process crash, inspect the driver and consumer exit records. When the stack points to component-container teardown, the installed standalone driver node can help isolate the issue. Confirm clean shutdown and fresh-process capture on the target.

Linux USB权限按目标安装方式处理：安装包可在其真实前缀的`share/orbbec_camera/udev/`提供规则，源码另有`scripts/install_udev_rules.sh`。先确认文件和主机归属；容器/WSL设备通道与宿主udev分开处理，不用`sudo`运行整个相机节点代替正确设备权限。

## 配置和客户数据链路

官方 Document 分支的[启动参数](../upstream/OrbbecSDK_ROS2-docs/docs/zh/source/camera_devices/4_application_guide/launch_parameters.md)、[坐标系与 TF](../upstream/OrbbecSDK_ROS2-docs/docs/zh/source/camera_devices/4_application_guide/coordinate_and_tf.md)和[多机同步](../upstream/OrbbecSDK_ROS2-docs/docs/zh/source/camera_devices/5_advanced_guide/multi_camera/multi_camera_synced.md)已有中文正文。The documentation branch has a separate revision from the driver. Check parameter names and defaults against the launch files shipped with the installed wrapper.

型号launch、流开关、profile及YAML优先级见[ROS启动配置](tasks/ros-launch-configuration.md)。默认启动不等于客户要求的完整流组合；参数被接受也不证明设备实际启用了目标格式/帧率。

在客户现有节点中订阅所需数据，保持原有接口和处理流程，按[ROS消费者](tasks/ros2-consumer.md)核对QoS、Image/CameraInfo、IMU、PointCloud2、TF与时间语义。命名空间、节点名、话题名和frame_id分别核对，不能用一个camera_name字符串推导所有运行实体。

需要录制时保存完整输入与配置，再按[录制回放](tasks/record-replay.md)让原消费者处理回放数据。服务控制和重开检查原节点的数据恢复及正常退出。下游SLAM/导航等任务还需其实际输出，基础消息有数据只证明输入层。零拷贝与Isaac ROS暂缓；完整结果按[数据验收](data-validation.md)分别记录。

<a id="ros2-rgbd-start-and-verify"></a>

### 启动 ROS 2 彩色、深度并核对标定 / Start ROS 2 color and depth and verify calibration

1. [复用 ROS 2 工作区并确认驱动适用平台 / Reuse the underlay and select the platform driver](#select-wrapper). On Linux, `colcon build --packages-up-to orbbec_camera` includes workspace dependencies such as `orbbec_camera_msgs`. For the bundled native macOS port, prepare the pinned checkout and apply the patch before configuring. For a native SDK publisher, publish each stream's Image and matching CameraInfo from the same acquired frame.
2. 启动实际数据流 / Start the streams. Set `launch_file` to the installed wrapper's launch filename for the camera model. Inspect it with `ros2 launch orbbec_camera "$launch_file" --show-args`, then run `ros2 launch orbbec_camera "$launch_file" enable_color:=true enable_depth:=true` for a launch that exposes these flags. Set the `color_*` and `depth_*` profile arguments when needed, using supported width, height, frame rate and format. [固定参数 / Pinned arguments](../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_330_series.launch.py#L117-L146)
3. 核对实收图像与本路标定 / Use `--image-info-pair` in the [subscription checker](tasks/ros2-consumer.md#exact-image-info-pair) for the wrapper's co-stamped messages. Check dimensions, optical `frame_id` and `len(image.data) == image.height * image.step`; `step` includes row padding（含行填充）. Record `distortion_model` and `D/K/R/P`. [消息检查 / Message checks](tasks/calibration.md#ros-image-and-calibration-checks)
4. 跨流投影 / For raw depth-to-color projection, use the separate extrinsics with row-major rotation. The pinned wrapper's numeric `16UC1` depth is in millimetres. Deproject with `Z_m = sample / 1000.0` and use the published translation directly in metres. If the publisher already outputs metre depth, use its value directly. [外参与坐标帧 / Extrinsics and frames](tasks/calibration.md#ros-camera-calibration) · [转换源码 / Pinned conversion](../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp#L296-L307)

## 取流与构建故障 / Common streaming and build failures

### 深度压缩话题无有效数据 / Empty compressed depth topic

16 位深度优先订阅 `depth/image_raw/compressedDepth`，在实际命名空间下用专用 `compressed_depth_image_transport` 解码。只启动一个压缩订阅者，确认收到非空载荷并解码出预期的 `16UC1` 深度，再核对尺寸、单位和无效值。Femto Bolt 的报告涉及通用 `/compressed` 数据为空，以及压缩链路受原始订阅者影响。维护者称两项修正在 2.10.7，升级后仍应在实际加载的发行物上验证。旧消费者依赖 `/compressed` 时，单独检查该端点的 `format` 和解码结果。 [#225](https://github.com/orbbec/OrbbecSDK_ROS2/issues/225) · [#226](https://github.com/orbbec/OrbbecSDK_ROS2/issues/226) · [解码检查](tasks/ros-advanced.md#压缩图像)

For 16-bit depth, subscribe to `depth/image_raw/compressedDepth` using the dedicated transport. Test with a compressed-only subscriber and verify a non-empty payload, decoded type, dimensions, units, and invalid samples. The maintainer identifies 2.10.7 as containing the fixes for the reported failures. Existing consumers of the generic `/compressed` endpoint need an independent format and decode check. [#225](https://github.com/orbbec/OrbbecSDK_ROS2/issues/225) · [#226](https://github.com/orbbec/OrbbecSDK_ROS2/issues/226)

### 增强深度缺帧 / Incomplete FrameSets in enhanced depth

Gemini 335L 使用增强深度滤波时，若日志反复报告 FrameSet 缺彩色或深度，检查 `frame_aggregate_mode`。固定 wrapper 将 `full_frame` 映射为 SDK 的完整帧集合模式。报告者改为 `frame_aggregate_mode:=full_frame` 后恢复。改动后检查增强深度实际输出、到达率和时延。 [#200](https://github.com/orbbec/OrbbecSDK_ROS2/issues/200) · [增强深度配置](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/enhanced_depth_filter.md)

For Gemini 335L enhanced depth, try `frame_aggregate_mode:=full_frame` if the filter repeatedly receives incomplete color/depth FrameSets. Verify enhanced output, delivered rate, and latency after the change. [#200](https://github.com/orbbec/OrbbecSDK_ROS2/issues/200)

### 眼前图像与标定参数不一致 / CameraInfo and image geometry disagree

从同一流读取 Image 和 CameraInfo，检查尺寸、`frame_id`、`distortion_model`、`D`、`K`、`P`。原始畸变图按 `K` 与 `D` 处理，去畸变输出用实际对应的投影。Femto Bolt 旧版的原图 `P` 左侧 3×3 与 `K` 相同，不能据此判断已矫正。Gemini 336L 曾报告 `plumb_bob` 配八个系数，固定源码按模型分别输出五项 `plumb_bob`、八项 `rational_polynomial` 或四项 `equidistant`。遇到模型和系数数目不匹配，核对实际驱动及标定覆盖来源。 [#169](https://github.com/orbbec/OrbbecSDK_ROS2/issues/169) · [#216](https://github.com/orbbec/OrbbecSDK_ROS2/issues/216) · [固定 CameraInfo 转换源码](../upstream/OrbbecSDK_ROS2/orbbec_camera/src/utils.cpp)

Validate the geometry against the matching image. Use `K` and `D` for distorted pixels and the matching projection for rectified output. A `plumb_bob` message with eight coefficients warrants checking the installed driver and calibration override before deprojection. [#169](https://github.com/orbbec/OrbbecSDK_ROS2/issues/169) · [#216](https://github.com/orbbec/OrbbecSDK_ROS2/issues/216)

### Femto Mega 彩色与深度帧率设置 / Different color and depth FPS on Femto Mega

若彩色设置 5 FPS 仍取到 30 FPS，先核对已协商的 profile 和 `sync_mode`。一组 Femto Mega 现场配置改用 `sync_mode:=free_run` 后，MCAP 内彩色约 5 Hz、深度约 30 Hz。需要同时降低深度帧率时，按维护者建议核对深度与 IR 的分辨率和帧率是否匹配。这项模式调整无需同时关闭 `enable_frame_sync`。用实际消息时间和录包统计检查各流。 [#97](https://github.com/orbbec/OrbbecSDK_ROS2/issues/97) · [固定 Femto Mega launch](../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/femto_mega.launch.py)

For independent Femto Mega color and depth rates, check `sync_mode:=free_run` and the negotiated profiles. In one report, MCAP contained color at 5 Hz and depth at 30 Hz. When changing depth FPS, check that the depth and IR profiles agree in dimensions and FPS as required by the device. Measure the delivered cadence on each stream. [#97](https://github.com/orbbec/OrbbecSDK_ROS2/issues/97)

### 以太网可发现但取不到流 / Ethernet discovery works but streaming fails

Gemini 335Le 显示 `STARTING` 并连续报 RTP 超时时，分别检查 GVCP 控制和 RTP 图像包。若 SDK 日志显示控制通信正常而相机网口上没有 RTP，先核对相机固件、相机与主机网段及路由，再保存 SDK 调试日志和相机侧网口抓包。原案例的维护者针对固件 1.6.00 建议在 1.8.10、SDK/ROS 2 wrapper 2.9.3 或以上版本重新上电复测；帖子没有记录复测结果。只有在 SDK 已收到图像后，再定位 ROS 图像发布及 DDS 接收。 [#211](https://github.com/orbbec/OrbbecSDK_ROS2/issues/211)

For a Gemini 335Le stuck in `STARTING` with RTP timeouts, check GVCP control and RTP media traffic independently. For the reported FW 1.6.00, the maintainer suggested retesting FW 1.8.10 with SDK/wrapper 2.9.3 or later after a power cycle. With working control and absent RTP, check firmware, the camera-facing interface and route, and collect an SDK debug log and packet capture. [#211](https://github.com/orbbec/OrbbecSDK_ROS2/issues/211)

### SDK 库文件格式错误 / Bundled SDK library has an invalid file format

Windows 解压后移到 Linux 的源码曾出现 `libOrbbecSDK.so: file format not recognized`，原因是库符号链接变成了只有目标文件名的文本。用 `ls -l` 查看链接，用 `file -L <库路径>` 检查目标是否为架构匹配的 ELF。若目标缺失、变成文本或架构错误，从完整来源在 Linux 重新检出或解压，再验证实际加载的库。交叉编译时也要查目标 ABI，固定 CMake 使用构建主机的 `uname -m` 参与选择 SDK 目录。 [#47](https://github.com/orbbec/OrbbecSDK_ROS2/issues/47) · [#141](https://github.com/orbbec/OrbbecSDK_ROS2/issues/141) · [固定 CMake](../upstream/OrbbecSDK_ROS2/orbbec_camera/CMakeLists.txt)

For `libOrbbecSDK.so: file format not recognized`, check the symlink and its target with `ls -l` and `file -L`. Re-extract or check out the complete source on Linux if the link was flattened into text. For cross-compilation, also verify the linked library's target ABI. [#47](https://github.com/orbbec/OrbbecSDK_ROS2/issues/47) · [#141](https://github.com/orbbec/OrbbecSDK_ROS2/issues/141)

多机启动、QoS、标定、时间和跨版本迁移的具体案例见 [ROS 2 field experience](tasks/ros2-field-experience.md)。
