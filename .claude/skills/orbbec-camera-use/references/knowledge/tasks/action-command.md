# Ethernet Group Actions 配置与触发

<a id="action-request-review"></a>

## 从已有记录核对组触发请求与响应 / Review recorded group action requests and frame evidence

适用于固定[公开示例](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/action_command/README.md)描述的 Gemini 335Le：固件至少 1.8.24、SDK 至少 2.10.2。其他型号和版本需另查公开支持条件。以下路径依据包内固定源码；示例链接的中英文完整 Pages 教程在 2026-11-11 核对时均返回 HTTP 404，不能当成已经交付的正文。

保存完整请求、返回 `encoded_scheduled_time`、逐机配置读回、触发前后的帧号、时间戳域和真实图像。返回 `success` 只表示 SDK 发出命令；Action Command 没有设备 ACK。分别判定发送、每台设备取得约定数据、物理曝光同步；后者仍依赖预先定义的指标与独立测量，见[事件关联与未匹配记录](synchronization-measurement.md#association-statistics-and-decision)和[多机验收](multi-camera.md)。

For recorded requests, first check whether the model and software support Group Actions. A successful send has no device acknowledgement. Match observations to individual devices, retain missing or ambiguous matches, and distinguish camera frame evidence from an independent exposure measurement.

## 配置每台相机的 Action block

先固定目标设备、网络地址、流 profile 与本次唯一配置写入者，记录将改动的设备键、block 选择及组键/掩码。属性定义见 [Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)：

| 属性 | 用途 |
|---|---|
| `OB_PROP_ACTION_SIGNAL_COUNT_INT` | 设备支持的 Action block 数量 N |
| `OB_PROP_ACTION_DEVICE_KEY_INT` | 设备级键，所有 Action block 共用 |
| `OB_PROP_ACTION_SELECTOR_INT` | 后续组键/掩码读写所针对的 block，范围 0..N−1 |
| `OB_PROP_ACTION_GROUP_KEY_INT` / `OB_PROP_ACTION_GROUP_MASK_INT` | 当前所选 block 的组键/组掩码 |
| `OB_PROP_ACTION_SCHEDULED_COMMAND_QUEUE_SIZE_INT` | 设备可排队的定时命令数量，不是本次实际排队数量 |

Selector 是设备状态。选择 block、读取/写入 group key 和 group mask 必须串行，不与另一线程或进程交错。改变 device key 会影响该设备其他 block 的匹配，不能只按单个 block 处理其影响。每项先查实际属性支持性、权限和范围，再操作及读回。

ROS 路线使用实际相机命名空间下的 `get_action_config` / `set_action_config`，服务定义分别为 [GetActionConfig.srv](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/srv/GetActionConfig.srv)、[SetActionConfig.srv](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/srv/SetActionConfig.srv)。用 `ros2 service list -t`、`ros2 service type <服务全名>`、`ros2 interface show <实际类型>`确认，不假设所有设备都创建了这些服务。

[ros_service.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp)仅在所需属性权限满足时创建服务。`GetActionConfig` 输入为 `selector`，返回 block 数量、device/group key、group mask 和状态；它会先写 selector，再读取配置，且不会恢复原 selector，因此不是完全无副作用的查询。`SetActionConfig` 输入为 `device_key`、`selector`、`group_key`、`group_mask`；按这个顺序写入，异常时没有事务回滚，成功也没有自动读回。写后再按同一 selector 查询；失败时先核对已生效字段，再恢复记录的配置或针对实际差异处理，不能直接重复整批操作。

这两项 ROS 服务的键/掩码为 `uint32`，实现与 SDK 有符号整型属性之间做位表示转换。独立 Python/C++ 程序须核对自己的属性 API 类型和范围，不把发送接口的无符号参数范围直接当作属性设置函数的输入范围。

## 选择集成路径

- ROS 2：以[双机 launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/action_command/multi_action_command.launch.py)为基础逐机改真实地址、名称和 profile；设置 `sync_mode=group_actions`、`enable_ptp_config=true`。示例的两秒启动间隔只是定时安排，不证明相机准备完成。核对逐机实际同步模式、PTP 状态和已读回的 Action 配置后，调用发送节点的实际私有服务；默认节点名下为 `/action_command_node/send_action_command`。
- 独立 C++：[Context::sendActionCommand](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Context.hpp) 的参数依次为 `deviceKey, groupKey, groupMask, destIp, scheduledTime`。
- 独立 Python：固定[绑定实现](../../upstream/pyorbbecsdk/src/pyorbbecsdk/context.cpp)公开 `Context.send_action_command(device_key, group_key, group_mask, dest_ip, scheduled_time)`。默认目的地址为 `255.255.255.255`、时间为 0；实际任务应明确目标地址/网段与键值，不能直接用默认广播测试未知设备。

C++/Python 的发送接口接收编码后的绝对时间，没有 ROS 服务的 `delay_ms` 参数；不要把毫秒延迟直接填入 `scheduled_time`。设备进入 Group Actions 模式、流准备和时钟状态属于发送前提，发送函数不会替代这些配置。

独立程序先查询设备支持的同步模式位图，再读取完整同步配置，仅修改任务需要的字段，写入后重新读取。固定 Python [Device 绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/device.cpp)提供 `get_supported_multi_device_sync_mode_bitmap()`、`get_multi_device_sync_config()` 和 `set_multi_device_sync_config()`；[配置类型](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi)的字段为 `mode`，取值使用 `OBMultiDeviceSyncMode.GROUP_ACTIONS`，不能传 ROS 的字符串 `group_actions` 或用默认构造配置覆盖其他字段。C++ 对应 [Device.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Device.hpp)的 `getSupportedMultiDeviceSyncModeBitmap()`、`getMultiDeviceSyncConfig()` 和 `setMultiDeviceSyncConfig()`。Python [2.1.3 发布说明](../../upstream/pyorbbecsdk/docs/CHANGELOG.md)记录配套 SDK 2.10.6；核对实际加载组合，枚举存在不代表当前设备支持该模式，模式读回也不证明触发或时钟同步已通过。

## ROS 请求字段与时间编码

按[SendActionCommand.srv](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/srv/SendActionCommand.srv)填写完整请求。共同字段为 `device_key`、`group_key`、`group_mask`、`broadcast_ip`；三个键/掩码均为 `uint32`，目的地址字段名虽含 broadcast，也可以传明确的 IPv4 目的地址。空字符串在节点中变为全局广播地址。不要猜测设备键或把示例组键当通用值。

| `trigger_mode` | `delay_ms` | `scheduled_time` | 固定节点检查与含义 |
|---|---|---|---|
| 0：即时 | 0 | 0 | 编码时间为 0 |
| 1：相对延迟 | 正 `uint32` 毫秒 | 0 | 节点取主机 system_clock 毫秒，加延迟后编码；主机时间为负、溢出或秒数超出 32 位会失败 |
| 2：绝对 PTP 时间 | 0 | 正 `uint64` | 高 32 位为秒、低 32 位为纳秒；纳秒必须小于 1,000,000,000 |

编码为 `(seconds << 32) | nanoseconds`，不是普通微秒或 Unix 纳秒整数。使用整型运算，避免大整数经浮点中转丢失精度。可用下列纯算术检查理解布局；这不是可发送的当前时间：

```python
seconds, nanoseconds = 2, 250_000_000
encoded = (seconds << 32) | nanoseconds
assert encoded == 8_839_934_592
assert (encoded >> 32, encoded & 0xFFFFFFFF) == (2, 250_000_000)
```

相对延迟依据主机时钟，不会自动证明主机与设备 PTP 时间一致。先核对 epoch、时钟映射与实际同步状态，再选目标时间及网络/调度余量。节点检查字段格式，不验证目标时间一定在设备的未来、不查询设备队列余量，也不验证所有相机已准备好；PTP 开关为 true 不等于时钟已锁定。

## 结果、异常与恢复

从已保存的请求与帧确认执行结果时见[触发请求核查](#action-request-review)。

缺帧时依次检查目标设备/网段、键与 block、模式/profile/就绪状态、时钟与目标时间、队列及资源条件，保存实际错误。不因无 ACK 自动连续重发，不把重复帧或旧缓冲当新触发结果。结束后释放本任务流与发送节点，恢复已记录的改动并读回；未能读到的原状态不声明已经恢复。
