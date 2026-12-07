# AE/AWB 捕获与手动锁定测试 Action

固定[官方样例](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/ae_awb_lock/README.md)提供独立测试节点 `ae_awb_lock_test_node`。它会开启自动曝光/白平衡、等待状态、捕获参数，再关闭自动模式并写入手动值。运行前明确目标相机和最终希望保留的状态；这是会修改设备配置的测试。

源码依据：[Action 定义](../../upstream/OrbbecSDK_ROS2/orbbec_camera_msgs/action/RunAeAwbLockTest.action)、[节点实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/examples/ae_awb_lock/ae_awb_lock_test_node.cpp)、[构建/安装入口](../../upstream/OrbbecSDK_ROS2/orbbec_camera/CMakeLists.txt)。提交固定为 `ffba347cadc96d0457a91af59fc06cdf86052728`；声明和构建目标存在不代表当前安装包已包含可运行节点。

README链接的中英文完整Pages指南在2026-11-11核对时均返回HTTP 404。本页按已交付的固定源码整理，未将错误页面当作教程收录。

## 前提与目标选择

1. 先启动目标相机驱动，启用彩色流，记录型号/标识、固件、SDK/wrapper、实际 profile 和命名空间。Action 的 Goal 只有超时字段，目标设备由驱动及命名空间决定。
2. 核对相机命名空间下的服务：`get_color_ae_awb_status`、`get_color_awb_gain` / `set_color_awb_gain`、`get_color_exposure` / `set_color_exposure`、`get_color_gain` / `set_color_gain`、`get_white_balance` / `set_white_balance`、`set_color_auto_exposure`、`set_auto_white_balance`。用[服务查询](ros-services.md)核对本地定义，再确认实际 ROS 图和安装版本；不能从测试客户端创建了这些引用推断驱动一定提供它们。
3. 订阅并检查新的 `color/metadata` 消息及 JSON 中的 `exposure`、`gain`、`white_balance`。固定驱动按型号 PID 判断是否发布 metadata，且只有有订阅者时才发布；话题存在或旧消息非空不足以证明当前字段可用。不要猜不存在的 metadata 开关参数。
4. 记录原 AE/AWB 开关、手动参数及必要的预设/配置读回，确定结束后保留锁定还是恢复原配置。同一相机只由本次明确的配置控制方写入；节点内“只允许一个 Goal”不能防止另一个进程同时改参数。

## 先读接口，再运行样例

以下查询只读取本地资料：

```bash
python3 retrieval/run.py lookup-api --group ros_action --name run_ae_awb_lock_test
python3 retrieval/run.py lookup-api --group ros_action_definition --name orbbec_camera_msgs/action/RunAeAwbLockTest
```

安装包中的入口为 `references/retrieval/run.py`。按返回 ID 使用 `api-entry`，可继续读取注册代码、Goal/Result/Feedback 及任务导航。

在已具备目标 ROS 环境和设备操作条件后，先用 `ros2 pkg executables orbbec_camera`、`ros2 interface show orbbec_camera_msgs/action/RunAeAwbLockTest` 核对实际安装。样例运行方式如下；`/camera`须替换为目标驱动的命名空间，节点和发送端分别运行：

```bash
ros2 run orbbec_camera ae_awb_lock_test_node --ros-args -r __ns:=/camera
ros2 action send_goal /camera/run_ae_awb_lock_test \
  orbbec_camera_msgs/action/RunAeAwbLockTest \
  "{timeout_ms: 10000}" --feedback
```

| 部分 | 字段及含义 |
|---|---|
| Goal | `uint32 timeout_ms`：主流程的毫秒预算；0使用10000 ms默认值。恢复使用另一套预算 |
| Feedback | `phase`与原始`ae_awb_status`；实现用状态值1作为收敛条件 |
| Result | `success`、`message`，以及成对的`captured_*` / `actual_*`曝光、彩色增益、AWB三通道增益和色温 |

AWB通道值是服务定义中的原始Q8.8 `uint16`，按字段名传递；定义顺序为r、b、g，不按RGB位置重排。曝光、增益和色温也按相应版本的metadata及服务单位核对，不能只因字段名称相同就自行缩放。

## 反馈与成功结果的边界

主流程依次等待11个服务、开启自动模式、轮询收敛状态、捕获metadata与AWB值、关闭自动模式、写入参数、读取结果。全部服务就绪后才会发布`waiting_for_services`反馈；没有早期反馈不等于服务未启动。收敛轮询间隔为样例中的100 ms，不是图像稳定性的验收窗口。

需要单独检查的源码行为：

- metadata只保留最近一次缓存，采样时不检查它是否晚于当前Goal或收敛时刻；不同Goal之间也没有清空该缓存。验收须保留消息时间、接收顺序及新帧证据，不能据缓存非空断言本轮已取得稳定图像。
- 曝光、彩色增益、色温取自metadata，AWB增益另经服务读取，不能声称这些数值来自一次原子采样。
- AWB三通道写入前后不相等会抛错并中止；曝光、彩色增益、色温不相等时只打印警告，仍可能返回`success=true`。必须逐项比较Result及后续新帧，不把该布尔值当作全部参数严格一致的证明。
- 正常成功后保持手动模式和本轮写入值。若任务要求恢复原配置，需要执行自己记录的恢复步骤并读回；不能把成功后的锁定状态误认为已经恢复。

## 取消、超时与失败恢复

同一节点实例用活动标记拒绝并发Goal。取消回调返回ACCEPT，但执行线程只在检查点处理取消；服务等待和metadata等待可能先耗到剩余主流程期限，不能承诺即时停止。

实现先置`workflow_started`标记，再请求开启自动模式；从这时起的失败或取消，会分别尝试将自动曝光、自动白平衡设为true，每个调用有独立5 s预算。它不读取原开关，也不恢复原手动值。恢复失败只记录日志，Result没有“恢复已验证”字段。因此需要等待Action终态，并重新查询相机状态；客户端超时不能被当成设备已经停止或恢复。样例的请求超时分支只尝试清理客户端pending记录并抛错，没有服务端撤销操作，不能据此断言请求未生效。

对于已经取得accepted GoalHandle的rclpy客户端，可以请求取消并另取最终结果：

```python
cancel_future = goal_handle.cancel_goal_async()
result_future = goal_handle.get_result_async()
```

由客户端的Executor继续驱动Future，检查取消响应中的Goal ID，再等待最终状态及Result；不要从回调中改用同步等待方法。[核对的rclpy接口](https://github.com/ros2/rclpy/blob/521012e60ba21319ef29141f8f521a0e072fe652/rclpy/rclpy/action/client.py)说明两个异步方法分别等待取消响应和最终结果。

[核对的Jazzy CLI实现](https://github.com/ros2/ros2cli/blob/221ce584a937ac234ae6337cac71c22d42e8b692/ros2action/ros2action/verb/send_goal.py)在取得GoalHandle后，会对活动Goal的SIGINT发送取消请求；其`Goal canceled.`输出仍需与最终结果及配置核验结合。该版本`--timeout`是客户端等待的秒数，和Goal的`timeout_ms`不同；等待超时返回路径没有发送取消请求。其他ROS/CLI版本先核对实际行为，不把关闭终端当通用取消方法。这些标准API说明已在本指南给出操作要点，原链接用于版本核对。

## 验收产物

保存目标设备/版本、原配置、Goal及ID、完整反馈/Result、警告/错误、新鲜metadata和图像证据、最终状态及恢复读回。分别判断：请求是否接受、流程终态、参数是否符合约定、图像是否在约定窗口稳定、最终配置是否符合任务目标。未定义允许差异或稳定窗口时记录实测值，不用样例的success替代标准。源码审阅和字段查询不计为实机通过。

失败时未完成采集或读回的Result字段不作为已测值。实际自动开关通过目标版本可用的读回接口或metadata核对，结合后续图像判定；只记录客户端所发false值不能证明设备保持手动锁定。
