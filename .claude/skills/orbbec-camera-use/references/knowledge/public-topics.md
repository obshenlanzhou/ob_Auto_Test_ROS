# 公开示例与教程导航

按问题检索本页，再读取命中的任务指南和固定来源。这里的147条是教程主题，不是独立相机功能的数量；语言、窗口和索引条目可能共用一项任务。

“有使用路径”表示已有指南和任务合同，设备支持性及实机效果仍须分别验证。参考型号、延期项和范围外项明确保留；完整产品/API/手册能力盘点尚未完成。机器记录见 [主题映射](../manifests/public-topic-map.json)。

## TI-001 quick_start: 默认配置取 RGB-D 帧（C++/C/Python 同主题）

状态：有使用路径；实机未验证。
任务：`T-C03-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)、[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/0.basic.quick_start/README.md)，第15行，提交`f5d59930ccb9`；[readme.md](../upstream/OrbbecSDK_v2/examples/c_examples/0.c_quick_start/readme.md)，第13行，提交`f5d59930ccb9`；[quick_start.py](../upstream/pyorbbecsdk/examples/quick_start.py)，第101行，提交`68cdfa181e09`。
默认profile以实际配置及收到帧为准。

## TI-002 enumerate: 设备/传感器/配置枚举（模型、传感器列表、profile）

状态：有使用路径；实机未验证。
任务：`T-C02-001`、`T-C03-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)、[stream-configuration](../knowledge/tasks/stream-configuration.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/0.basic.enumerate/README.md)，第13行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第87行，提交`68cdfa181e09`。

## TI-003 depth 流取帧与窗口显示

状态：有使用路径；实机未验证。
任务：`T-C04-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.depth/README.md)，第11行，提交`f5d59930ccb9`。

## TI-004 color 流取帧与窗口显示

状态：有使用路径；实机未验证。
任务：`T-C04-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.color/README.md)，第12行，提交`f5d59930ccb9`；[README.md](../upstream/OrbbecSDK_v2/examples/5.wrapper.opencv/imshow/README.md)，第3行，提交`f5d59930ccb9`。

## TI-005 infrared 流取帧与窗口显示（left/right）

状态：有使用路径；实机未验证。
任务：`T-C04-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.infrared/README.md)，第11行，提交`f5d59930ccb9`。

## TI-006 confidence 流（需与 depth 同时启用且分辨率/fps 一致）

状态：有使用路径；实机未验证。
任务：`T-C18-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.confidence/README.md)，第7行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第101行，提交`68cdfa181e09`。
Confidence同时启用depth并匹配分辨率/FPS，其值不是深度。

## TI-007 imu 流（accel/gyro）输出

状态：有使用路径；实机未验证。
任务：`T-C04-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)、[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.imu/README.md)，第14行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第58行，提交`68cdfa181e09`。

## TI-008 multi_streams：多路流与FrameSet聚合

状态：有使用路径；实机未验证。
任务：`T-C03-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)、[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.multi_streams/README.md)，第17行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第57行，提交`68cdfa181e09`。
聚合与配对不代表曝光同步；不采用固定SDK中未找到的枚举名。

## TI-009 decimation: 预设分辨率+抽降因子（Gemini 305 专用 API；其他设备 findProfile 按 origin/输出分辨率匹配）

状态：有使用路径；实机未验证。
任务：`T-C03-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.decimation/README.md)，第14行，提交`f5d59930ccb9`。
305与其他型号的硬件抽降接口不同；自动profile不能证明目标FPS。

## TI-010 callback: 在回调中自定义处理 depth/RGB/IR

状态：有使用路径；实机未验证。
任务：`T-C03-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)、[frame-lifetime](../knowledge/tasks/frame-lifetime.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/1.stream.callback/README.md)，第15行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第108行，提交`68cdfa181e09`。

## TI-011 device control: 读取并命令式 get/set 相机属性（激光、白平衡等）

状态：有使用路径；实机未验证。
任务：`T-C05-001`、`T-C05-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.control/README.md)，第15行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第89行，提交`68cdfa181e09`。

## TI-012 firmware_update: 读取 BIN 升级固件，callback 显示进度

状态：有使用路径；实机未验证。
任务：`T-C17-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[maintenance](../knowledge/tasks/maintenance.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.firmware_update/README.md)，第19行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第60行，提交`68cdfa181e09`。

## TI-013 optional_depth_presets_update: updateOptionalDepthPresets 写入预设 BIN

状态：有使用路径；实机未验证。
任务：`T-C17-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[maintenance](../knowledge/tasks/maintenance.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.optional_depth_presets_update/README.md)，第15行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第112行，提交`68cdfa181e09`。

## TI-014 forceip: 为网络设备配置新 IP

状态：有使用路径；实机未验证。
任务：`T-C18-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[network-camera](../knowledge/tasks/network-camera.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.forceip/README.md)，第15行，提交`f5d59930ccb9`；[net_camera.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/net_camera.md)，第51行，提交`1dc26fae8344`。
Force IP、DHCP及持久IP分别核对。

## TI-015 hot_plugin: 设备拔出回调与拔出后流处理

状态：有使用路径；实机未验证。
任务：`T-C12-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[usb-connection](../knowledge/troubleshooting/usb-connection.md)、[hotplug-recovery](../knowledge/tasks/hotplug-recovery.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.hot_plugin/README.md)，第19行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第88行，提交`68cdfa181e09`。

## TI-016 device_record: 录制视频流到 bag（GUI）

状态：有使用路径；实机未验证。
任务：`T-C08-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[record-replay](../knowledge/tasks/record-replay.md)、[sdk-playback-controls](../knowledge/tasks/sdk-playback-controls.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.record/README.md)，第12行，提交`f5d59930ccb9`。
图形录制与无界面录制共享数据/回放验收，窗口不是文件有效性证据。

## TI-017 device_record_nogui: 无界面命令行录制

状态：有使用路径；实机未验证。
任务：`T-C08-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[record-replay](../knowledge/tasks/record-replay.md)、[sdk-playback-controls](../knowledge/tasks/sdk-playback-controls.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.record.nogui/README.md)，第13行，提交`f5d59930ccb9`。

## TI-018 device_playback: 从录制包回放帧

状态：有使用路径；实机未验证。
任务：`T-C08-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[record-replay](../knowledge/tasks/record-replay.md)、[sdk-playback-controls](../knowledge/tasks/sdk-playback-controls.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/2.device.playback/README.md)，第12行，提交`f5d59930ccb9`。

## TI-019 sync_align：软件D2C/C2D及多流配对

状态：有使用路径；实机未验证。
任务：`T-C07-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)、[stream-configuration](../knowledge/tasks/stream-configuration.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.sync_align/README.md)，第19行，提交`f5d59930ccb9`。
硬件D2C不能推广为硬件C2D。

## TI-020 hw_d2c_align: 硬件 D2C，需 getD2CDepthProfileList 查支持 profile

状态：有使用路径；实机未验证。
任务：`T-C07-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.hw_d2c_align/README.md)，第11行，提交`f5d59930ccb9`。

## TI-021 post_processing: 后处理滤波链输出

状态：有使用路径；实机未验证。
任务：`T-C07-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.post_processing/README.md)，第15行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第97行，提交`68cdfa181e09`。

## TI-022 enhanced_depth_filter: EnhancedDepthFilter 处理对齐深度并显示原始/处理后对比（需许可证与模型文件）

状态：有使用路径；实机未验证。
任务：`T-C07-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.enhanced_depth_filter/README.md)，第25行，提交`f5d59930ccb9`；[enhanced_depth_filter.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/enhanced_depth_filter.md)，第13行，提交`1dc26fae8344`。
须准备匹配平台的依赖、合法授权及模型发行文件。

## TI-023 laser_interleave: 激光交替与SequenceId筛选；设备开关和帧筛选分别控制

状态：有使用路径；实机未验证。
任务：`T-C18-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)、[advanced-configuration](../knowledge/tasks/advanced-configuration.md)、[laser-interleave](../knowledge/tasks/laser-interleave.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.laser_interleave/README.md)，第3行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第110行，提交`68cdfa181e09`。

## TI-024 save_to_disk: 丢弃前若干帧后截图保存（含格式转换）

状态：有使用路径；实机未验证。
任务：`T-C08-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/4.misc.save_to_disk/README.md)，第15行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第81行，提交`68cdfa181e09`。

## TI-025 OpenCV wrapper：示例图像显示与工程集成

状态：参考资料；实机未验证。
任务：`T-C09-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/5.wrapper.opencv/README.md)，第5行，提交`f5d59930ccb9`。

## TI-026 point_cloud: 深度/RGBD 点云生成并保存 PLY

状态：有使用路径；实机未验证。
任务：`T-C07-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)、[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.point_cloud/README.md)，第11行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第56行，提交`68cdfa181e09`。

## TI-027 preset: 设置并读取预设值

状态：有使用路径；实机未验证。
任务：`T-C05-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.preset/README.md)，第11行，提交`f5d59930ccb9`。

## TI-028 coordinate_transform: 不同坐标系间变换

状态：有使用路径；实机未验证。
任务：`T-C06-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[calibration](../knowledge/tasks/calibration.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.coordinate_transform/README.md)，第13行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第109行，提交`68cdfa181e09`。

## TI-029 hdr: HDR 合并、开关 HDR 与交替原始帧显示

状态：有使用路径；实机未验证。
任务：`T-C05-005`、`T-C05-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[hdr](../knowledge/tasks/hdr.md)、[advanced-configuration](../knowledge/tasks/advanced-configuration.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.hdr/README.md)，第19行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第98行，提交`68cdfa181e09`。

## TI-030 multi_devices：按设备身份同时获取多机图像

状态：有使用路径；实机未验证。
任务：`T-C02-001`、`T-C03-002`、`T-C14-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)、[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices/README.md)，第83行，提交`f5d59930ccb9`。
SDK多机取流不归作仅网口的ROS部署任务。

## TI-031 multi_devices_sync: JSON 配置多机同步（PRIMARY/SECONDARY、软件触发）+ CSV 时间戳输出 + analyze_sync.py

状态：有使用路径；实机未验证。
任务：`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)、[stream-evidence](../knowledge/tasks/stream-evidence.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync/README.md)，第85、251、277行，提交`f5d59930ccb9`。
未配对帧已经采集，配对失败不等于丢帧。

## TI-032 multi_devices_sync_gmsltrigger: GMSL PWM 触发源与节点权限

状态：有使用路径；实机未验证。
任务：`T-C14-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)、[gmsl](../knowledge/tasks/gmsl.md)、[gmsl-synchronization](../knowledge/tasks/gmsl-synchronization.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.multi_devices_sync_gmsltrigger/README.md)，第48行，提交`f5d59930ccb9`。

## TI-033 common_usages: 拔插回调与拔出后流处理（与 hot_plugin 同主题）

状态：有使用路径；实机未验证。
任务：`T-C12-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[usb-connection](../knowledge/troubleshooting/usb-connection.md)、[hotplug-recovery](../knowledge/tasks/hotplug-recovery.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/3.advanced.common_usages/README.md)，第13行，提交`f5d59930ccb9`。

## TI-034 logger: API 与 OrbbecSDKConfig.xml 设置日志级别/输出路径/文件大小与轮转

状态：有使用路径；实机未验证。
任务：`T-C18-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/4.misc.logger/README.md)，第38行，提交`f5d59930ccb9`。
API/XML优先级、实际配置路径与轮转分别核对。

## TI-035 metadata: 逐帧元数据打印

状态：有使用路径；实机未验证。
任务：`T-C18-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)、[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/4.misc.metadata/README.md)，第15行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第90行，提交`68cdfa181e09`。

## TI-036 open3d: 生成点云并转换为 Open3D 显示；要求所有帧类型同现的 aggregate 模式

状态：有使用路径；实机未验证。
任务：`T-C07-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)、[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/5.wrapper.open3d/README.md)，第16行，提交`f5d59930ccb9`。
按FrameSet所需流配置聚合；可视化不代替点云读回。

## TI-037 CVWindow / imshow：SDK示例窗口辅助

状态：参考资料；实机未验证。
任务：`T-C09-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/5.wrapper.opencv/imshow/README.md)，第6行，提交`f5d59930ccb9`。
CVWindow为SDK示例辅助代码，不是OrbbecViewer产品。

## TI-038 pcl / pcl_color: PCL 点云可视化与彩色点云构建

状态：参考资料；实机未验证。
任务：`T-C07-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/5.wrapper.pcl/README.md)，第12行，提交`f5d59930ccb9`。

## TI-039 C API：最小取流、枚举与中心像素深度

状态：有使用路径；实机未验证。
任务：`T-C09-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)、[frame-lifetime](../knowledge/tasks/frame-lifetime.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/README.md)，第41行，提交`f5d59930ccb9`；[README.md](../upstream/OrbbecSDK_v2/examples/c_examples/2.c_depth/README.md)，第15行，提交`f5d59930ccb9`；[README.md](../upstream/OrbbecSDK_v2/examples/c_examples/1.c_enumerate/README.md)，第11行，提交`f5d59930ccb9`。
语言变体共享相机能力，但错误处理及生命周期分别实现。

## TI-040 LiDAR: quick_start/stream/device_control/record/playback（C 与 C++）

状态：具名范围外；实机未验证。
来源：[LiDAR_README.md](../upstream/OrbbecSDK_v2/examples/LiDAR_README.md)，第1行，提交`f5d59930ccb9`；[README.md](../upstream/pyorbbecsdk/examples/README.md)，第140行，提交`68cdfa181e09`；[lidar_device_control.py](../upstream/pyorbbecsdk/examples/lidar_examples/lidar_device_control.py)，第149行，提交`68cdfa181e09`；[lidar_playback.py](../upstream/pyorbbecsdk/examples/lidar_examples/lidar_playback.py)，第153行，提交`68cdfa181e09`；[lidar_quick_start.py](../upstream/pyorbbecsdk/examples/lidar_examples/lidar_quick_start.py)，第29行，提交`68cdfa181e09`；[lidar_record.py](../upstream/pyorbbecsdk/examples/lidar_examples/lidar_record.py)，第49行，提交`68cdfa181e09`；[lidar_stream.py](../upstream/pyorbbecsdk/examples/lidar_examples/lidar_stream.py)，第276行，提交`68cdfa181e09`。
LiDAR专用操作不属本阶段相机使用范围。

## TI-041 C++异常与C错误对象：错误字段及资源释放

状态：有使用路径；实机未验证。
任务：`T-C09-002`、`T-C09-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)、[developer-tools](../knowledge/tasks/developer-tools.md)、[frame-lifetime](../knowledge/tasks/frame-lifetime.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/examples/README.md)，第95行，提交`f5d59930ccb9`。

## TI-042 Python hello_camera：设备信息、默认流与预设

状态：有使用路径；实机未验证。
任务：`T-C02-001`、`T-C03-002`、`T-C05-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)、[stream-configuration](../knowledge/tasks/stream-configuration.md)、[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第52行，提交`68cdfa181e09`；[01_hello_camera.py](../upstream/pyorbbecsdk/examples/beginner/01_hello_camera.py)，第1行，提交`68cdfa181e09`。

## TI-043 beginner 02_depth_visualization: uint16→mm 转换

状态：有使用路径；实机未验证。
任务：`T-C04-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第53行，提交`68cdfa181e09`；[02_depth_visualization.py](../upstream/pyorbbecsdk/examples/beginner/02_depth_visualization.py)，第183行，提交`68cdfa181e09`。

## TI-044 beginner 03_color_and_depth_aligned: 软件 AlignFilter 或 --hw 硬件 D2C 对比

状态：有使用路径；实机未验证。
任务：`T-C07-001`、`T-C07-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第54行，提交`68cdfa181e09`；[03_color_and_depth_aligned.py](../upstream/pyorbbecsdk/examples/beginner/03_color_and_depth_aligned.py)，第106行，提交`68cdfa181e09`。

## TI-045 beginner 04_camera_calibration: 读 OBCameraParam（内参/畸变/外参 R|t）构建 OpenCV K

状态：有使用路径；实机未验证。
任务：`T-C06-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[calibration](../knowledge/tasks/calibration.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第55行，提交`68cdfa181e09`；[04_camera_calibration.py](../upstream/pyorbbecsdk/examples/beginner/04_camera_calibration.py)，第66行，提交`68cdfa181e09`。

## TI-046 beginner 05_point_cloud: PointCloudFilter+AlignFilter→PLY

状态：有使用路径；实机未验证。
任务：`T-C07-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第56行，提交`68cdfa181e09`；[05_point_cloud.py](../upstream/pyorbbecsdk/examples/beginner/05_point_cloud.py)，第380行，提交`68cdfa181e09`。

## TI-047 beginner 06_multi_streams: 异步回调全部流(color/depth/IR/IMU)

状态：有使用路径；实机未验证。
任务：`T-C03-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第57行，提交`68cdfa181e09`；[06_multi_streams.py](../upstream/pyorbbecsdk/examples/beginner/06_multi_streams.py)，第383行，提交`68cdfa181e09`。

## TI-048 beginner 07_imu: ACCEL+GYRO，timestamp/temperature/三轴值

状态：有使用路径；实机未验证。
任务：`T-C04-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第58行，提交`68cdfa181e09`；[07_imu.py](../upstream/pyorbbecsdk/examples/beginner/07_imu.py)，第47行，提交`68cdfa181e09`。

## TI-049 beginner 08_net_device: 网络相机解码 H.264/MJPG

状态：有使用路径；实机未验证。
任务：`T-C02-003`、`T-C04-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[network-camera](../knowledge/tasks/network-camera.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第59行，提交`68cdfa181e09`；[08_net_device.py](../upstream/pyorbbecsdk/examples/beginner/08_net_device.py)，第94行，提交`68cdfa181e09`。
检查实际网络profile格式与H.264/MJPG解码。

## TI-050 beginner 09_device_firmware_update: OTA 升级 .bin、进度回调

状态：有使用路径；实机未验证。
任务：`T-C17-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[maintenance](../knowledge/tasks/maintenance.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第60行，提交`68cdfa181e09`；[09_device_firmware_update.py](../upstream/pyorbbecsdk/examples/beginner/09_device_firmware_update.py)，第113行，提交`68cdfa181e09`。

## TI-051 beginner 10_logger: 日志级别与配置文件（LOG_CONFIGURATION.md）

状态：有使用路径；实机未验证。
任务：`T-C18-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[10_logger.py](../upstream/pyorbbecsdk/examples/beginner/10_logger.py)，第1行，提交`68cdfa181e09`；[LOG_CONFIGURATION.md](../upstream/pyorbbecsdk/examples/beginner/LOG_CONFIGURATION.md)，第9行，提交`68cdfa181e09`。
确认当前解释器安装位置及实际加载XML。

## TI-052 advanced 01_recorder: 录制全部流至 .bag，GUI/--no-gui，暂停/恢复

状态：有使用路径；实机未验证。
任务：`T-C08-001`、`T-C08-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[record-replay](../knowledge/tasks/record-replay.md)、[sdk-playback-controls](../knowledge/tasks/sdk-playback-controls.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第79行，提交`68cdfa181e09`；[01_recorder.py](../upstream/pyorbbecsdk/examples/advanced/01_recorder.py)，第526行，提交`68cdfa181e09`。

## TI-053 advanced 02_playback: 回放 .bag，自动循环

状态：有使用路径；实机未验证。
任务：`T-C08-001`、`T-C08-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[record-replay](../knowledge/tasks/record-replay.md)、[sdk-playback-controls](../knowledge/tasks/sdk-playback-controls.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第80行，提交`68cdfa181e09`；[02_playback.py](../upstream/pyorbbecsdk/examples/advanced/02_playback.py)，第633行，提交`68cdfa181e09`。
循环回放记录帧号、时间戳与循环边界。

## TI-054 advanced 03_save_image_to_disk: 固定帧数保存 PNG/16-bit PNG

状态：有使用路径；实机未验证。
任务：`T-C08-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第81行，提交`68cdfa181e09`；[03_save_image_to_disk.py](../upstream/pyorbbecsdk/examples/advanced/03_save_image_to_disk.py)，第80行，提交`68cdfa181e09`。

## TI-055 advanced 04_enumerate: 交互列出设备/传感器/全部 profile

状态：有使用路径；实机未验证。
任务：`T-C02-001`、`T-C03-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第87行，提交`68cdfa181e09`；[04_enumerate.py](../upstream/pyorbbecsdk/examples/advanced/04_enumerate.py)，第116行，提交`68cdfa181e09`。

## TI-056 advanced 05_hot_plug: 连接/断开回调

状态：有使用路径；实机未验证。
任务：`T-C12-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[usb-connection](../knowledge/troubleshooting/usb-connection.md)、[hotplug-recovery](../knowledge/tasks/hotplug-recovery.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第88行，提交`68cdfa181e09`；[05_hot_plug.py](../upstream/pyorbbecsdk/examples/advanced/05_hot_plug.py)，第64行，提交`68cdfa181e09`。

## TI-057 advanced 06_control: 筛选bool/int/float属性的交互式控制示例

状态：有使用路径；实机未验证。
任务：`T-C05-001`、`T-C05-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第89行，提交`68cdfa181e09`；[06_control.py](../upstream/pyorbbecsdk/examples/advanced/06_control.py)，第101行，提交`68cdfa181e09`。
示例过滤非标量和DENY项，布尔范围显示为固定文本；不是完整能力目录。实际使用逐项核对类型和本次READ/WRITE权限。

## TI-058 advanced 07_metadata: 逐帧 exposure/gain/timestamp/sensor temperature

状态：有使用路径；实机未验证。
任务：`T-C18-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第90行，提交`68cdfa181e09`；[07_metadata.py](../upstream/pyorbbecsdk/examples/advanced/07_metadata.py)，第24行，提交`68cdfa181e09`。

## TI-059 advanced 08_custom_filter_chain: Temporal+Spatial+HoleFilling+Threshold 链接按键调参

状态：有使用路径；实机未验证。
任务：`T-C07-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第96行，提交`68cdfa181e09`；[08_custom_filter_chain.py](../upstream/pyorbbecsdk/examples/advanced/08_custom_filter_chain.py)，第96行，提交`68cdfa181e09`。

## TI-060 advanced 09_post_processing: 完整后处理栈，raw vs filtered 对照

状态：有使用路径；实机未验证。
任务：`T-C07-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第97行，提交`68cdfa181e09`；[09_post_processing.py](../upstream/pyorbbecsdk/examples/advanced/09_post_processing.py)，第227行，提交`68cdfa181e09`。

## TI-061 advanced 10_hdr: HDRMergeFilter合并实际交替曝光帧，配置与处理分开

状态：有使用路径；实机未验证。
任务：`T-C05-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[hdr](../knowledge/tasks/hdr.md)、[advanced-configuration](../knowledge/tasks/advanced-configuration.md)、[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第98行，提交`68cdfa181e09`；[10_hdr.py](../upstream/pyorbbecsdk/examples/advanced/10_hdr.py)，第86行，提交`68cdfa181e09`。

## TI-062 advanced 11_preset: Gemini330具名预设选择与名称确认

状态：有使用路径；实机未验证。
任务：`T-C05-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第99行，提交`68cdfa181e09`；[11_preset.py](../upstream/pyorbbecsdk/examples/advanced/11_preset.py)，第60行，提交`68cdfa181e09`。
示例按设备列表选择预设并等待名称确认，没有启动图像流；名称确认不代替流中切换、数据效果或恢复验收。

## TI-063 Gemini 2系列深度工作模式切换（参考）

状态：参考资料；实机未验证。
任务：`T-C05-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第100行，提交`68cdfa181e09`；[depth_work_mode_switch.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/depth_work_mode_switch.md)，第1行，提交`1dc26fae8344`；[12_depth_work_mode.py](../upstream/pyorbbecsdk/examples/advanced/12_depth_work_mode.py)，第24行，提交`68cdfa181e09`。
Gemini 2系列专用参考，不外推到305/330。

## TI-064 advanced 13_confidence: 深度置信度图与阈值

状态：有使用路径；实机未验证。
任务：`T-C18-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第101行，提交`68cdfa181e09`；[13_confidence.py](../upstream/pyorbbecsdk/examples/advanced/13_confidence.py)，第28行，提交`68cdfa181e09`。

## TI-065 advanced 14_two_devices_sync: 双机硬件帧同步 via JSON

状态：有使用路径；实机未验证。
任务：`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第107行，提交`68cdfa181e09`；[14_two_devices_sync.py](../upstream/pyorbbecsdk/examples/advanced/14_two_devices_sync.py)，第189行，提交`68cdfa181e09`。

## TI-066 advanced 15_high_performance_pipeline: 异步回调+有界队列+FPS/延迟测量

状态：有使用路径；实机未验证。
任务：`T-C14-001`、`T-C03-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)、[stream-evidence](../knowledge/tasks/stream-evidence.md)、[frame-lifetime](../knowledge/tasks/frame-lifetime.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第108行，提交`68cdfa181e09`；[15_high_performance_pipeline.py](../upstream/pyorbbecsdk/examples/advanced/15_high_performance_pipeline.py)，第104行，提交`68cdfa181e09`。

## TI-067 advanced 16_coordinate_transform: 2D↔2D、2D↔3D、3D↔3D、3D↔2D

状态：有使用路径；实机未验证。
任务：`T-C06-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[calibration](../knowledge/tasks/calibration.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第109行，提交`68cdfa181e09`；[16_coordinate_transform.py](../upstream/pyorbbecsdk/examples/advanced/16_coordinate_transform.py)，第136行，提交`68cdfa181e09`。

## TI-068 advanced 17_laser_interleave: 激光交替与IR序列选择（干扰效果需验证）

状态：有使用路径；实机未验证。
任务：`T-C18-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[advanced-configuration](../knowledge/tasks/advanced-configuration.md)、[laser-interleave](../knowledge/tasks/laser-interleave.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第110行，提交`68cdfa181e09`；[17_laser_interleave.py](../upstream/pyorbbecsdk/examples/advanced/17_laser_interleave.py)，第255行，提交`68cdfa181e09`。

## TI-069 Python Force IP：临时网络地址调整

状态：有使用路径；实机未验证。
任务：`T-C18-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[network-camera](../knowledge/tasks/network-camera.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第111行，提交`68cdfa181e09`；[18_forceip.py](../upstream/pyorbbecsdk/examples/advanced/18_forceip.py)，第104行，提交`68cdfa181e09`。

## TI-070 advanced 19_device_optional_depth_presets_update: 写深度预设 profile

状态：有使用路径；实机未验证。
任务：`T-C17-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[maintenance](../knowledge/tasks/maintenance.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第112行，提交`68cdfa181e09`；[19_device_optional_depth_presets_update.py](../upstream/pyorbbecsdk/examples/advanced/19_device_optional_depth_presets_update.py)，第79行，提交`68cdfa181e09`。

## TI-071 applications/object_detection: YOLO 检测彩色流+深度叠加

状态：具名范围外；实机未验证。
来源：[README.md](../upstream/pyorbbecsdk/examples/applications/object_detection/README.md)，第1行，提交`68cdfa181e09`；[object_detection.py](../upstream/pyorbbecsdk/examples/applications/object_detection/object_detection.py)，第301行，提交`68cdfa181e09`。
目标检测算法应用为后续候选，相机采集路径仍覆盖。 README中的applications/object_detection.py路径与当前目录不符；实际脚本为applications/object_detection/object_detection.py。

## TI-072 applications/ruler: 彩色图两点+对齐深度反投影测距

状态：有使用路径；实机未验证。
任务：`T-C06-002`、`T-C07-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)、[calibration](../knowledge/tasks/calibration.md)、[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第129行，提交`68cdfa181e09`；[ruler.py](../upstream/pyorbbecsdk/examples/applications/ruler.py)，第175行，提交`68cdfa181e09`。

## TI-073 Python utils.py：格式转换与树外依赖交付

状态：参考资料；实机未验证。
任务：`T-C09-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)、[environment](../knowledge/tasks/environment.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第7行，提交`68cdfa181e09`；[utils.py](../upstream/pyorbbecsdk/examples/utils.py)，第132行，提交`68cdfa181e09`。
公开utils可随工程交付或按其接口实现；不能省略依赖，并非禁止使用公共辅助函数。

## TI-074 Prerequisites: udev 规则安装与 Windows 元数据注册脚本

状态：有使用路径；实机未验证。
任务：`T-C01-004`、`T-C01-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[environment](../knowledge/tasks/environment.md)、[platform-installation](../knowledge/tasks/platform-installation.md)。
来源：[README.md](../upstream/pyorbbecsdk/examples/README.md)，第28行，提交`68cdfa181e09`。

## TI-075 applications/object_detection/models/readme: 检测模型文件准备

状态：具名范围外；实机未验证。
来源：[readme.md](../upstream/pyorbbecsdk/examples/applications/object_detection/models/readme.md)，第5行，提交`68cdfa181e09`；[setup_model.py](../upstream/pyorbbecsdk/examples/applications/object_detection/setup_model.py)，第258行，提交`68cdfa181e09`。
检测模型下载属于目标检测应用依赖。

## TI-076 run_all_examples.py 批量运行

状态：参考资料；实机未验证。
来源：[run_all_examples.py](../upstream/pyorbbecsdk/examples/run_all_examples.py)，第28行，提交`68cdfa181e09`。

## TI-077 Multi-camera network: 多个网口相机同时启动

状态：有使用路径；实机未验证。
任务：`T-C18-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros2-consumer](../knowledge/tasks/ros2-consumer.md)。
来源：[multi_net_camera.launch.py](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_net_camera/multi_net_camera.launch.py)，第10行，提交`ffba347cadc9`。

## TI-078 Action Command: Gemini 335Le 组动作同步（GVCP），固件/SDK 版本前置

状态：有使用路径；实机未验证。
任务：`T-C18-007`、`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)。
来源：[README.md](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/action_command/README.md)，第5行，提交`ffba347cadc9`；[README.MD](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/README.MD)，第16行，提交`ffba347cadc9`。
本地README/launch/node/service与指南提供路径；外部Pages缺页单独记录。

## TI-079 GMSL 多机同步: /dev/camsync 归属与权限、实时 GMSL UID 选择相机

状态：有使用路径；实机未验证。
任务：`T-C14-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[gmsl](../knowledge/tasks/gmsl.md)、[gmsl-capture](../knowledge/tasks/gmsl-capture.md)、[gmsl-synchronization](../knowledge/tasks/gmsl-synchronization.md)。
来源：[README.md](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/gmsl_multi_camera_sync/README.md)，第5行，提交`ffba347cadc9`；[gmsl_camera.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/multi_camera/gmsl_camera.md)，第7行，提交`1dc26fae8344`。

## TI-080 Shared component container: 两机同容器（intra-process）

状态：本阶段延期；实机未验证。
指南：[ros-advanced](../knowledge/tasks/ros-advanced.md)。
来源：[README.md](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_shared_container/README.md)，第5行，提交`ffba347cadc9`；[efficient_intra_process_communication.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/performance/efficient_intra_process_communication.md)，第3行，提交`1dc26fae8344`。
共享容器示例保留；同进程传输/零拷贝专项延期。

## TI-081 AE/AWB lock test action: 颜色帧 metadata 收敛后手动锁定 AE/AWB

状态：有使用路径；实机未验证。
任务：`T-C05-008`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[advanced-configuration](../knowledge/tasks/advanced-configuration.md)。
来源：[README.md](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/ae_awb_lock/README.md)，第5行，提交`ffba347cadc9`。

## TI-082 Gemini 435Le：用户标定、设备状态和服务示例（参考）

状态：参考资料；实机未验证。
任务：`T-C17-004`、`T-C10-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[maintenance](../knowledge/tasks/maintenance.md)、[ros-advanced](../knowledge/tasks/ros-advanced.md)。
来源：[README.MD](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/Gemini_435Le_example_node/README.MD)，第34、74行，提交`ffba347cadc9`。
435Le用户区服务不等于工厂标定写入；不外推到305/335Le，完整数组解析及消费者另验。

## TI-083 Benchmark launch: gemini_330_series_benchmark / ob_benchmark_0/1

状态：参考资料；实机未验证。
任务：`T-C14-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)。
来源：[ob_benchmark_0.launch.py](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/benchmark/ob_benchmark_0.launch.py)，第54行，提交`ffba347cadc9`。

## TI-084 SyncFramesMain：图像配对、未配对及异常结果

状态：有使用路径；实机未验证。
任务：`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)、[multi-camera](../knowledge/tasks/multi-camera.md)。
来源：[README.md](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_synced_verification_tool/multicamera_sync/Python/README.md)，第1行，提交`ffba347cadc9`。
三个结果目录并不互斥；PID选择及完整设备/同步配置必须正确。

## TI-085 image_sync_example_node: 多相机同步取图与多 topic 时间戳统计

状态：有使用路径；实机未验证。
任务：`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)。
来源：[image_sync_example_node.cpp](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_time_sync/image_sync_example_node.cpp)，第1行，提交`ffba347cadc9`。
1至8条话题的时间戳配对，记录队列和容差。

## TI-086 ROS示例索引的外部官方Pages链接

状态：参考资料；实机未验证。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[README.MD](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/README.MD)，第11行，提交`ffba347cadc9`。
外部链接属于官方教程导航。

## TI-087 ROS示例用途与教程导航

状态：参考资料；实机未验证。
指南：[README](../knowledge/tasks/README.md)。
来源：[README.MD](../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/README.MD)，第11行，提交`ffba347cadc9`。

## TI-088 Quickstart: source → launch → RViz2 → topic/service 查看 → rosbag2 / SDK bag 录制

状态：有使用路径；实机未验证。
任务：`T-C01-003`、`T-C03-003`、`T-C11-001`、`T-C11-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[environment](../knowledge/tasks/environment.md)、[ros2-consumer](../knowledge/tasks/ros2-consumer.md)、[record-replay](../knowledge/tasks/record-replay.md)、[ros2](../knowledge/ros2.md)、[ros-launch-configuration](../knowledge/tasks/ros-launch-configuration.md)。
来源：[quickstart.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/3_quickstarts/quickstart.md)，第30、64行，提交`1dc26fae8344`。

## TI-089 OrbbecViewer: 连接、相机控制、设备信息与固件升级 GUI

状态：有使用路径；实机未验证。
任务：`T-C18-009`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[orbbecviewer.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/3_quickstarts/orbbecviewer.md)，第13行，提交`1dc26fae8344`。

## TI-090 Net camera: enumerate_net_device / net_device_ip / net_device_port 单机与多机

状态：有使用路径；实机未验证。
任务：`T-C02-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[network-camera](../knowledge/tasks/network-camera.md)。
来源：[net_camera.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/net_camera.md)，第7行，提交`1dc26fae8344`。

## TI-091 Force IP（ROS launch 参数，重启后失效需重设）

状态：有使用路径；实机未验证。
任务：`T-C18-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[network-camera](../knowledge/tasks/network-camera.md)。
来源：[net_camera.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/net_camera.md)，第51行，提交`1dc26fae8344`。

## TI-092 Launch parameters: 全部流/传感控制/同步/网络/时间/日志/IMU/深度滤波参数

状态：有使用路径；实机未验证。
任务：`T-C03-003`、`T-C10-002`、`T-C10-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)、[ros-advanced](../knowledge/tasks/ros-advanced.md)、[ros-launch-configuration](../knowledge/tasks/ros-launch-configuration.md)。
来源：[launch_parameters.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/launch_parameters.md)，第47、204行，提交`1dc26fae8344`。

## TI-093 ROS条件话题：图像、IMU、LRM辅助距离及状态

状态：有使用路径；实机未验证。
任务：`T-C10-001`、`T-C04-004`、`T-C07-004`、`T-C10-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros2-consumer](../knowledge/tasks/ros2-consumer.md)、[ros-tools](../knowledge/tasks/ros-tools.md)、[ros-launch-configuration](../knowledge/tasks/ros-launch-configuration.md)。
来源：[topics.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/topics.md)，第7、56行，提交`1dc26fae8344`。
LRM发布设置LDP开关；Int32毫米无header，轮询率不是新测量率。

## TI-094 Services: set_streams_enable 总启停、AWB、ldp、PTP 配置、风扇、flood、get_device_config、set_bag_recording、reboot_device、send_software_trigger、set_reset_timestamp、set_sync_io_voltage_level、set_filter（多滤波名称/参数）、disparity 服务、save_images/save_point_cloud、customer_data、set_ae_reference_stream、set_image_registration_mode

状态：有使用路径；实机未验证。
任务：`T-C10-003`、`T-C10-006`、`T-C18-007`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-advanced](../knowledge/tasks/ros-advanced.md)、[maintenance](../knowledge/tasks/maintenance.md)。
来源：[services.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/services.md)，第5、127、145行，提交`1dc26fae8344`。

## TI-095 Runtime modifiable parameters

状态：有使用路径；实机未验证。
任务：`T-C10-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)、[ros-advanced](../knowledge/tasks/ros-advanced.md)。
来源：[runtime_modifiable_parameters.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/runtime_modifiable_parameters.md)，第1行，提交`1dc26fae8344`。
参数权限表只应用于其明确列出的型号。

## TI-096 Compressed image: image_transport 压缩插件、MJPG 场景订阅 /image_raw/compressed

状态：有使用路径；实机未验证。
任务：`T-C10-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-advanced](../knowledge/tasks/ros-advanced.md)。
来源：[compressed_image.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/compressed_image.md)，第5、3行，提交`1dc26fae8344`。

## TI-097 Point cloud: enable_point_cloud/enable_colored_point_cloud 与 RViz2

状态：有使用路径；实机未验证。
任务：`T-C07-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros2-consumer](../knowledge/tasks/ros2-consumer.md)。
来源：[point_cloud.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/point_cloud.md)，第5、30行，提交`1dc26fae8344`。

## TI-098 Coordinate systems and TF: 发布机制 calcAndPublishStaticTransform、static/dynamic、RViz TF 树

状态：有使用路径；实机未验证。
任务：`T-C10-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros2-consumer](../knowledge/tasks/ros2-consumer.md)。
来源：[coordinate_and_tf.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/coordinate_and_tf.md)，第108行，提交`1dc26fae8344`。

## TI-099 Align depth to color: depth_registration、enable_d2c_viewer、运行时 set_image_registration_mode(OFF 等)

状态：有使用路径；实机未验证。
任务：`T-C07-004`、`T-C07-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)。
来源：[align_depth_color.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/align_depth_color.md)，第5、26行，提交`1dc26fae8344`。

## TI-100 Interleave AE（Gemini330，固件>=1.4.00）：interleave_ae_mode 为 laser 或 hdr、帧切换/跳过参数、hdr_index0/1 曝光/增益/IR 亮度/laser 控制

状态：有使用路径；实机未验证。
任务：`T-C05-006`、`T-C18-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[hdr](../knowledge/tasks/hdr.md)、[advanced-configuration](../knowledge/tasks/advanced-configuration.md)、[laser-interleave](../knowledge/tasks/laser-interleave.md)。
来源：[interleave_ae_mode.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/interleave_ae_mode.md)，第5、79行，提交`1dc26fae8344`。

## TI-101 Disparity search offset: disparity_range_mode(64/128/256)、offset(0-127)、帧间 offset 配置、最小深度对照表

状态：有使用路径；实机未验证。
任务：`T-C05-009`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[advanced-configuration](../knowledge/tasks/advanced-configuration.md)。
来源：[disparity_search_offset.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/disparity_search_offset.md)，第11行，提交`1dc26fae8344`。

## TI-102 Femto NFOV/WFOV深度与IR组合（参考）

状态：参考资料；实机未验证。
指南：[stream-configuration](../knowledge/tasks/stream-configuration.md)。
来源：[configuration_of_depth_NFOV_and_WFOV_modes.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/configuration_of_depth_NFOV_and_WFOV_modes.md)，第1行，提交`1dc26fae8344`。
Femto视野模式不是Gemini视差搜索范围。

## TI-103 Predefined presets（按型号预设用途：Default/Hand/High Accuracy/High Density/Medium Density/Custom；扩展预设）

状态：有使用路径；实机未验证。
任务：`T-C05-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[predefined_presets.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/predefined_presets.md)，第11、79行，提交`1dc26fae8344`。

## TI-104 Gemini 2/2L启动前深度工作模式（参考）

状态：参考资料；实机未验证。
任务：`T-C05-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)。
来源：[depth_work_mode_switch.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/depth_work_mode_switch.md)，第1行，提交`1dc26fae8344`。
Gemini 2/2L专用启动参数参考。

## TI-105 SDK JSON 配置导入/导出（gemini_330_series_sdk_json.launch.py、优先级、生效确认、export_config_json 服务）

状态：有使用路径；实机未验证。
任务：`T-C05-007`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[advanced-configuration](../knowledge/tasks/advanced-configuration.md)。
来源：[sdk_json_config.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/sdk_json_config.md)，第19、110行，提交`1dc26fae8344`。

## TI-106 FalsePositiveFilter（启动启用、状态检查、运行时启停、命名参数调优、重启后是否保留）

状态：有使用路径；实机未验证。
任务：`T-C07-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)、[advanced-configuration](../knowledge/tasks/advanced-configuration.md)。
来源：[false_positive_filter.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/false_positive_filter.md)，第65、148行，提交`1dc26fae8344`。
核对YAML/launch/JSON优先级及重启后的enabled和params。

## TI-107 EnhancedDepthFilter（Jetson ARM64、CUDA12、TensorRT10、LingBot 许可证、模型文件、输出 topic）

状态：有使用路径；实机未验证。
任务：`T-C07-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)、[maintenance](../knowledge/tasks/maintenance.md)。
来源：[enhanced_depth_filter.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/configuration/enhanced_depth_filter.md)，第5、102行，提交`1dc26fae8344`。
增强失败可能回退未增强深度，存在输出不表示增强成功。

## TI-108 Multi_camera synced：usb_port 查询、多机同步配置与启动

状态：有使用路径；实机未验证。
任务：`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)。
来源：[multi_camera_synced.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/multi_camera/multi_camera_synced.md)，第18行，提交`1dc26fae8344`。

## TI-109 多机同步参考launch、配置与时间戳验证

状态：有使用路径；实机未验证。
任务：`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)、[ros-tools](../knowledge/tasks/ros-tools.md)。
来源：[multi_camera_synced_verification_tool.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/multi_camera/multi_camera_synced_verification_tool.md)，第52、160行，提交`1dc26fae8344`。
primary最后启动；参考延时不是就绪证据，系统参数不自动全局套用。

## TI-110 多机无流与帧率不足的条件检查

状态：有使用路径；实机未验证。
任务：`T-C12-003`、`T-C14-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[multi-camera](../knowledge/tasks/multi-camera.md)、[ros-tools](../knowledge/tasks/ros-tools.md)。
来源：[multi_camera.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/multi_camera/multi_camera.md)，第64、86行，提交`1dc26fae8344`。
降低profile用于定位，不替代原性能合同。

## TI-111 GMSL camera：链接触发模式与使用限制

状态：有使用路径；实机未验证。
任务：`T-C14-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[gmsl](../knowledge/tasks/gmsl.md)、[multi-camera](../knowledge/tasks/multi-camera.md)、[gmsl-capture](../knowledge/tasks/gmsl-capture.md)、[gmsl-synchronization](../knowledge/tasks/gmsl-synchronization.md)。
来源：[gmsl_camera.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/multi_camera/gmsl_camera.md)，第31、55行，提交`1dc26fae8344`。

## TI-112 Efficient intra-process communication（零拷贝）

状态：本阶段延期；实机未验证。
指南：[ros-advanced](../knowledge/tasks/ros-advanced.md)。
来源：[efficient_intra_process_communication.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/performance/efficient_intra_process_communication.md)，第11行，提交`1dc26fae8344`。
零拷贝和Isaac ROS专项等待SDK支持条件完成。

## TI-113 Lower CPU usage：设置推荐与测试环境/结果

状态：有使用路径；实机未验证。
任务：`T-C14-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-advanced](../knowledge/tasks/ros-advanced.md)。
来源：[lower_cpu_usage.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/performance/lower_cpu_usage.md)，第7、66行，提交`1dc26fae8344`。

## TI-114 Fast DDS tuning：系统参数与 DDS 配置

状态：有使用路径；实机未验证。
任务：`T-C14-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-advanced](../knowledge/tasks/ros-advanced.md)。
来源：[fastdds_tuning.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/performance/fastdds_tuning.md)，第7、70行，提交`1dc26fae8344`。

## TI-115 ROS基准：订阅速率、服务响应及配置轮换

状态：有使用路径；实机未验证。
任务：`T-C14-001`、`T-C14-006`、`T-C10-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)。
来源：[benchmark_tools.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/benchmark_tools.md)，第5、160行，提交`1dc26fae8344`。
服务C++/Python参数不同；轮换程序按进程名发送SIGINT，不在共享环境直接运行。

## TI-116 ROS诊断：逐帧CSV、话题统计、延迟与资源

状态：有使用路径；实机未验证。
任务：`T-C12-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)、[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[diagnostic_tools.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/diagnostic_tools.md)，第5、67、98行，提交`1dc26fae8344`。
区分计数器连续性、时间间隔、接收/发布和订阅端统计。

## TI-117 Device query tools: list_devices_node、list_depth_work_mode_node、list_camera_profile_mode_node、list_ob_devices.sh、install_udev_rules.sh

状态：有使用路径；实机未验证。
任务：`T-C02-001`、`T-C03-001`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[capture](../knowledge/tasks/capture.md)、[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[device_query_tools.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/device_query_tools.md)，第5、33行，提交`1dc26fae8344`。

## TI-118 Network configuration tools: ip_config_tool（DHCP、持久 IP、Force IP）

状态：有使用路径；实机未验证。
任务：`T-C18-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[network-camera](../knowledge/tasks/network-camera.md)。
来源：[network_config_tools.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/network_config_tools.md)，第5、74行，提交`1dc26fae8344`。
修改IP后按身份重连并检查持久性。

## TI-119 Firmware update tool: firmware_update_tool（固件或预设文件）

状态：有使用路径；实机未验证。
任务：`T-C17-002`、`T-C17-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[maintenance](../knowledge/tasks/maintenance.md)。
来源：[firmware_update_tool.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/firmware_update_tool.md)，第1行，提交`1dc26fae8344`。

## TI-120 多机辅助：保存、时间戳配对、图像分组与TF

状态：有使用路径；实机未验证。
任务：`T-C14-002`、`T-C18-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)。
来源：[multi_camera_tools.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/multi_camera_tools.md)，第5、53行，提交`1dc26fae8344`。
保存工具和分析器输入不自动闭合；毫秒时间、数组序号及重复配对不能推导硬件精度。

## TI-121 Tool Index

状态：参考资料；实机未验证。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)。
来源：[tools.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/tools.md)，第10行，提交`1dc26fae8344`。

## TI-122 ROS FAQ：日志、设备绑定、启动间隔和软触发

状态：有使用路径；实机未验证。
任务：`T-C12-003`、`T-C02-002`、`T-C18-006`、`T-C14-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[ros-tools](../knowledge/tasks/ros-tools.md)、[multi-camera](../knowledge/tasks/multi-camera.md)、[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[FAQ.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/8_FAQ/FAQ.md)，第3、63、28行，提交`1dc26fae8344`。
FAQ周期公式为微秒，ROS参数为整数毫秒；聚合不产生曝光同步。

## TI-123 Installation（toctree: build_the_package / registration_script）

状态：有使用路径；实机未验证。
任务：`T-C01-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[environment](../knowledge/tasks/environment.md)、[ros2](../knowledge/ros2.md)。
来源：[installation.rst](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/installation.rst)，第1行，提交`1dc26fae8344`。

## TI-124 Build the package: 二进制安装与源码构建

状态：有使用路径；实机未验证。
任务：`T-C01-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[environment](../knowledge/tasks/environment.md)、[ros2](../knowledge/ros2.md)。
来源：[build_the_package.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/build_the_package.md)，第24、43行，提交`1dc26fae8344`。

## TI-125 Registration script (udev)

状态：有使用路径；实机未验证。
任务：`T-C01-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[environment](../knowledge/tasks/environment.md)。
来源：[registration_script.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/2_installation/registration_script.md)，第1行，提交`1dc26fae8344`。

## TI-126 Migration guide: main → v2-main 的 launch/参数/topic/service 差异

状态：参考资料；实机未验证。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[migration_guide.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/7_developer_guide/migration_guide.md)，第33行，提交`1dc26fae8344`。

## TI-127 Building a Debian Package

状态：具名范围外；实机未验证。
来源：[building_a_Debian_Package.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/7_developer_guide/building_a_Debian_Package.md)，第35行，提交`1dc26fae8344`。
SDK维护者的Debian发行包制作不作为客户相机任务。

## TI-128 Introduction: 支持硬件、URDF 模型、平台支持

状态：参考资料；实机未验证。
指南：[environment](../knowledge/tasks/environment.md)。
来源：[introduction.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/1_overview/introduction.md)，第188、312行，提交`1dc26fae8344`。

## TI-129 SDK overview: 术语、架构、编程模型

状态：参考资料；实机未验证。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[orbbecsdk_overview.md](../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/1_overview/orbbecsdk_overview.md)，第56、104行，提交`1dc26fae8344`。

## TI-130 SDK FAQ：多机无流、供电与usbfs缓冲

状态：有使用路径；实机未验证。
任务：`T-C14-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[FAQ.md](../upstream/OrbbecSDK_v2/docs/FAQ.md)，第3行，提交`f5d59930ccb9`。
先复用既有连接/数据证据；128MB只是文档示例，实际配置与持续数据分别核验。

## TI-131 SDK早期API变更表与当前声明差异

状态：参考资料；实机未验证。
任务：`T-C09-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[sdk-migration](../knowledge/tasks/sdk-migration.md)。
来源：[api_changes_at_v2.x.x.md](../upstream/OrbbecSDK_v2/docs/api/api_changes_at_v2.x.x.md)，第5行，提交`f5d59930ccb9`。
早期removed列表不是所有v2版本的最终接口清单；当前声明与兼容空实现另核对。

## TI-132 SDK贡献流程（维护参考）

状态：具名范围外；实机未验证。
来源：[contributing_to_orbbec_sdk.md](../upstream/OrbbecSDK_v2/docs/developer/contributing_to_orbbec_sdk.md)，第1行，提交`f5d59930ccb9`。
SDK仓库贡献/构建维护流程，不是交付给相机使用者的一项设备能力。

## TI-133 SDK源码构建与运行环境

状态：有使用路径；实机未验证。
任务：`T-C01-002`、`T-C01-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[environment](../knowledge/tasks/environment.md)、[platform-installation](../knowledge/tasks/platform-installation.md)。
来源：[building_orbbec_sdk.md](../upstream/OrbbecSDK_v2/docs/tutorial/building_orbbec_sdk.md)，第3行，提交`f5d59930ccb9`。
教程条件与实际工具链/包结构分开；编译和设备采集分别验收。

## TI-134 SDK发行包与树外CMake工程

状态：有使用路径；实机未验证。
任务：`T-C01-004`、`T-C09-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[environment](../knowledge/tasks/environment.md)、[cpp-python](../knowledge/cpp-python.md)、[platform-installation](../knowledge/tasks/platform-installation.md)。
来源：[installation_and_development_guide.md](../upstream/OrbbecSDK_v2/docs/tutorial/installation_and_development_guide.md)，第5行，提交`f5d59930ccb9`。
旧下载入口及setup.sh以实际发布版本/包内容核对，不猜目录。

## TI-135 SDK时间戳来源、主机时钟和global映射

状态：有使用路径；实机未验证。
任务：`T-C14-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[timestamp.md](../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md)，第7行，提交`f5d59930ccb9`。
区分设备/回退/接收时刻，global=0不可用于延迟，Linux RAW时钟与曝光参考点需匹配。

## TI-136 SDK/Viewer增强深度：环境、授权、模型和D2C

状态：有使用路径；实机未验证。
任务：`T-C07-006`、`T-C17-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[data-processing](../knowledge/tasks/data-processing.md)、[maintenance](../knowledge/tasks/maintenance.md)。
来源：[enhanced_depth_filter.md](../upstream/OrbbecSDK_v2/docs/tutorial/enhanced_depth_filter.md)，第9行，提交`f5d59930ccb9`。
JetPack6.2/TensorRT10.3是该SDK教程条件；发行物版本匹配，目标分辨率约束不等于设备profile列表。

## TI-137 按型号和处理阶段识别畸变

状态：有使用路径；实机未验证。
任务：`T-C06-001`、`T-C06-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[calibration](../knowledge/tasks/calibration.md)。
来源：[orbbec_camera_distortion.md](../upstream/OrbbecSDK_v2/docs/tutorial/orbbec_camera_distortion.md)，第1行，提交`f5d59930ccb9`。
原始流、D2C/C2D、点云各列独立；保存完整模型和k1-k6/p1/p2。

## TI-138 SDK型号参数表：37参数与10个型号列

状态：有使用路径；实机未验证。
任务：`T-C05-001`、`T-C05-002`、`T-C05-003`、`T-C05-009`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[parameters](../knowledge/tasks/parameters.md)、[advanced-configuration](../knowledge/tasks/advanced-configuration.md)。
来源：[orbbec_camera_params.html](../upstream/OrbbecSDK_v2/docs/tutorial/orbbec_camera_params.html)，第288行，提交`f5d59930ccb9`。
37参数逐行对应通用属性查询、成像控制、激光或像素方向/ROI任务。按型号保留文档值、单位和None；不推断当前设备范围，镜像/旋转/ROI还须核对处理后几何。

## TI-139 Viewer2.6.2相机使用入口与输出

状态：有使用路径；实机未验证。
任务：`T-C18-009`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[developer-tools](../knowledge/tasks/developer-tools.md)。
来源：[orbbecviewer.md](../upstream/OrbbecSDK_v2/docs/tutorial/orbbecviewer.md)，第20行，提交`f5d59930ccb9`。
原文以330为例；图形菜单、数据取流和独立文件读回分别验收，LiDAR章节不在相机范围。

## TI-140 Linux UVC后端与usbfs_memory_mb调优

状态：有使用路径；实机未验证。
任务：`T-C14-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[diagnostics-and-time](../knowledge/tasks/diagnostics-and-time.md)。
来源：[performance_tuning.md](../upstream/OrbbecSDK_v2/docs/tutorial/performance_tuning.md)，第3行，提交`f5d59930ccb9`。
sysfs运行时写入不通过重启自动持久化；实际后端/缓冲读回与质量性能对照分开。

## TI-141 SDK v1→v2应用迁移

状态：有使用路径；实机未验证。
任务：`T-C09-002`、`T-C08-001`、`T-C08-002`、`T-C08-004`、`T-C02-004`、`T-C01-004`、`T-C14-005`、`T-C17-002`、`T-C12-004`、`T-C06-001`、`T-C07-001`、`T-C05-005`、`T-C18-002`、`T-C17-003`、`T-C07-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[sdk-migration](../knowledge/tasks/sdk-migration.md)、[sdk-playback-controls](../knowledge/tasks/sdk-playback-controls.md)。
来源：[orbbecsdkv1_to_openorbbecsdkv2.md](../upstream/OrbbecSDK_v2/docs/tutorial/orbbecsdkv1_to_openorbbecsdkv2.md)，第59、138、210、254、268、280、326、341、375、391、428、439、453行，提交`f5d59930ccb9`。
按3.1–3.13逐项定位录制、回放、后端、扩展、时钟、维护、标定、对齐和滤波。迁移指南表格按功能转到原任务；不把C++接口直接套到wrapper，也不在共享目录混换库。

## TI-142 OpenNI→UVC协议与API迁移（旧型号参考）

状态：参考资料；实机未验证。
任务：`T-C09-002`、`T-C17-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[sdk-migration](../knowledge/tasks/sdk-migration.md)。
来源：[opennisdk_to_orbbecsdkv2.md](../upstream/OrbbecSDK_v2/docs/tutorial/opennisdk_to_orbbecsdkv2.md)，第3行，提交`f5d59930ccb9`。
只作原文所列旧型号参考；未来支持项未确认，不作为305/335协议升级路径或已验收映射。

## TI-143 Timestamp Tracker：全部设备、对时/曝光变化与CSV

状态：有使用路径；实机未验证。
任务：`T-C14-005`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[sdk-tools](../knowledge/tasks/sdk-tools.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/tools/timestamp_tracker/README.md)，第1行，提交`f5d59930ccb9`。
deviceOverrides不是设备白名单；停止不自动恢复AE/曝光/global；CSV时钟不可冒充monotonic。

## TI-144 SDK Benchmark：资源采样、自动profile与结果边界

状态：有使用路径；实机未验证。
任务：`T-C14-006`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[sdk-tools](../knowledge/tasks/sdk-tools.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/tools/benchmark/README.md)，第1行，提交`f5d59930ccb9`。
固定四组约5分钟配置，处理所有设备；进程CPU/RSS不等于真实FPS/深度/点云验收。

## TI-145 SDK批量固件更新：逐台状态与二次更新

状态：有使用路径；实机未验证。
任务：`T-C17-002`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[sdk-tools](../knowledge/tasks/sdk-tools.md)。
来源：[README.md](../upstream/OrbbecSDK_v2/tools/multi_devices_firmware_update/README.md)，第1行，提交`f5d59930ccb9`。
没有序列号筛选；退出0可伴随失败列表，需重启后逐台核对实际版本和负载。

## TI-146 Python UV wheel构建：同提交脚本、CMake/打包分工、平台/离线与清理条件

状态：有使用路径；实机未验证。
任务：`T-C01-001`、`T-C01-004`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[python-build](../knowledge/tasks/python-build.md)。
来源：[build-whl-uv.sh](../upstream/pyorbbecsdk/scripts/build_whl/build-whl-uv.sh)，第1行，提交`68cdfa181e09`；[build-whl-uv-macos.sh](../upstream/pyorbbecsdk/scripts/build_whl/build-whl-uv-macos.sh)，第1行，提交`68cdfa181e09`；[build-whl-uv.ps1](../upstream/pyorbbecsdk/scripts/build_whl/build-whl-uv.ps1)，第1行，提交`68cdfa181e09`；[pyproject.toml](../upstream/pyorbbecsdk/pyproject.toml)，第1行，提交`68cdfa181e09`。

## TI-147 G300 GMSL新载板适配：线路表、源/目标VC、CSI拓扑、编译部署与完整客户结果

状态：有使用路径；实机未验证。
任务：`T-C13-003`。用 `retrieval/run.py task <ID>` 读取合同。
指南：[gmsl-adaptation](../knowledge/tasks/gmsl-adaptation.md)、[gmsl](../knowledge/tasks/gmsl.md)、[gmsl-hardware](../knowledge/tasks/gmsl-hardware.md)、[gmsl-platforms](../knowledge/tasks/gmsl-platforms.md)。
来源：[Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md](../upstream/MIPI_Camera_Platform_Driver/doc/Orbbec_G300_Series_GMSL_Camera_Driver_Quick_Start_Guide.md)，第670行，提交`931a2d2414a0`。
固定Jetson/G300/MAX9296/MAX96712参考流程；客户新硬件的源码输入、补丁、编译部署与数据验收分别确认，不扩充已验证支持矩阵。
