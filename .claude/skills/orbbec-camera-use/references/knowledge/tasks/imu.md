# IMU采样、单位与消费

适用任务 `T-C04-003`。入口：[Python IMU示例](../../upstream/pyorbbecsdk/examples/beginner/07_imu.py)、[Frame.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)、[Python profile声明](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)。示例的“All”描述不能代替目标设备的sensor/profile查询。

<a id="保存-imu-原始数据与检查采样单位"></a>

## Python IMU 采样：加速度和角速度的单位 / Accelerometer and gyroscope sample units

Enumerate the target device’s accelerometer and gyroscope profiles separately and record the selected sample rate and range. In the pinned Python example, acceleration is reported in m/s² and angular velocity in rad/s; record each sensor’s values and timestamps independently. A shared FrameSet alone does not establish simultaneous physical sampling.

按设备身份打开，分别枚举ACCEL与GYRO sensor及其profile，选择各自采样率和量程，记录请求与实际值。IMU采样率可能包含小数，不用视频FPS整数替代；未支持某个sensor或组合时明确报缺项。示例的默认 `enable_accel_stream()` / `enable_gyro_stream()`不代表满足指定采样率。

## C++ 与 Python 的原始加速度、角速度及时间戳读回 / Read back accelerometer and gyroscope samples and timestamps in C++ and Python

从收到的AccelFrame/GyroFrame读取 `get_value()` 的x/y/z、`get_index()`、`get_timestamp_us()`、`get_temperature()`及实际profile。C++对应 `getValue()`、`getIndex()`、`getTimeStampUs()`、`getTemperature()`。允许聚合输出时仍逐项检查两种帧是否存在；同一个FrameSet不自动证明它们在物理上同时采样。

固定官方示例将加速度输出标为m/s²、角速度标为rad/s；温度接口注明摄氏度，代表该样本温度，不是环境温度。加速度不是“g”数值，角速度不是度/秒；依据传感器标定与目标坐标系变换方向，不把IMU轴直接当作彩色相机光学轴。[C++ accel fields and units](../../upstream/OrbbecSDK_v2/examples/1.stream.imu/imu.cpp#L70-L76) · [C++ gyro fields and units](../../upstream/OrbbecSDK_v2/examples/1.stream.imu/imu.cpp#L82-L88) · [Frame::getIndex](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp#L112-L118)

保存每sensor的独立计数、时间序列、向量、单位、量程/采样率、温度及设备/软件身份。按[时间指南](diagnostics-and-time.md)选择时间字段和换算单位，时间戳重置或回跳前后的 IMU 数据分段配对。示例每50帧打印一次，终端打印频率不是IMU输出采样率。[SDK 时间类型](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md#L11-L13) · [时钟回退与元数据](../../upstream/OrbbecSDK_v2/docs/tutorial/timestamp.md#L18-L19)

## 保存所选profile的标定

客户要求保存对应配置标定时，从实际选定的AccelStreamProfile和GyroStreamProfile分别调用 `getIntrinsic()`（Python `get_intrinsic()`），不能仅以量程、采样率或一组bias替代内参。字段依据匹配版本的[ObTypes.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/ObTypes.h)、[StreamProfile.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/StreamProfile.hpp)和上述Python声明核对；本快照字段为：

| C++字段 | Python字段 | 元素数 |
| --- | --- | --- |
| `noiseDensity`、`randomWalk`、`referenceTemp` | `noise_density`、`random_walk`、`reference_temp` | 各1 |
| `bias` | `bias` | 3 |
| `scaleMisalignment`、`tempSlope` | `scale_misalignment`、`temp_slope` | 各9 |
| `gravity`（仅加速度） | `gravity`（仅加速度） | 3 |

保存设备、sensor、profile、SDK版本及完整数值，再读回检查字段与元素数；数组不能使用可能截断的显示摘要。零值原样保留，不据此推断已校准；字段读取失败或版本未提供时明确列出，不用默认零补齐。传感器profile内参、[图像内外参](calibration.md)和SDK数据校正开关分别记录；取得参数不等于执行重标定，也不意味着应对已校正的数据再次应用它们。

## SDK data correction controls

加速度与角速度各有独立的SDK数据转换开关，见固定[Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)及[Python绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/properties.cpp)：

| 数据 | C++/Python属性名 | ID | Gemini 330 ROS launch参数 |
| --- | --- | --- | --- |
| Accel | `OB_PROP_SDK_ACCEL_FRAME_TRANSFORMED_BOOL` | 3009 | `enable_accel_data_correction` |
| Gyro | `OB_PROP_SDK_GYRO_FRAME_TRANSFORMED_BOOL` | 3010 | `enable_gyro_data_correction` |

头文件注释及固定[launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_330_series.launch.py)都写默认开启；当前设备状态仍须分别读回。按[属性流程](parameters.md)查询每项支持性及READ/WRITE权限，保存原值，按任务设置，再核对实际值；C++使用`getBoolProperty/setBoolProperty`，Python使用`get_bool_property/set_bool_property`。只有一个sensor存在或一个开关可用时，不能据此报告两路校正均已启用。

保存数据时同时记录这两个开关、实际profile与标定，避免将不同处理状态的样本混在同一组结果里。开关控制SDK数据处理，不是执行设备端重新标定；上述接口注释没有给出完整校正公式，也不能由`false`推断得到原始ADC计数或已经转换到彩色光学坐标系。单位、坐标系及是否还需应用bias以实际数据路径核对。

## ROS 2消费

For the pinned ROS 2 implementation, both combined and separate publication paths subtract the corresponding profile bias from the SDK vector. Check the actual path and correction state before applying any additional bias correction.

实际发布话题、frame_id、QoS及融合/分开发送方式按当前wrapper核对。固定[节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)在配置允许应用且属性可写时，将上述两个launch参数写入SDK；参数值本身不证明设置已生效，需核对支持性、写入日志和读回结果。

该实现的**合并发布和独立发布**路径都从对应stream profile取得IMU内参，并从SDK向量的每个分量减去相应`bias`后生成ROS消息。此减法没有以那两个校正开关为条件；将开关关闭不等于取得未经bias处理的ROS向量。记录SDK开关、发布路径及所用内参，消费端避免再次扣除同一偏置；比较SDK与ROS值时先对齐样本、处理步骤和坐标系。

一个 `sensor_msgs/Imu.header.stamp`不能保存两路原始采样时间。需要检查配对时另外记录ACCEL与GYRO的输入时间和配对策略；需要图像关联时保留时钟域、外参方向和最大允许时间差。加速度/角速度数据不等于已估计姿态，不生成没有算法依据的四元数。

## 产物检查与停止

独立读回CSV/消息，核对有限值、计数、各sensor实际采样率、时间推进和量程边界。静止时观察加速度模长及角速度偏置、转动时检查轴向变化，只作为单位与接线的合理性检查；精度、偏置、噪声及同步阈值按任务另定，不以全零数据或“有回调”通过。停止两路采样并收尾文件；重开后核对新样本及计数，不把旧缓存当新采样。

## Femto Mega 重启后 IMU 时间偏移 / IMU clock drift after restart

Femto Mega 只开加速度计时，即使能收到样本，IMU 包的时间戳也可能不前进。按该型号维护者的说明，同时启用加速度计和陀螺仪，即使应用只消费加速度。优先在起流前调用 `timerSyncWithHost()`。若在流已运行时校时，停止并重新启动该 IMU 流，让包时间戳刷新。分别读两路样本，检查时间戳是否递增，再测与主机的偏移及其随时间的变化。重启后仍可能有固定偏移。On Femto Mega, enable both accel and gyro, sync the device clock before starting, and measure each stream's timestamps across a restart. A fixed offset can remain; test for increasing drift separately. [维护者对启用顺序的说明](https://github.com/orbbec/OrbbecSDK_v2/issues/143) · [固定版本双流示例](../../upstream/OrbbecSDK_v2/examples/1.stream.imu/imu.cpp)
