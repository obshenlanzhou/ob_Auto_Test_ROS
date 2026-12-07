# ROS 2 统计、延迟和多机辅助工具

这些工具用于已有相机节点的测量或数据整理。先记录 wrapper 提交、ROS 发行版、实际命名空间、话题类型、QoS、profile、时间域与测量窗口。源码固定在 `OrbbecSDK_ROS2@ffba347cadc96d0457a91af59fc06cdf86052728`；下载源码不表示已构建或实际运行。

## 入口与安装核对

[CMakeLists.txt](../../upstream/OrbbecSDK_ROS2/orbbec_camera/CMakeLists.txt)显式将 `common_benchmark_node.py`、`service_benchmark_node.py` 和 C++ `service_benchmark_node` 安装到 `lib/orbbec_camera`。C++ 与 Python 版本参数不同。先在目标安装环境执行 `ros2 pkg executables orbbec_camera`，核对实际提供的名字，再选下方路径。

`frame_latency_node`、`start_benchmark_node`、`multi_save_rgbir_node` 通过 `rclcpp_components_register_node(... EXECUTABLE ...)` 注册；本仓库未运行该 ROS 构建，不能从共享库的 `RUNTIME DESTINATION bin` 推断生成节点的实际安装位置。`topic_statistics_node` 仅在 `rclcpp < 33.2.0` 时构建，更新版本没有该工具属于源码条件，不应按缺包反复安装。

Python 脚本的 ROS 模块来自匹配的 ROS 环境；`common_benchmark_node.py` 另引用 `psutil`、`tabulate`，服务脚本引用 `yaml`、`tabulate`。当前资料包携带源码，外部依赖和已编译 ROS 软件仍须另行准备。

## 驱动内的逐话题状态

固定2.10.7驱动在相机类型下按1秒定时器发布相对话题`device_status`，消息为[DeviceStatus](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/msg/DeviceStatus.msg)，`streams`成员为[StreamStatus](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/msg/StreamStatus.msg)。先在目标命名空间核对实际话题、类型和QoS，再读取新的消息；驱动离线时也发布状态，因此话题存在或保留的一条旧消息不证明正在取流。入口与条件见[驱动实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node_driver.cpp)。

按[统计实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/include/orbbec_camera/stream_status.hpp)解释四个字段：`topic_name`是解析后的话题名；`has_subscribers`是查询时的订阅关系；`publish_rate_hz`是驱动记录次数除以steady-clock窗口秒数；`delay_ms_avg`是记录时system-clock与消息header时间戳之差的均值。每次驱动填充状态都会重置累计和窗口，不能当作进程启动以来的均值；窗口内没有记录时延迟字段为0，不能据此声称零延迟。时钟域不可比时保留原值但不解释为传输时延。

压缩话题的计数发生在[驱动发布路径](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)，没有证明插件实际完成编码或消费者收到并解码数据；仍按[压缩图像流程](ros-advanced.md#压缩图像)检查订阅端。当前实现只保留本节点实际发布的transport状态，禁用插件的条目可能不存在；缺项与有条目但无订阅、窗口计数为0分别记录，不补造为全零，也不将驱动状态与下方`topic_statistics_node`的消费统计混用。

## 订阅端吞吐、时间戳间隔和资源

[common_benchmark_node.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/common_benchmark_node.py)按接收计数统计当前/平均 FPS，定期写 CSV。以已经启动的 `camera` 命名空间为例：

```bash
ros2 run orbbec_camera common_benchmark_node.py \
  --run_time 60s --camera_names camera \
  --topics /camera/color/image_raw,/camera/depth/image_raw \
  --csv_file camera_monitor_log.csv --ideal_fps 30
```

将时长和 `ideal_fps` 改为本次合同；30 只是命令示例。未指定话题时自动发现范围主要是原始图像，压缩图像/点云应显式填写完整话题名。输出记录实际接收帧、窗口速率、CPU/内存、header 时间差和估计丢失值；零消息或类型/QoS不匹配必须单独报告，不能因生成CSV就判成功。

这里的丢失估计根据相邻 header 时间戳与目标/估算间隔计算，不能定位为 USB、设备端或 SDK 丢帧。延迟是接收时钟减 header 时间戳，跨主机或设备时钟没有可比关系时不解释为真实端到端延迟。需要逐帧证据时结合 [时间线检查](stream-evidence.md)及 [驱动诊断CSV说明](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/6_benchmark/diagnostic_tools.md)，分别保留 SDK 序号、硬件帧号、接收/发布阶段与时间域。

## 服务调用延迟和响应

对实际存在的读取服务，先查类型和字段，再运行对应版本。以下命令均要求相机节点已经运行：

```bash
ros2 service type /camera/get_depth_gain
ros2 interface show orbbec_camera_msgs/srv/GetInt32
ros2 run orbbec_camera service_benchmark_node --ros-args \
  -p service_name:=/camera/get_depth_gain \
  -p service_type:=orbbec_camera_msgs/srv/GetInt32 -p count:=10
```

[C++实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/service_benchmark_node.cpp)使用 ROS 参数；[Python实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/service_benchmark_node.py)使用 `--service /camera/get_depth_gain --count 10`。不能将 Python 参数传给 C++ 可执行程序。

多服务测试读取的 [default_service.yaml](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/default_service.yaml)含白平衡、曝光、ROI、翻转和触发等写操作。按任务选取明确允许的服务、请求和次数，保留修改前值及恢复步骤；不直接把整份默认YAML用作只读检查。记录请求、响应、超时和耗时，设置类服务还要独立读回及检查真实帧。

尤其是 [sendSoftwareTriggerCallback](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp)：`data=false` 不调用 `triggerCapture()`，仍会返回 `success=true`。实际触发任务需要正确的设备模式、`data=true` 和新增帧证据。响应成功率不能当作触发成功率。

## 延迟、统计与资源辅助

| 需求 | 本地入口 | 输出与适用条件 |
|---|---|---|
| 话题年龄与周期 | [topic_statistics.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/tools/topic_statistics.cpp) | `topic_statistics_node --ros-args -p image_topic:=/camera/color/image_raw -p statistics_topic:=/statistics`，当前目录写 `statistics.csv`；受上述 rclcpp 版本条件限制 |
| header 到接收端的时间差 | [frame_latency.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/tools/frame_latency.cpp) | `frame_latency_node --ros-args -p topic_name:=/camera/color/image_raw -p topic_type:=image`，类型还包括 points/imu/metadata/camera_info/rgbd/imu_info/tf；核对实际QoS和时钟可比性 |
| 绘制已有统计 | [plot_stat.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/plot_stat.py) | 从含 `statistics.csv` 的目录运行脚本，检查真实列与图表；这是离线绘图 |
| 点云订阅连通性 | [receive_pc.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/receive_pc.py) | 固定订阅 `/camera/depth/points`；收到消息不等于点坐标、单位、颜色或几何正确 |
| 进程资源观察 | [monitor_fd.sh](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/monitor_fd.sh) | 按 `component_container` 匹配多个PID，输出 `lsof` 行数（含表头和非数字FD条目），不能直接叫精确打开FD数；核实目标归属，精确FD计数可读取该PID的 `/proc/<PID>/fd` |

这些命令名在确认安装后以 `ros2 run orbbec_camera <节点名>` 调用；Python/绘图脚本按其源码路径启动。未实际订阅、未生成有效统计或未检查文件内容时保留未验证状态。

## 自动配置轮换基准的限制

[ob_benchmark.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/tools/ob_benchmark.cpp)硬编码 `/opt/ros/humble/bin/ros2`，从工作目录下 `install/orbbec_camera/share/orbbec_camera/config/tools/startbenchmark/start_benchmark_params.json` 读取配置，并循环启动 `ob_benchmark_N.launch.py`。当前 [配置](../../upstream/OrbbecSDK_ROS2/orbbec_camera/config/tools/startbenchmark/start_benchmark_params.json)为 `switch_cycle=60`、`test_cycle=1`、`skip_number=30`；教程中的其他数值不能写成这一提交的默认值。每份 CSV 必须关联对应 launch 和实际配置。

该程序在配置切换和析构时对按 `process_name` 文本匹配的所有进程发送 SIGINT，默认是 `component_conta`，可能包含其他相机任务。在共享环境中不要直接启动此轮换程序；使用已明确归属的单个 launch 与订阅统计，或先将进程管理改为只跟踪自己创建的PID并单独验证。不能把它作为无副作用的观测工具。

[start_benchmark.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/tools/start_benchmark.cpp)是配置驱动的多话题订阅者，本身不证明物理相机已启动或有有效数据。实际性能仍按 [吞吐合同](multi-camera.md)和逐流负载验收。

## 多机保存与离线配对

[multi_save_rgbir.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/tools/multi_save_rgbir.cpp)读取 [配置文件](../../upstream/OrbbecSDK_ROS2/orbbec_camera/config/tools/multisavergbir/multi_save_rgbir_params.json)，先设置实际相机名称、端口、时间域及 `stream_names`，再启动已有相机节点和保存节点。它按RGB/IR流接收数据；不要从名字推导为深度保存器。

此版本从工作目录下 `install/orbbec_camera/share/orbbec_camera/config/tools/multisavergbir/multi_save_rgbir_params.json` 读配置；确认修改的是实际加载文件，不能只改未重新安装的源码副本。构造时还通过 SDK 查询设备身份，不属于纯离线分析脚本。

```bash
ros2 run orbbec_camera multi_save_rgbir_node
# 在另一终端，确认实际服务名称及类型后，保存每条目标流10帧：
ros2 service call /start_capture orbbec_camera_msgs/srv/SetInt32 "{data: 10}"
```

显式选择流时，每条流都收到目标数量才算完成；空列表表示启动后自动发现稳定可用流，不能用其结果证明预先要求的全部流存在。检查 `multicamera_sync/output/` 下实际数据、设备信息、文件数、尺寸及时间戳。接收数量、有效文件数量、图像内容和配对误差分别记录。

`start_capture` 的 `success=true` 只表示开始接收。实际写入为 `TotalModeFrames/SN<序列号>_Index<序号>/*.jpg`；它不提供无损原始深度/IR数据保证。配置的 `time_domain` 仅控制文件名后缀，真正时间值取自图像 header 并截断到毫秒，必须另行确认相机发布节点的时间域。文件名 `_fN` 是本次保存的数组序号，不是硬件帧号；`_s` 接收时间的毫秒部分未补齐三位，不能将拼接数字直接当作连续毫秒时间线。需要更高精度或丢帧计数时使用逐帧CSV/原消息中的真实时间和计数器。

该保存节点自身没有生成 `DevicesInfo.txt` 的路径；下述分析器需要包含该文件和同步配置的完整采集目录。不能因两者都使用 `TotalModeFrames` 就假设可以直接串联；缺失输入应从真实设备与采集配置补齐并校验，不能虚构PID或同步配置。

[image_sync_example_node.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_time_sync/image_sync_example_node.cpp)支持1至8条图像话题；用 `sync_topics` 明确目标，保存队列长度和 `sync_tolerance_ms`。它显示的是时间戳配对结果，不是曝光同步测量。

[SyncFramesMain.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_synced_verification_tool/multicamera_sync/Python/SyncFramesMain.py)从相对 `../output` 读取数据，根据 `DevicesInfo.txt` 的PID选择模块。当前源码有 `pid.lower() == "0x0A13"` 大小写不一致分支；该PID会落入通用模块分支，须记录选择错误，不能静默按别的型号分析。Gemini330 [配对模块](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/multi_camera_synced_verification_tool/multicamera_sync/Python/script/config_frameMatch_g330.py)生成 `matchFrames`、`notMatchFrames` 和 `abnormal` 三个目录；异常配对也复制进匹配目录，三者不能当作互斥集合相加。保存所选模块、阈值、输入数量、匹配/未匹配及异常集合关系。

[group_image.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/group_image.py)需修改默认输入目录、参考设备和时间域，输出脚本目录下的 `grouped_images`。它为每个参考帧选择最近图像，同一图像可能被重复使用，不能据其目录数量宣称严格一对一配对或零丢失。使用 [独立时间线检查](stream-evidence.md)复核一对一关系。[static_transforms_publisher.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/scripts/static_transforms_publisher.py)中的矩阵和 frame 名称是特定示例；只有替换为有标定证据的真实变换后才用于本项目，另见 [空间标定](spatial-alignment.md)。
