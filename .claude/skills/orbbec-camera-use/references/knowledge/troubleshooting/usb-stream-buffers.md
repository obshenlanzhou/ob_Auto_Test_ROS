# USB 多机开流、URB、USBFS 缓存与丢帧 / Multi-camera USB streaming, URBs and buffers

记录实际相机、USB 路径、后端、各路 profile 和异常发生阶段。第一次打不开、等待硬触发、能开但帧少、取流稳定而落盘慢，各有不同的证据入口。把每路有效负载和速率与任务约定的窗口比较。

## 从 USB 传输到应用队列

| 层和可调量 | 影响 | 取证 |
| --- | --- | --- |
| USB 控制器、Hub、端口与实际速率 | 共享链路的带宽和周期调度。开到第 N 路失败或高负载掉帧时，核对是否共用上游控制器 | 保存 `lsusb -t` 和实际协商的 UVC profile。周期端点提交返回 `ENOSPC` 时查带宽与调度。SDK 的 RGB 输出字节量可用于估算应用压力，传输线上可能是 YUYV、MJPG 或其他格式。 [USB 错误码](https://docs.kernel.org/driver-api/usb/error-codes.html) |
| USBFS 内存上限 | `usbfs_memory_mb` 是 Linux USBFS 传输的总量上限。提交失败可能阻断开流，也可能重试后吐帧很少。增大上限允许更多分配 | LibUVC 路径读取 `/sys/module/usbcore/parameters/usbfs_memory_mb`，找 `USBDEVFS_SUBMITURB` 的实际返回值。`ENOMEM` 也可能来自其他分配失败，通过同一配置 A/B 确认是否与上限有关。 [USBFS 实现](https://github.com/torvalds/linux/blob/v7.0/drivers/usb/core/devio.c) · [SDK 性能教程](../../upstream/OrbbecSDK_v2/docs/tutorial/performance_tuning.md) |
| URB 大小、在途个数和补交 | URB 是异步传输请求。适量在途请求可覆盖完成到补交的间隙。更多在途缓冲消耗更多内存，持续积压会增加延迟 | 区分提交返回值与完成状态。等时传输还需检查每包状态和实际长度。把停止时主动取消的请求与运行中的错误分开。URB 大小、个数取自实际后端实现。 [URB 工作原理](https://docs.kernel.org/driver-api/usb/URB.html) · [完成状态](https://docs.kernel.org/driver-api/usb/error-codes.html) |
| UVC 组帧及 SDK Pipeline 队列 | 一帧可能跨多个 URB。组帧异常会产生无效数据或帧缺口，SDK 队列溢出与聚合策略也会改变应用实际收到的帧 | 记录首个 UVC/SDK 错误、相机帧索引、负载长度和聚合模式。版本支持 `PipelineFrameQueueSize` 时，先核对实际加载的 XML，再比较队列长度与到达延迟。 [SDK 配置](../../upstream/OrbbecSDK_v2/src/shared/environment/OrbbecSDKConfig.md) · [图像负载核对](sdk-stream-diagnostics.md#图像数据本身的核对) |
| 应用、wrapper、DDS 和磁盘队列 | 短时处理波动能靠队列吸收。消费者长期慢于生产时，队列终将按各层策略积压、丢弃或反压 | 比较 SDK 入口、发布/入队、消费/落盘的独立计数。记录队列高水位、溢出、处理时长和延迟。按同一 profile 对照是否运行编码、算法和落盘。 [流证据合同](../tasks/stream-evidence.md) · [ROS 2 消费](../tasks/ros2-consumer.md) |

提交跟踪用于定位开流或运行中的提交失败。查运行时丢帧，还可以用后端日志或 usbmon 对照目标 USB 总线、设备、端点和时间，核对完成状态。URB 计数和相机帧计数使用各自单位。单个端点的在途数据量可用请求数×每个请求的长度粗估，USBFS 总记账还取决于其他流和内核分配。 [Linux usbmon](https://docs.kernel.org/usb/usbmon.html) · [USBFS 计账](https://github.com/torvalds/linux/blob/v7.0/drivers/usb/core/devio.c)

## C++、Python 和 ROS 2 如何核对

| 入口 | 后端与队列 | 逐路证据 |
| --- | --- | --- |
| C++ SDK | Linux 在从 `ob::Context` 枚举和打开设备前，按实际组合调用 `setUvcBackendType(OB_UVC_BACKEND_TYPE_LIBUVC)` 或 `OB_UVC_BACKEND_TYPE_V4L2`。保存实际 SDK 库、XML 和后端。 [C++ Context](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Context.hpp) | 在回调或 `waitForFrameset` 处分别计数深度和彩色，记录负载、帧索引、时钟和聚合模式。按帧所有权规则及时释放缓冲。 [SDK 采集](../tasks/capture.md) |
| Python SDK | 使用项目实际的 `pyorbbecsdk2` 解释器和安装。固定绑定的 `Context.set_uvc_backend_type` 接受 `OBUvcBackendType.LIBUVC`、`V4L2`。在设备发现前设置，用目标解释器重新运行。 [Python 绑定](../../upstream/pyorbbecsdk/stubs/pyorbbecsdk.pyi) | 先用轻量逐路计数确认 SDK 交付，再加入 NumPy 转换、对齐、编码和写盘。对照消费端可能持有 SDK 帧缓冲的时间，保留真实写盘速率和溢出。 [Python 工程接入](../workflows/python.md) |
| ROS 2 wrapper | 固定 330 launch 提供 `uvc_backend:=libuvc` 或 `v4l2`，用实际安装版本和启动日志核对。USBFS 仍由 Linux 控制。`color_frame_queue_max_frames` 与 `get_color_queue_stats` 对应 wrapper 彩色处理队列，DDS QoS 深度用于发布/订阅。 [330 launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/gemini_330_series.launch.py) · [队列统计服务](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp) | 按相机命名空间检查实际帧负载、wrapper 溢出以及订阅和 rosbag 计数。结合 `frame_aggregate_mode`、`enable_frame_sync` 记录每路帧及配对。出现 DDS 共享内存错误时对照真实传输日志和实际配置。 [ROS 2 消费](../tasks/ros2-consumer.md) |

有该服务的 wrapper，可用 `ros2 service call /camera/get_color_queue_stats std_srvs/srv/SetBool '{data: false}'` 读取统计并保留计数。把 `/camera` 换成实际命名空间，核对返回的 `capacity_frames`、`max_queue_size`、`overflow_count` 与 `max_queue_wait_ms`。固定版本队列满时移除最早入队的彩色帧。三个入口选择后端与各自的帧队列，URB 的实际大小、数量与补交机制从生效的底层实现查证。 [服务实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp) · [彩色队列实现](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)

## 用同配置做对照

1. **先跑自由运行。** 保留目标型号、固件、后端、拓扑、profile、缓存原值及逐路首帧时间。第 N 台在自由运行就报错时先定位传输。处于硬触发等待的接收端要检查有效脉冲和实际帧窗口。 [硬触发接线与主机识别](../tasks/sync-hub.md#identify-primary-in-camera)
2. **查实际错误码。** 对自己的 LibUVC 进程，可用 `strace -f -yy -e trace=ioctl -e status=failed -o usb-ioctl.log -- <原采集命令>`。按目标 USB 节点关联提交失败。追踪会改变调度，保留无追踪基线，改前改后使用同一追踪方式。V4L2 路径优先查 `uvcvideo` 和 `VIDIOC_REQBUFS`、`VIDIOC_STREAMON`。
3. **一次改变一层。** 有 USBFS 分配证据且临时改动获准时，读原值和改后值，保持后端、连接和 profile 不变重跑，完成后恢复。若只是给队列加深，核对延迟是否已升高、溢出是否仅推迟。 [运行时调整与恢复](../tasks/diagnostics-and-time.md#linux-usb资源与后端对照)
4. **分开验收启动和稳态。** 报告开流结果、首帧、预热、逐流有效帧数/帧率、帧索引异常、负载读回和收尾。索引变化须结合 SDK 计数定义，通过下游统计定位最早出现差异的位置。 [独立流验收](../tasks/stream-evidence.md)

## 四机对照记录

Ubuntu 24.04，两台 Gemini 335、两台 335Lg，以 SuperSpeed USB 连接。C++ SDK 2.10.6 走 LibUVC，每台请求 640×480 RGB/Y16 @ 30 fps。16 MB 时一次在第 4 台开流报 `UVC_ERROR_NO_MEM`。同值的追踪试验记录 **8,942** 次 `USBDEVFS_SUBMITURB = ENOMEM`，程序退出为 0，6 秒窗口每路仅 **6–76** 帧。128 MB 的同配置追踪没有这类错误，每路 **178–190** 帧，保留了启动过渡。128 MB 是这次对照值，最低可用上限未测。

主从配置读回后，三台接收机先开流，唯一 `PRIMARY` 最后启动。128 MB 下先预热 4 秒，随后 15 秒八路各 **449–450** 张有效帧，原始样本读回通过，窗口内未见帧索引跳变。停流后恢复原同步配置与 16 MB 上限。实机缓存对照使用 C++，Python 和 ROS 2 的入口按对应源码核对。
