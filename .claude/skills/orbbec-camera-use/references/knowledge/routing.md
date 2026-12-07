# 使用入口与支持状态

先确定用户要取得的数据或集成目标，再识别接口与型号。不要把用户的Python项目改成ROS项目，或只运行Viewer代替独立应用。

安装入口统一为 `orbbec-camera-use`。先遵守用户明确选择，再看已有工程的集成接口。catkin、roscpp/rospy 指向 [ROS 1](workflows/ros1.md)，ament、rclcpp/rclpy 指向 [ROS 2](workflows/ros2.md)；用目标机的 `ROS_VERSION` 和 `ROS_DISTRO` 核对运行环境。ROS 代际和 Orbbec SDK 代际分别选定。LeRobot Camera 接口走 [LeRobot](workflows/lerobot.md)，独立 SDK 工程走 [C++](workflows/cpp.md) 或 [Python](workflows/python.md)。资料查询可直接检索，设备执行才读取现场设备身份。

型号/固件/启动文件问题先查[三入口版本对照](product-compatibility.md)，其中保留SDK、Python与ROS 2各自声明及差异；不把候选型号清单解释为全平台支持矩阵。

1. 从 [任务操作路径](tasks/README.md) 选择目标路线；各任务入口/输入/命令/输出/证据/失败分支在其中，完整目录见 [知识地图](INDEX.md)。读取能力记录 [capabilities](../manifests/capabilities.json)。当前目录未完成全功能盘点，not_verified表示新技能包尚未验收，不表示产品不支持。
2. 查 [sources](../manifests/sources.json)，按repository/commit选择文档；绑定包版本不等于底层SDK版本。下载快照可能不完整，missing_resources必须保留。
3. 不明确平台时先取系统、架构、语言/ROS版本、连接形式与目标设备信息。通过公开设备API枚举，不把/dev/videoN、列表第一个设备或固定IP当长期身份。
4. 查任务相关官方入口和示例。产品手册用于供电/接线/引脚/触发条件；缺手册时不能编造接口电压或同步接线。
5. 先执行最小有效数据任务，再扩展所需流与处理。保存实际配置和原始错误，成功条件见 [数据检查](data-validation.md)。
6. 对应当前SDK未暴露的功能，记录明确缺口；可以提出支持该功能的官方接口路径，但不能静默更改用户目标。

## 检索使用

需要精确 API 声明或手册页图时，按 [按需检索](retrieval.md) 使用本地 `retrieval/run.py`（search/get/lookup-api/manual-page/render-page），不要一次加载全部 manifest。若有知识MCP，先用source/repository条件搜索并读取相关chunk；未知型号或版本先询问/枚举。检索返回的是来源证据，不能当作设备当前属性。没有MCP时读取本地JSON和相关Markdown，功能路径不得依赖外网搜索。

所有工具返回必须标记来源与验证状态。查不到表示本地资料未覆盖，不是功能不存在。词法检索基线未具备语义向量召回，中文未命中时可以用文档中的英文API符号交叉核对，不无限同义词重试。
