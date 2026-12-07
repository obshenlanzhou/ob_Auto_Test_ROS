# ROS 2 传输、配置和系统调优

基础消费见 [ros2-consumer](ros2-consumer.md)。优先从实际运行节点查询服务类型、参数描述与话题类型，不用不同 wrapper 版本的接口名替代当前版本。

具体的订阅统计、服务基准、延迟、图表和多机保存工具见 [工具入口与结果解释](ros-tools.md)，其中列出当前版本的安装条件、参数及输出边界。

<a id="压缩图像"></a>

## 订阅并解码压缩图像和深度 / Decode compressed images and compressedDepth

Use the transport and decoder identified by the message format. Check the decoded dimensions, pixel type, and depth units in the receiving node. For compressedDepth, the transport header is part of the payload.

参照 [压缩图像说明](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/compressed_image.md)选择对应 image_transport 插件并确认发布/订阅双方安装。`sensor_msgs/Image` 的数据长度按 `height × step` 核对；`CompressedImage` 是压缩码流，必须按声明格式实际解码，不能用同一尺寸公式检查其 data 字节数。`compressedDepth` 还涉及插件头与深度编码/单位，不等同于普通 PNG 深度文件。

验收保存原话题类型/format、压缩字节数、解码后的尺寸/dtype/单位、有效深度与订阅端真实输出；编码、解码成功与几何一致分别记录。

固定[2.10.7发布说明](../../upstream/OrbbecSDK_ROS2/orbbec_camera/CHANGELOG.rst)记录了压缩深度必须先有raw订阅才发布、深度`/compressed`数据为空，以及MJPG绕过其它插件的问题修复。当前[发布路径](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ob_camera_node.cpp)检查image_transport订阅；不要把额外开启raw消费者作为所有版本的必要步骤。遇到只有加raw订阅才出压缩数据的情况，先记录实际加载版本及插件配置，再核对该修复，不能与`depth/image_unaligned`的独立订阅条件混为一谈。驱动的逐话题速率与延迟读法见[状态统计](ros-tools.md#驱动内的逐话题状态)。

<a id="具名服务与动态配置"></a>
<a id="service-type-and-namespace"></a>

## 按命名空间和类型调用相机服务 / Resolve a camera service and inspect its request and response

Resolve the service under the active camera namespace with `ros2 service list -t`. Inspect its installed type and fields before building a request, then read the setting or check the output in the original node.

本地精确查询和请求/响应字段关联见[服务查询指南](ros-services.md)，可从源码注册名定位`.srv`及嵌套消息；动态名称和条件注册仍需实际节点确认。

[服务目录](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/4_application_guide/services.md)覆盖流总启停、stream profile、AWB、PTP、滤波器、设备状态及数据保存。先 `ros2 service type` 和 `ros2 interface show` 检查请求/响应字段，再对目标命名空间调用。不同型号可能不暴露某项服务；不向同名但不同类型接口发送猜测参数。

2.10.6 起红外补光服务由 `set_floor_enable` 更名为 `set_flood_enable`（[CHANGELOG.rst](../../upstream/OrbbecSDK_ROS2/orbbec_camera/CHANGELOG.rst)），下游客户端须改调新名，不能继续依赖旧名。固定源码 [ros_service.cpp](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/ros_service.cpp)仅在设备支持`OB_PROP_FLOOD_BOOL`写权限时注册该服务，实际名为 `set_flood_enable`，类型为标准 `std_srvs/srv/SetBool`（请求`data`，响应`success`/`message`），回调直接 `setBoolProperty(OB_PROP_FLOOD_BOOL, data)`（[Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h)定义该属性为IR flood switch）。成功后只置`success=true`，内部没有再读属性，因此响应成功只是设置调用未抛异常，不是读回证据；需要读回时另行通过属性或实际画面核对。迁移前先用 `ros2 service list`/`ros2 service type` 确认当前节点实际注册的服务名与类型，旧文档或缓存示例里的`floor`名不可用。

属性服务用 get/set 成对读回；无独立get时读取对应状态/最终配置和真实帧。启停/切profile后核对新帧、CameraInfo、TF及时间序列，不能只看响应 success。参照 [运行时参数表](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/_static/files/runtime_modifiable_parameters.md)区分 SDK 权限和 ROS 是否有接口；表中空白表示未说明。

<a id="资源与性能"></a>

## 资源与性能 / ROS 2 resource tuning with DDS, shared memory and USB buffering

Measure per-stream rate, sequence loss, CPU and memory under the same stream configuration and subscriber load. Change one setting at a time, repeat the measurement, then restore and read back the original setting.

按 [Fast DDS 指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/performance/fastdds_tuning.md)和 [低CPU指南](../../upstream/OrbbecSDK_ROS2-docs/docs/en/source/camera_devices/5_advanced_guide/performance/lower_cpu_usage.md)先定位实际RMW、数据格式、订阅关系、进程/线程、共享内存和USB/网络负载。使用同一目标 profile、同一消费任务和同一窗口做前后比较，记录CPU、数据速率、丢帧和实际payload。

系统缓冲区/DDS XML/调度参数的修改必须与实际故障及任务授权对应；保存原值和恢复方法，不把教程数值当作所有主机的默认值。容器用户态、宿主内核和网络栈分别记录。降低分辨率或减少消费者得到的改善不能算原目标通过。

共享组件容器和同进程通信的示例保持可检索；零拷贝专项按本阶段要求延期，不将组合容器启动成功写成零拷贝或端到端性能通过。

## `industry_mode`：声明与设备作用分别核对

在 wrapper 提交 `ffba347cadc96d0457a91af59fc06cdf86052728`，`dabai_dcw2.launch.py` 声明 `industry_mode`，默认空字符串。launch 将全部声明项转为参数列表，Foxy 路径交给独立 `orbbec_camera_node`，其余路径交给同一个驱动的 `ComposableNode`。该提交的 37 个 wrapper `src/` 和 `include/` 文件检查未定位到该参数名的专用消费函数，通用回调遇到没有注册处理函数的参数名时会跳过。[Pinned launch](../../upstream/OrbbecSDK_ROS2/orbbec_camera/launch/dabai_dcw2.launch.py#L105-L149) · [Parameter callback](../../upstream/OrbbecSDK_ROS2/orbbec_camera/src/dynamic_params.cpp)

For this commit the launch declares and forwards the argument. Device behaviour remains unverified. [SDK Property.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Property.h) 为 DCW2 声明另一项整数属性 `OB_PROP_DEPTH_INDUSTRY_MODE_INT=3024`。当前源码未建立 ROS 字符串到该整数属性的映射，也未证实与 `switch_depth_work_mode` 有关。用 `ros2 launch orbbec_camera dabai_dcw2.launch.py --show-args` 核对安装版声明，用 `ros2 param list` 查运行节点是否暴露该参数。设备效果的判定还需目标 wrapper、SDK 和固件的直接调用路径或设备读回证据。API 任务目录保留 `unclassified`。

## RViz图像显示退出或重复取消订阅异常

先区分相机节点退出、压缩插件异常和RViz自身退出；保留崩溃进程、调用栈、ROS发行版、实际包版本及加载库路径。只有界面“No Image”不能归因为释放后访问；先按[消费者检查](ros2-consumer.md)确认真实话题与数据。

[官方RViz 14.1.24固定源码](../../upstream/official-guides/known-public-fixes/rviz-image-unsubscribe.md)的`ImageTransportDisplay::unsubscribe()`先disconnect连接，再销毁订阅对象，但仍保留连接成员。针对确认命中该生命周期路径的工程，提供[最小候选补丁](../patches/ros2/rviz-14.1.24-image-unsubscribe.patch)：在销毁订阅前，将连接赋为默认`message_filters::Connection()`。这是版本限定的候选改动，不是所有RViz崩溃的通用修复，也不是官方新版本已包含修复的声明。

1. 对照固定提交`e2e1a1562ae5a99975ec4052856064becec9da0c`及源文件SHA256 `fdca6cefc875df259820ef376e47520518bed2b8b7d421b965d61bef597673c1`；不同版本先比较真实实现与依赖，不强行应用、不全局替换已安装ROS。
2. 在客户独立overlay中准备该版本完整RViz源码。补丁路径替换为本机实际文件，在源码根目录先执行`git apply --check /path/to/rviz-14.1.24-image-unsubscribe.patch`，通过后再`git apply /path/to/rviz-14.1.24-image-unsubscribe.patch`。保留原始commit和diff，不改技能包中的固定来源。
3. 使用匹配ROS发行版的工具链和依赖，在overlay工作区按其构建入口编译`rviz_default_plugins`及需要的同版本依赖。新终端先加载原ROS环境，再加载该overlay；核对包前缀和进程实际加载库，单有编译产物不证明RViz用了它。
4. 保持原图像、点云、显示配置及退出操作，记录可见更新画面、禁用/启用显示、正常关闭及重新启动的结果和日志；并发回调及重复取消订阅另保留对应复现。不减少原任务次数或把无画面但不崩溃算成功。
5. 若回归失败，保留证据，在同一源码副本检查并执行`git apply --reverse`恢复；使用不加载该overlay的新终端回到原环境。不要删除或替换系统包。

此候选只完成固定源码的补丁应用、反向检查和字节恢复验证，尚未完成当前客户环境编译、GUI或相机验证。图像压缩插件的参数竞争是另一条故障路径，不能由这个补丁一并宣称解决。

## 压缩发布插件的初始化参数竞争

先确认崩溃进程及实际加载的`compressed_image_transport`版本，不能把相机节点异常、RViz退出和插件初始化竞争混为一个原因。[固定4.0.7源码](../../upstream/official-guides/known-public-fixes/compressed-parameter-initialization.md)在注册参数事件回调后，继续逐项向`deprecatedParameters_`添加旧参数名；回调中的`ParameterEventsFilter`同时读取该列表。启用并发回调的初始化路径存在读写重叠风险，具体现场仍须由栈、版本及相应并发证据定位，不能凭一次SIGSEGV直接认定。

针对这个固定版本，提供[最小候选补丁](../patches/ros2/compressed-4.0.7-initialize-names.patch)：在注册回调前填完旧名列表，声明参数时不再修改它。参数名、默认值、旧名到transport限定名的传播逻辑保留；不能简单删掉旧参数回调，否则可能改变客户已有启动覆盖和运行时设置。该补丁不证明同一实例重复advertise、并发销毁或全部事件时序安全。

在独立源码/overlay中核对提交`bcc913e69d3db54b90b989c6b79c1b22d50e79c8`和cpp原文件SHA256 `ad8854f98da708c001a36cff40b3d13fd2bc30218fc6cfe58736937d167f5f4d`，先`git apply --check`再应用该补丁，使用匹配ROS发行版及依赖的构建入口。记录运行进程实际加载的插件库；不全局替换系统包，不强行套用其他版本。恢复时在同一副本反向应用补丁，并用不加载该overlay的新终端复验原环境。

后续验收须保留原启动并发条件、图像/点云任务和重复停启要求，分别检查新参数名与旧参数名的启动覆盖、运行修改、事件回调错误和原始图像/压缩图像负载；按实际声明的覆盖优先级判断，不自行改变预期。预填列表会提前使全部旧名进入事件过滤范围，声明完成前的事件处理也须纳入目标环境检查。当前仅完成固定源码核对、补丁应用/反向及拒绝重复应用检查，没有编译ROS或验证竞争消除，不能把历史补丁结果直接计入当前候选。
