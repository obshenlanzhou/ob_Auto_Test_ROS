# ROS 1 现场排障与版本变更 / ROS 1 field troubleshooting and release changes

先区分 ROS 发行版、ROS 1 wrapper 的版本或源码提交、实际加载的 Orbbec SDK 和设备固件。ROS-O 与 Noetic 可共用相机检查步骤，构建时各自确认依赖和工作区。下面的版本是 ROS 1 wrapper 的 GitHub Release。按客户工程实际加载的版本和具体相机复验。[ROS 1 接入流程](../workflows/ros1.md)

Record the ROS distribution, ROS 1 wrapper version or commit, native SDK loaded by the node, and device firmware separately. Noetic and ROS-O share camera checks. Verify the build and dependencies in the actual environment. The versions below are Orbbec's ROS 1 wrapper releases.

<a id="ros1-versions"></a>

## 判断修复是否已发版 / Determine whether a correction shipped

1. 用运行节点确认实际工作区和包路径。用 `rosversion orbbec_camera` 记录 wrapper 版本，再从实际命名空间的服务清单找到 SDK 版本服务，读取当前设备固件。Record the resolved package and wrapper version, the SDK reported by the running node, and firmware from the target device. [ROS 1 公版服务示例](../../upstream/OrbbecSDK_ROS1/README.MD)
2. 先按症状查对应 Release，再用变更记录定位实现和具体提交。开发提交、合并记录、历史目标分支和正式发版各有证据。有些历史 v2 Release 的 GitHub 目标字段是 `main`，正文却列出 v2 SDK。以实际标签提交和发布正文确定该版内容。Use the exact published tag commit and notes to establish release contents. The historical GitHub target branch field alone is insufficient. [v2.4.7](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.4.7.md) · [v2.0.9](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.0.9.md)
3. 用客户的目标型号、固件、配置和应用复现原问题，再换匹配的正式版本复验原输入和原输出。保留首次错误和读回数据。Keep the original condition fixed when testing an upgrade. Record whether the requested payload and the original consumer now work.

| 需求或症状 / Symptom or request | 发布记录与验证 / Release evidence and readback |
| --- | --- |
| 更新固件后无流，调用 reboot 服务时偶发断连 / No stream after firmware update or a sporadic disconnect after reboot service | v2.4.7 发布说明列出这两项修复，内置 SDK 是 v2.4.11。核对是否吻合相同条件，重启后核对目标身份、固件和连续帧。 / Match the reported route, then verify device identity, firmware and fresh capture. [v2.4.7](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.4.7.md) |
| Gemini 305g 首次接入或找不到旧 launch / Gemini 305g setup or a missing launch | v2.8.6 增加 305g 专用 launch，v2.9.3 合并到 Gemini 301 系列。读取所装版本实际 launch 文件，并用该机实测流配置和数据。 / Check the launch file in the installed release. [v2.8.6](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.8.6.md) · [v2.9.3](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.9.3.md) |
| 设备状态订阅程序升级后字段不符，旧模型预览启动命令失效 / Status subscriber or model preview breaks after upgrade | v2.10.6 改了 `device_status` 消息结构，并用 `view_model.launch` 合并模型预览。分别核对运行消息类型和字段、实际 launch 参数及模型。 / Inspect the deployed message definition and the installed preview launch arguments. [v2.10.6](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.10.6.md) |

历史发布正文存在跨仓库引用。ROS 1 v2.4.7 的表格写了 `gemini_330_series.launch.py`，该标签实际文件是 `launch/gemini_330_series.launch`。历史 v1.5.8 的 Full Changelog 链接指向 ROS 2。用同仓库的标签提交或已安装文件核对启动命令和修复归属。 / Historical release pages can contain cross-repository links or launch suffixes. Resolve them against the exact ROS 1 tag and the installed file. [v2.4.7 标签实物](https://github.com/orbbec/OrbbecSDK_ROS1/blob/382deeb9037fa97899c131efe9ab8d2239f8d1d6/launch/gemini_330_series.launch) · [v1.5.8 发布说明](../../upstream/github-history/OrbbecSDK_ROS1/releases/v1.5.8.md)

<a id="ros1-firmware-update-tool"></a>

## Firmware and preset updates in v2.10.6 / v2.10.6 的固件与预设升级

v2.10.6 的相机 launch 移除了 `upgrade_firmware`、`preset_firmware_path`。这两个旧名称仍作为**独立工具**里的弃用 CLI 别名解析。新命令使用 `--firmware_path` 或 `--preset_path`，文件类型按型号和实际任务选择。在目标 ROS 1 工作区先用 `rosrun orbbec_camera firmware_update_tool --help` 确认正在用的工具。 [v2.10.6 release](https://github.com/orbbec/OrbbecSDK_ROS1/releases/tag/v2.10.6) · [Pinned tool guide](https://github.com/orbbec/OrbbecSDK_ROS1/blob/5ea6f0fcf29ae74a01a8bbf50d18f35d9694dc40/docs/en/source/camera_devices/6_benchmark/firmware_update_tool.md) · [Deprecated CLI aliases](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/firmware_update_tool.cpp#L217-L273)

Stop capture on the target and match its serial and update file to the [model-specific procedure](maintenance.md). Run `rosrun orbbec_camera firmware_update_tool --serial_number "$serial" --firmware_path "$firmware"` for firmware. After the prescribed reboot and reconnect, verify the same serial, read back the firmware version and confirm the original consumer receives fresh frames. 固件更新按同一序列号、实际版本和原有取流配置复验。

单独安装可选深度预设时，使用同一序列号及 `--preset_path "$preset"`。工具在写入终态 `STAT_DONE` 或 `STAT_DONE_WITH_DUPLICATES` 后读取可用预设列表。核对预期预设名称及设备可读的版本，若有重复则确认请求的预设实际在列表。仅在任务另外要求启用预设时执行选择，再读回活动预设并验证新帧。A preset-only run adds optional presets without selecting one or performing the firmware reboot sequence. Check the available preset list and record whether versions are exposed. [Preset update and readback](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/firmware_update_tool.cpp#L625-L648)

<a id="ros1-install"></a>

## 安装、构建和 catkin 工作区 / Installation and catkin workspaces

保留原工程的 ROS 发行版、依赖来源、编译器和第一条失败信息。用新 shell 加载指定 ROS 1 underlay，再加载为它构建的工作区。让 `rospack find orbbec_camera` 指向预期包，再检查 launch 和运行结果。Noetic 和 ROS-O 使用各自的包源及实际安装前缀。使用历史发行物时，先核对其宿主架构和实际文件再复用。 / Source the intended ROS 1 underlay and its own workspace in a fresh shell. Verify the package location, then build and capture using the target dependencies. [Noetic 与 ROS-O](../workflows/ros1.md#ros-one)

源码构建成功但部署后找不到 `orbbec_camera_node` 时，对照使用 devel 和 install 工作区的 `rospack find` 及实际可执行文件。#22 针对历史构建报告了安装目标漏掉 executable，#29 提出了调整，核对所用分支的安装规则及发行包是否包含该文件。 / When the node is available in a devel space but absent after installation, inspect the exact release's CMake install rules and package file list. [#22 安装产物](https://github.com/orbbec/OrbbecSDK_ROS1/issues/22) · [#29 候选修改](https://github.com/orbbec/OrbbecSDK_ROS1/pull/29)

<a id="ros1-device"></a>

## 枚举、选错设备、网口与重连 / Device selection, Ethernet and reconnect

确认相机接口、序列号及固件，再核对实际 launch 的设备选择器。多机按序列号或经验证的端口分别绑定命名空间。网口问题记录 IP、网络接口和当前发现方式。v2.4.7 的 Gemini 330 launch 发行说明记录了 `enumerate_net_device` 默认值的变化，部署中用运行参数读回实际默认。v2.8.6 引入 `ip_config_tool`，合并了原 `set_device_ip` 的能力。使用已安装版本的帮助和当前设备身份来选工具。 / Identify the transport and serial first. Verify the active discovery setting and selected camera. Use the actual installed tool for network configuration. [v2.4.7](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.4.7.md) · [v2.8.6](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.8.6.md) · [网口相机](network-camera.md)

多机或外层设置 `ROS_NAMESPACE` 后，逐个对照节点的实际发布和订阅连接。#23 报告历史版本混用了根话题和命名空间下的话题。用 `rosnode info` 和 `rostopic info` 确认每路消息来自期望相机。 / Inspect resolved names from each running node before changing launch remaps. [#23 命名空间](https://github.com/orbbec/OrbbecSDK_ROS1/issues/23)

<a id="ros1-streams"></a>

## 话题已出现、无帧或切流后错帧 / Topics without frames and stream switching

从实际话题清单读取话题名和订阅关系。对订阅驱动采集的路径，启动真实订阅端，记录请求与实收 profile、帧号或时间戳、图像编码和实际负载。v2.9.3 增加运行时切换 profile 和 D2C 模式，并按设备能力动态创建服务。要切换时，从部署进程读取实际服务名和类型，核对参数读回、新帧及配套 CameraInfo。 / Discover the services of the running device. Check requested and received profiles and compare payload and CameraInfo after switching. [v2.9.3](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.9.3.md) · [ROS 1 首帧检查](../workflows/ros1.md#ros1-first-capture)

切换到 YUYV、UYVY、I420、NV12 或 NV21 后出现编码或布局异常时，v2.10.6 的发布说明记录了对应修复。按实际分辨率、encoding、step 和样本验证 ROS 图像，检查订阅端解码后的结果。 / For malformed color data after a runtime profile switch to these formats, replay the exact transition and check message layout and decoded pixels. [v2.10.6](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.10.6.md) · [图像格式验证](image-formats.md)

当单流可用、组合开流报同步失败时，先记录每个请求 profile 的分辨率、格式和帧率，然后以设备实际支持的配置复验各路。#5 的 Femto Mega 工位从彩色 25 FPS 与深度 30 FPS 改成两路 25 FPS 后报告恢复。这个对照仅适用于该报告的版本与配置。 / Reproduce the single-stream and paired cases with supported profiles. The paired 25 FPS result in #5 was specific to that configuration. [#5 Femto Mega 组合取流](https://github.com/orbbec/OrbbecSDK_ROS1/issues/5)

<a id="ros1-property-readback"></a>

## Read and modify device properties / 查询与读回设备属性

Use the ROS 1 v2 [runtime property workbook](https://raw.githubusercontent.com/orbbec/OrbbecSDK_ROS1/5ea6f0fcf29ae74a01a8bbf50d18f35d9694dc40/docs/en/source/_static/files/runtime_modifiable_parameters.xlsx) from the pinned Document revision. Its SDK and ROS permission columns are labelled for Gemini 336 and 336L. For the target model and firmware, use the workbook to find the SDK property, listed range and proposed ROS get/set/reset endpoints. Check installed endpoint types and actual device permissions before relying on those routes. A blank cell leaves the mapping unspecified. SHA-256 `d2cda6c807648a0c614bea359fd4e1f2217785ff4a74565a1d9e960962cfd381`. [Pinned workbook introduction](https://github.com/orbbec/OrbbecSDK_ROS1/blob/5ea6f0fcf29ae74a01a8bbf50d18f35d9694dc40/docs/en/source/camera_devices/4_application_guide/runtime_modifiable_parameters.md)

1. 用 `rosservice list` 找出实际命名空间下的接口，再用 `rosservice type <resolved-service>` 和 `rossrv show <type>` 检查请求与返回字段。工作簿按 Gemini 336／336L 标注 SDK 和 ROS 权限。其他型号、固件和 wrapper 组合应另查支持和实际范围。启动配置存储在 ROS 参数服务里，设备属性读回要走对应设备服务。
2. 例如表第 140 行将彩色曝光 `OB_PROP_COLOR_EXPOSURE_INT` 对应到 `get_color_exposure`、`set_color_exposure` 和 `reset_color_exposure`。固定源码中 get 请求为空，返回包含 `data`、`success` 和 `message`；set 请求的 `data` 为 `int32`。若任务需要手动曝光，先保存原自动曝光状态和读数，只在目标支持并需要时关闭自动曝光，从目标允许范围选值写入。 [Pinned registration](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/src/ros_service.cpp#L112-L137) · [GetInt32](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/srv/GetInt32.srv) · [SetInt32](https://github.com/orbbec/OrbbecSDK_ROS1/blob/3be4b7f0c2eed8c2537d8980442e47f70e2a9931/srv/SetInt32.srv)
3. 写入后重新调用 getter 或使用该属性已确认的独立读回；有数据影响的控制还要检查原订阅端的新帧。保留原值、请求、服务结果、实际读回和新帧。按任务要求保留或还原设置。A service response is one observation. Confirm the resulting property value and frame output separately.

<a id="ros1-compressed-images"></a>

## Subscribe to compressed images / 订阅压缩图像

选定型号、固件和设备实际支持的 profile 后，按发布路径选择订阅方式。普通彩色、深度和 IR 图像的压缩 transport 依赖 `enable_image_transport_plugins` 和匹配的已安装插件。通过 `rostopic list` 和 `rostopic type` 核对实际命名空间、消息类型和后缀，例如深度的 `depth/image_raw/compressedDepth`。用对应 transport 解码，记录原始消息 `format` 和实际解码的尺寸、类型与值域。深度插件输出用数值深度时仍需核对单位和同帧 CameraInfo。 [Pinned ROS 1 compressed guide](https://github.com/orbbec/OrbbecSDK_ROS1/blob/5ea6f0fcf29ae74a01a8bbf50d18f35d9694dc40/docs/en/source/camera_devices/4_application_guide/compressed_image.md)

固定 v2.10.6 对实际 MJPG 彩色流走直接发布，典型话题是 `/camera/color/image_raw/compressed`，类型为 `sensor_msgs/CompressedImage`，`format` 为 `jpeg`。用已确认支持 MJPG 的型号 launch 设置 `color_format:=MJPG`，先只连目标压缩消费者，检查 `rostopic info` 的连接、`rostopic hz` 的持续帧及一份实际 JPEG 解码后的分辨率和画面。另开 raw 图像、点云或其它需要像素的消费者可能触发主机解码；比较负载时保持所需消费者和其它设置一致。The direct MJPG color path sends JPEG bytes. A non-MJPG color or compressed depth test uses its respective plugin under the active namespace. [Pinned ROS 1 publisher](../../upstream/OrbbecSDK_ROS1/src/ros_setup.cpp#L3906-L3943) · [JPEG payload](../../upstream/OrbbecSDK_ROS1/src/ob_camera_node.cpp#L1988-L2024) · [Gemini 330 launch](../../upstream/OrbbecSDK_ROS1/launch/gemini_330_series.launch#L216-L218)

<a id="ros1-processing"></a>

## 对齐、内参与点云 / Alignment, intrinsics and point clouds

对齐后内参异常时，分别核对对齐前后流的尺寸、坐标系和 CameraInfo，读取成对样本。v2.9.3 记录修复 D2C 后彩色与深度内参不一致，v2.10.6 另记录畸变模型与参数不对应。Femto Bolt 在历史 ROS 1 v1.5.8 发布说明中有点云扭曲修复，适用判断看实际旧版及症状。 / Pair image and calibration messages for both alignment settings. Distinguish the D2C intrinsics correction in v2.9.3 from the distortion-model correction in v2.10.6. For the legacy Femto Bolt cloud issue, check the actual v1 wrapper and compare the exported geometry. [v2.9.3](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.9.3.md) · [v2.10.6](../../upstream/github-history/OrbbecSDK_ROS1/releases/v2.10.6.md) · [v1.5.8](../../upstream/github-history/OrbbecSDK_ROS1/releases/v1.5.8.md)

外部 CameraInfo 的读回要与实际发布的数据相配。#14 与合入的 #15 分别记录了旧分支声明了 CameraInfoManager 却未接入发布，以及后续按各流读取标定的改变。使用自定义标定时检查运行参数、实际标定文件、宽高与帧身份，再读回消息字段。 / For external calibration, verify the per-stream URL and the actual published CameraInfo. [#14](https://github.com/orbbec/OrbbecSDK_ROS1/issues/14) · [#15](https://github.com/orbbec/OrbbecSDK_ROS1/pull/15)
