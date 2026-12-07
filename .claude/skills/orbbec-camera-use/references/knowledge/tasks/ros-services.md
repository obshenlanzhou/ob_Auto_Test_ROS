# 查询 ROS 2 服务、字段与使用任务

先按源码目录查询，再以目标节点确认服务是否存在、类型是否匹配。源码注册、接口定义、设备实际暴露和调用结果是四种不同证据。这里复用统一检索入口，不需要安装另一个 Skill 或 MCP 服务。

Action可用`ros_action` / `ros_action_definition`分组精确查询，返回`action_definition_id`，其原始定义由两条`---`分隔Goal、Result、Feedback。当前AE/AWB测试的执行、取消和恢复条件见[Action指引](ae-awb-action.md)；不要将服务的单次响应语义套到Action终态。

## 查服务名与注册条件

从当前任务或[ROS 2 指引](../workflows/ros2.md)选择接口，也可分页列出 `ros_service` 目录。以下命令只读取本地资料：

```bash
python3 retrieval/run.py lookup-api --group ros_service --name get_action_config
python3 retrieval/run.py lookup-api --group ros_service --limit 20
```

独立安装后的同一入口在 `references/retrieval/run.py`。继续分页使用返回的 `next_offset`；按返回 ID 执行 `api-entry <ID>`，或使用 MCP `get_api_entry`。结果给出源文件/提交、注册代码、`name_kind`、外围函数、部分源码条件与任务导航。

- `literal` 是源码写明的名称；`~/send_action_command` 是私有相对名称，需要结合实际节点名和命名空间解析。裸 `send_action_command` 是它的精确查询别名，返回仍保留原名。
- `template` 表示名称由变量拼接，例如 `get_{stream_name}_exposure`。不要将花括号名称当作运行时服务名，也不从模板推断所有流都已启用。
- `unresolved` 表示无法静态确定表达式，不猜名称。源码中的外围 if/loop 只提供上下文，不等于完整可用条件；前面的 continue/return、属性权限和设备状态也可能影响服务创建。

固定驱动的 [set_laser_enable](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp#L1565-L1572) 控制投射器开关。要改能量或核对实际功率等级，先确认当前驱动提供相应接口，另见[投射器等级与硬件读回 / Laser power level readback](parameters.md#laser-level-readback)。

具体写入行为以回调实现和任务指南为准。同为 `std_srvs/srv/SetBool` 的激光控制与软触发服务具有不同语义，不能按请求类型推断作用。`get_action_config` 查询会修改 selector，相关边界见[Group Actions 指引](action-command.md)。

## 查请求、响应和嵌套消息

服务结果中的 `service_type` 是已解析的类型名，`service_definition_id` 指向本地 `.srv`；读取该 ID 可看到 `---` 前后的请求/响应字段、常量、数组长度及原注释。还可按完整类型名查询：

```bash
python3 retrieval/run.py lookup-api --group ros_service_definition --name orbbec_camera_msgs/srv/GetActionConfig
python3 retrieval/run.py lookup-api --group ros_message_definition --name orbbec_camera_msgs/msg/StreamProfile
```

`interface.interface_references` 链接嵌套消息。例如 `SetStreamProfile` 请求的 `profiles` 是 `StreamProfile[]`；需要再读其 `stream_name`、宽高、FPS 和格式字段。未找到或有歧义的类型保留为 `unresolved_interfaces`，不编造字段。定义存在也不证明本版节点创建了对应服务。

读取注册或接口正文时会核对该文件及直接关联的类型/别名源文件哈希，变化时拒绝继续提供旧关联结果。长定义按 `next_offset` 继续读取，不能把第一页当完整字段表。

本地同时保留 [SetBool](../../upstream/common_interfaces/std_srvs/srv/SetBool.srv)、[Empty](../../upstream/common_interfaces/std_srvs/srv/Empty.srv)、[CameraInfo](../../upstream/common_interfaces/sensor_msgs/msg/CameraInfo.msg)、[Image](../../upstream/common_interfaces/sensor_msgs/msg/Image.msg)、[Header](../../upstream/common_interfaces/std_msgs/msg/Header.msg)及其嵌套类型。它们来自官方 ROS 仓库的固定 Jazzy 分支提交，提交与原始许可分别保留；不能代替其他发行版或实际安装版本的接口检查。

<a id="调用前与结果检查"></a>

## 设置曝光或增益后读取实际值 / Verify exposure and gain after a ROS 2 service call

固定[驱动注册代码](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp)只给已启用的图像流注册对应曝光和增益服务。例如在相机节点实际的命名空间下确认 `get_color_exposure` 和 `set_color_exposure` 后，分别用读取、写入及再次读取的结果核对生效值，并从新帧检查效果。保留原来的手动值、自动状态及适用条件，以便恢复。

For an enabled image stream, inspect its actual service names and types. Record the starting auto/manual state and value, set a supported value, read it back and inspect fresh frames. If the task requests temporary changes, restore the original values and mode in the order appropriate for the device.

在允许使用目标 ROS 环境后，用 `ros2 service list -t` 找实际全名，`ros2 service type <全名>` 和 `ros2 interface show <类型>` 核对安装版本。按任务确定目标设备、请求、已有状态及恢复方式，再调用服务；此查询目录本身不执行 ROS 或访问相机。

分别保存服务请求/响应、错误与超时、设置读回和实际数据。改变 profile 或启停流后检查新帧、CameraInfo、TF与时间序列；SDK `.bag` 录制服务与 rosbag2 分开。返回 success、无字段的 Empty 响应或服务仍在线，都不能替代相应任务的结果验收。具体流程见[按命名空间核对服务类型和请求 / Resolve the service type and request](ros-advanced.md#service-type-and-namespace)、[服务工具](ros-tools.md)及目录返回的任务合同。

只读查询任务只调用相应读取服务，不为了检查服务链路擅自设置曝光或触发采集。配置任务按[参数指引](parameters.md)记录原值、目标值及最终状态；临时试调按约定恢复，客户要求保留的新设置不能被通用清理逻辑自动改回。需要恢复但恢复失败时仍为未完成，不能以已经报告错误计通过。
