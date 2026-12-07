# ROS 2型号、启动配置与参数生效

本页针对固定wrapper提交`ffba347cadc96d0457a91af59fc06cdf86052728`，关联`T-C03-003`及ROS数据消费任务。先按[安装与工作区](../ros2.md)确认实际包和版本，再读取对应launch；不要在另一个版本里猜参数名。

## 选择型号入口

固定[README型号表](../../upstream/OrbbecSDK_ROS2/README.MD)给出以下映射，固件差异见[型号对照](../product-compatibility.md)：

| 型号 | 入口 | 需要另核对的条件 |
| --- | --- | --- |
| Gemini 305、305g | [gemini_301_series.launch.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_301_series.launch.py) | 不套用330系列参数全集；该launch未声明330的accel/gyro开关 |
| Gemini 335/336、335L/336L等330系列 | [gemini_330_series.launch.py](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_330_series.launch.py) | 所需流、profile与固件 |
| Gemini 335Lg、338Lg | 同一330系列入口 | GMSL主机/载板/BSP/驱动；launch存在不代替[部署条件](gmsl.md) |
| Gemini 335Le、338Le | 同一330系列入口 | Ethernet发现、目标地址/接口与[网络条件](network-camera.md) |

使用实际安装包提供的`--show-args`检查入口及声明，例如`ros2 launch orbbec_camera gemini_330_series.launch.py --show-args`。它仅展示launch参数，不查询设备支持性。多机时用明确序列号或已核对的网络身份选机，不依赖默认第一台；`camera_name:=cam1`为不带前导斜线的名称，订阅完整话题则使用`/cam1/...`。

<a id="按客户要求选择流"></a>

## 选择并切换彩色、深度和 IR 流配置 / Configure color, depth and IR stream profiles

在型号对应的 ROS 2 launch 或其平面 YAML 中设置 `enable_color`、`enable_depth`；`color_*`、`depth_*`的width/height/fps/format 按设备支持的完整组合填写。用实际节点参数核对开流请求是否加载，再从订阅者核对图像尺寸、编码和接收率是否符合交付要求。明确提出输出要求时，配置后将请求与真实消息/帧配置逐项对照。切换配置时保留原配置和样本，以便恢复后核对新收到的消息。

To configure or switch ROS 2 stream profiles, enumerate the requested camera's available color, depth and IR sizes, formats and rates. Choose a supported stream combination in the model-specific launch file or its YAML. Check the effective node parameters and capture representative raw topic samples with their actual encoding, dimensions and rates. Preserve the working configuration for restart. If an invalid size or format is rejected or the driver falls back, retain the error or mismatch and verify that the restored configuration produces fresh frames.

301和330固定launch均默认启用彩色/深度，左右IR默认关闭；彩色/深度的宽/高/FPS默认0、format默认`ANY`，表示交由配置选择，不能当作客户指定分辨率已满足。固定[profile查询工具](../../upstream/OrbbecSDK_ROS2/orbbec_camera/tools/list_camera_profile.cpp)的入口为`ros2 run orbbec_camera list_camera_profile_mode_node -- --serial_number <SERIAL>`，参数是该工具的命令行参数，不是launch赋值。旧包先确认是否提供此可执行项；查询会访问设备，运行时与已有取流进程协调占用。可选`--device_preset`会先加载预设，不用于无配置变更的基础查询。

<a id="stream-launch-parameters"></a>

### 彩色、深度及红外流的启动参数 / ROS 2 launch parameters for color, depth and infrared stream profiles

Use the actual camera node's supported profiles for launch settings. Verify the effective parameters and then validate the subscriber's images against the output requirements.

下表列出所需流的参数、话题和设备条件。配置后将请求与真实消息/帧配置逐项对照。

| 目标 | 参数/数据入口 | 注意 |
| --- | --- | --- |
| 彩色、深度 / Color and depth | `enable_color`、`enable_depth`；`color_*`、`depth_*`的width/height/fps/format | 使用设备支持的完整组合，实际发布格式可能已转换，核对消息encoding |
| 双IR | `enable_left_ir`、`enable_right_ir`与各自profile参数 | 不把其他型号单IR的`enable_ir`套过来 |
| 单独IMU流（330入口） | `enable_accel`、`enable_gyro` | 两项默认关闭；采样率/量程及所需传感器支持性分别核对 |
| 合并IMU输出（330入口） | `enable_sync_output_accel_gyro=true` | 将两路IMU启用标志设为true并发布`gyro_accel/sample`，替代单独`gyro/sample`和`accel/sample`；仍需设备支持，不代表图像或多机曝光同步 |
| 深度点云 | `enable_point_cloud`，`depth/points` | 固定launch默认true；仍要求有效深度与消费者，不能由默认参数推导已有点云数据 |
| 彩色点云 | `enable_colored_point_cloud`，`depth_registered/points` | 默认false，RGB-D及对齐条件另核对；字段和单位见[消费者](ros2-consumer.md) |
| D2C | `depth_registration`、`align_mode` | 默认关闭对齐，align_mode默认SW；选择HW时先确认目标profile支持，保留原始/对齐几何差别 |

参数及话题依据两份launch和[发布实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)。只启用任务所需流；要求四图像/六流时不得以默认RGB-D代替，也不为简单RGB任务无条件打开全部流。

### 深度开流档位和发布编码 / Depth stream profile and published encoding

`depth_format` 参与当前设备的开流档位匹配。深度消息的 `sensor_msgs/msg/Image.encoding` 表示发布端交付的像素编码。固定 wrapper 对 `Y11`、`Y12`、`Y16` 等档位可发布 `16UC1` 数值深度。若任务要求 16 位深度图，用已枚举档位开流，按[实收图像](ros2-consumer.md#image与压缩消息)检查编码、尺寸、行步长和像素，并核对单位。档位匹配失败时用上文工具读取同一目标设备的列表，按[开流档位与实收格式](stream-configuration.md#stream-profile-vs-output-format)处理，再订阅验证新消息。 If the request specifies 16-bit depth images, choose a valid camera profile and verify the received Image encoding and payload. If it specifies the camera's exact capture format, match that format in the device's profile list. [档位匹配 / Profile matching](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L3675-L3696) · [图像编码 / Image encoding](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp#L4253-L4264)

## 三种配置入口不能混用

1. **launch参数**：`ros2 launch ... key:=value`，先由该launch声明和转换，再传给节点。
2. **本wrapper的`config_file_path`**：301/330的Python函数加载一份**顶层参数键值映射**，在已解析的launch参数上覆盖同名项；因此这里不是“命令行必定覆盖YAML”。
3. **ROS标准参数文件**：通过节点启动的`--ros-args --params-file`等入口使用，通常含节点名及`ros__parameters`层。`ros2 param dump`输出属于这种结构，不应原样当作上述wrapper的平面配置。

平面配置结构示意（实际值按目标任务选取；相机名称建议在launch命令中明确）：

```yaml
enable_color: true
enable_depth: true
enable_left_ir: false
enable_right_ir: false
depth_registration: false
```

序列号、路径等使用正确字符串类型并引用必要的引号；不要先写成数字再期待保留前导零。JSON设备配置还有独立优先级，见[SDK JSON与配置](advanced-configuration.md)，它不是第三种同义YAML格式。

两份固定launch的读取细节不同，必须保留：

- **330**：只合并已声明的键；未知键可能被忽略。路径直接交给文件读取，没有301的包内config目录回退；解析/打开错误会向上传递，非字典内容不满足合并函数的输入要求。
- **301**：除给定路径外还尝试包内`config/`目录；读取失败捕获异常后返回空字典，后续可能继续使用原参数。它会将字典键直接合入，而不是只保留launch已声明的键；这不意味着节点会接受或使用任意参数。
- **两者**：YAML覆盖的是传给节点的参数字典，ROS命名空间/组件名字仍使用launch的`camera_name`值。不要在YAML中单独修改`camera_name`而保持命令行不同值，否则设备参数、frame命名与ROS实体命名可能不一致。采用相同值或从平面文件中移除这项。

检查配置文件可读、结构和类型，保留加载错误。出现未知键或默认回退时不能只凭launch进程存在就认为配置已生效。

## 读取实际节点和修改配置

固定330入口在Foxy分支启动名为`ob_camera_node`的独立节点，在其他分支使用`camera_container`和名称来自`camera_name`的组件。不要把容器名、命名空间或服务前缀当成参数所属节点名；先用`ros2 node list`定位真实节点，再对它执行`ros2 param get`、`ros2 param dump`。容器与组件的退出/重启范围也要区分，不能为恢复一个相机停止共享容器里的其他任务。

参数转储描述当前ROS参数，不保证全部参数可动态修改。启动参数、动态参数与设备服务分别按[运行参数表](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/runtime_modifiable_parameters.md)和[服务指南](ros-services.md)选择。设置响应成功后还须检查真实profile、流和数据；仅在初始化读取的值需要通过所选启动流程重新创建目标实例，保存原配置并恢复客户要求。

最终交付启动命令/配置、实际加载包和节点身份，以及客户节点所需的完整数据链路。实际运行结果按任务独立记录，本页提供配置方法，不将源码存在或参数列表计作设备通过。
