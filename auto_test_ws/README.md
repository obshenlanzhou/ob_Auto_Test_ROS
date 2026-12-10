# Orbbec Camera Auto Test

面向 Orbbec ROS 相机的通用自动化测试工作区，支持 ROS2、ROS1、命令行和本地 Web UI。用户选择驱动 Launch，并按需指定开关流参数；功能测试根据 ROS 版本、Launch 和有效启动参数解析必选接口，同时继续检查 ROS Graph 中发现的可选接口。

## 测试能力

- 功能测试：校验必选 Topic、Service 是否齐全，并检查数据内容、文件保存和设备重启恢复。
- 性能测试：统计已发现主数据流的 FPS、丢帧、CPU、内存和进程数。
- 丢帧分析：同时记录驱动端 CSV 与接收端帧时间戳。
- Launch 重启测试：重复启动驱动并验证图像流稳定恢复。
- 长时间断流测试：持续监控图像帧间隔并记录异常。
- 组合测试：依次执行功能测试和性能测试。

## 快速开始

进入工作区：

```bash
cd "$HOME/ORBBEC/ob_Auto_Test_ROS/auto_test_ws"
```

启动 Web UI：

```bash
./run_camera_auto_test_ui.sh
```

浏览器访问 `http://127.0.0.1:8000`。顶部提供两个入口：

- **自动化框架**：选择 ROS 版本、单相机 Launch、测试模式和流开关。
- **独立脚本**：通过脚本旁的 `ui_manifest.json` 生成结构化表单，运行
  `standalone_test_scripts/` 中的六个压测工具和图像接收统计工具。直接入口为
  `http://127.0.0.1:8000/?workspace=standalone`。

两个入口共用运行监控和历史归档，任一时刻只运行一个任务。固件与 Preset 升级会在
启动前二次确认，停止时等待当前升级操作到达安全点。

在本机 Web UI 顶部打开「在线更新」，点击「检查更新」查看已安装版本和目标版本，再点击
「更新并重启」。上游分支为 `main` 时检查稳定版标签 `vX.Y.Z`，为 `develop` 时检查预览版标签
`vX.Y.Z-beta.N`。Gitee 稳定版 ZIP 首次启动时匹配 `main` 上的原始提交，补齐 `.git` 后按稳定版规则更新。
在「目标渠道」选择稳定版或预览版，检查并确认目标版本后可点击「切换并重启」。切换需要目标渠道已发布支持该功能的版本。
更新和切换会保留测试配置和结果。操作前工作区需干净，测试和结果打包需结束。同渠道更新要求分支可快进。
缺少 Git 时，启动脚本可在终端确认后通过 `apt-get` 安装。参见[在线更新、安装和手动发版说明](../README.md#web-ui-在线更新)。

关闭 Web UI 时，`Ctrl+C` 或 `SIGTERM` 会先停止当前测试并等待结果状态落盘，再关闭
HTTP 服务。普通测试超时未退出时会依次发送 `SIGTERM`、`SIGKILL` 清理进程组；固件与
Preset 升级等 safe-point 任务会持续等待当前操作到达安全点，再次按 `Ctrl+C` 才强制终止。

顶部的“相机信息”会使用当前页面填写的 ROS 2 与 Camera ROS Setup 执行
`ros2 run orbbec_camera list_devices_node`，展示所有已连接相机的型号、PID、序列号、
连接方式、固件、USB 端口和 Preset。也可以直接调用同一接口：

```bash
curl -X POST http://127.0.0.1:8000/api/devices \
  -H 'Content-Type: application/json' \
  -d '{"ros_version":"2","ros_domain_id":"0","ros_localhost_only":true,"ros_setup":"/opt/ros/humble/setup.bash","camera_setup":"/path/to/driver/install/setup.bash"}'
```

响应中的 `devices` 是结构化相机列表，`output` 保留节点原始输出；该查询接口仅支持
ROS 2。

ROS2 命令行示例：

```bash
./run_camera_auto_test.sh \
  --mode functional \
  --launch-file gemini_330_series.launch.py \
  --driver-setup /path/to/ros2_driver/install/setup.bash
```

ROS1 命令行示例：

```bash
./run_camera_auto_test.sh \
  --mode functional \
  --launch-file gemini_330_series.launch \
  --ros-version 1 \
  --ros-setup /opt/ros/one/setup.bash \
  --driver-setup /path/to/ros1_driver/devel/setup.bash
```

查看参数：

```bash
./run_camera_auto_test.sh --help
```

## Web UI 操作

在测试机运行 `./run_camera_auto_test_ui.sh`，打开 `http://127.0.0.1:8000`。下面的路径和 Launch 文件都应按测试机上的实际安装和相机配置选择。

### 自动化框架的性能压测或重启测试

1. 在页面顶部选「自动化框架」。展开「驱动环境」，设置「ROS 版本」、`ROS Setup` 和 `Camera ROS Setup`，在「相机配置」里选择 `Launch`。
2. 测有系统负载时的 FPS，选「测试模式」中的「性能」，将「性能场景」设为 `Stress · 压力`，填写「运行时长」。测试机需要安装 `stress-ng`，并确保它在运行环境的 `PATH` 中。
3. 测反复启动后是否恢复出流，选「测试模式」中的「重启」，按需设置图像话题、运行时长或次数上限，以及 `Stable Seconds`、`Stream Timeout`、`Max Gap Seconds` 和 `Restart Delay`。
4. 点击「开始测试」。

### 传输延迟测试

1. 在「自动化框架」的「驱动环境」选择 ROS 2，填写 `ROS Setup` 和 `Camera ROS Setup`，在「测试模式」选择「传输延迟」。
2. 在「相机配置」选择单相机 `Launch`，或通过「多相机」配置设备和必测流。
3. 选择「接收方式」。标准 ROS 可选择跨进程或同进程 IPC，并设置订阅可靠性。GPU 测试需要当前相机驱动支持相应的 GPU 后端。设置「采样时长」，按需在「高级设置」调整预热，然后点击「开始测试」。
4. 在运行监控中查看各路平均端到端时延和 FPS，完成后可点击「对比数据」与历史任务比较。完整选项、命令行和结果文件见[单版本传输延迟测试](#单版本传输延迟测试)。

命令行入口为 `./run_camera_auto_test.sh --mode performance --scenario transport_latency`。使用时按测试机环境和相机配置填写 `--ros-setup`、`--driver-setup`、`--launch-file` 及 `--duration`。

### 独立压测和图像接收统计

1. 在页面顶部选「独立脚本」，也可打开 `http://127.0.0.1:8000/?workspace=standalone`。在「选择脚本」下的「测试工具」选择对应工具。
2. 按工具表单填写 ROS、驱动环境和适用的 Launch 或话题。六个独立压测至少填运行时长和次数上限其中一项。图像接收统计填写要订阅的图像话题，可按需设置最长运行时间。各工具字段、默认值和可选项由其 `ui_manifest.json` 提供。
3. 点击「运行独立脚本」。固件升级和 Preset 升级压测需要确认后才会启动。

### 停止、查看结果和打包

- 在「运行监控」里展开「实时日志」。运行中点击当前任务的「停止」。固件和 Preset 升级会等当前升级操作到达安全点才结束。
- 在「运行档案」的「最近任务」点击「查看」打开报告。列表会显示任务的结果目录。Web UI 的任务目录位于 `auto_test_ws/results/ui_runs/`。
- 支持轮次打包的独立压测在「最近任务」中提供「打包」。运行中生成失败快照，结束后生成最终结果包。图像接收统计可从结果目录查看输出。见[精简打包压测结果](../standalone_test_scripts/README.zh-CN.md#精简打包压测结果)。

## 反馈服务

在接收反馈的电脑上启动独立服务。问题、附件、分析记录和审核结果均保存在本机 SQLite。反馈接收由 Python 标准库提供。自动分析还需要用服务账号安装 WALL-E 的 nanobot 环境并配置模型，步骤见下方「主页面测试助手」。

```bash
./run_feedback_server.sh --host 0.0.0.0 --port 8765
```

测试工具默认向 `http://10.11.48.110:8765` 提交反馈。公司内网或 VPN 可访问该地址时，直接打开 Web UI 的「问题反馈」即可，也可以访问 `http://10.11.48.110:8765/feedback`。

部署到其他反馈服务器时，可在启动 Web UI 前通过 `ORBBEC_FEEDBACK_URL` 指定地址。

```bash
ORBBEC_FEEDBACK_URL=http://反馈服务器内网地址:8765 ./run_camera_auto_test_ui.sh
```

对内网或 VPN 放行反馈端口 `8765`，可访问 `/health` 检查反馈服务是否可达。自动取日志还需要反馈服务器能通过 SSH 连接测试电脑。

### Agent 问题反馈处理工作台

提交测试问题时可附一份 UTF-8 编码的 `.log` 或 `.txt` 日志，最大 256 KiB。提交成功后可打开并收藏「查看处理进度」回执链接。持有该链接的人可以查看这条反馈及其分析记录，并在 Agent 请求资料时补充信息。

在反馈服务器本机可直接打开独立工作台 `http://127.0.0.1:8000/issues`，也可以从测试 Web UI 进入「问题反馈」→「Issue 工作台」。看板按「待处理」「分析中」「需要人工跟进」「已完成」分栏。待补充、待审核和执行失败的问题集中在人工跟进栏。状态筛选同时适用于看板和列表，列表支持翻页。新反馈由接收服务自动处理。升级前的反馈保留原编号和已有人工记录，从其详情中可以手动启动首次分析。

打开问题后，流程图跟随当前步骤。点击节点可固定查看它的结论、来源、耗时、输入输出和工具调用，也可返回跟随模式。处理动态支持按步骤、工具调用、异常或人工操作筛选。Agent 从反馈中提取环境，识别问题类型，检索本地 Orbbec 知识库，读取采集的日志摘录和随附材料，再生成原因分析、处理建议和回复草稿。模型通过服务器已配置的 nanobot 提供方调用。

详情页通过 SSE 接收实际执行事件，断线后从上次的事件编号继续。遇到资料缺失时，提交人可以补充信息并触发新一轮分析。如果现有报告和草稿已足以处理问题，管理员也可以按现有材料提交审核。执行失败会保留失败节点和此前结果，管理员可重新执行并切换各次记录。结果进入「待审核」后，管理员可在同一处阅读回复草稿、展开分析报告、填写审核意见并确认通过。工作台将该问题标记为「已完成」。回复保存在工作台中供人工使用。

界面自带 React Flow 静态资源，部署无需 Node.js。修改工作台界面后，在 `src/orbbec_camera_auto_test_ui/issue-workspace/` 执行 `npm ci` 和 `npm run build` 重新生成资源。

### 自动获取测试日志

在测试电脑上用 `127.0.0.1` 打开 Web UI，进入「问题反馈」→「测试问题反馈」，填写测试电脑上运行测试工具的 Linux 用户的 SSH 登录密码。提交时工具会自动获取设备地址、当前用户和 SSH 端口。无法识别端口时使用 22。可以选定一条测试任务，留空时会使用最近一次可用的运行。反馈保存后立即返回回执，Agent 在后台通过 SFTP 获取任务输出和相机启动日志的末尾。若登录或读取失败，Issue 会记录原因，Agent 仍可分析已附材料。

密码单独加密保存，用于后台初次采集和后续重新分析。在本机 Issue 工作台展开「原始反馈与附件」，可查看设备信息并按需显示 SSH 密码。客户回执、诊断导出和模型请求均不含密码，人工审核通过后删除保存的密码记录。

已选任务有 `summary.md` 时可以选择、预览或移除报告，也可以手动附一份不超过 256 KiB 的 UTF-8 `summary.md`。可在 Issue 详情的「原始反馈与附件」查看已提交的测试任务和诊断材料。直接打开接收服务的 `/feedback` 页面可手动附日志或报告。

部署自动取日志时，在接收服务使用的 Python 环境安装 SFTP 组件。公司内网可以沿用默认 HTTP 地址，密码在这段连接的请求正文中以明文传输。HTTP 支持 IPv4 私有地址、IPv6 唯一本地地址及回环地址，公网连接使用 HTTPS。

```bash
python3 -m pip install 'paramiko>=3.2'
./run_feedback_server.sh --host 0.0.0.0 --port 8765
```

使用其他反馈地址时，将测试电脑上的 `ORBBEC_FEEDBACK_URL` 指向该服务。使用 HTTPS 时，在接收服务启动命令添加 `--tls-cert` 和 `--tls-key`。证书需匹配配置的主机名，且其签发 CA 须受测试电脑的 Python 信任。

测试工具需要直接连接反馈服务。接收服务以实际连接对端的 IP 作为 SSH 目标，因此须确保该 IP 是测试电脑的 SSH 可达地址。测试电脑须启用 SSH 密码认证和 SFTP，并允许该用户读取运行日志。后台采集直接接受设备的 SSH 主机密钥，新设备无需预先登记。服务端加密密钥由运行用户保存在 `${XDG_STATE_HOME:-$HOME/.local/state}/orbbec-auto-test/feedback-ssh.key`。

默认数据库为仓库根目录的 `feedback.sqlite3`。旧版本的数据位于 `${XDG_STATE_HOME:-$HOME/.local/state}/orbbec-auto-test/feedback.sqlite3`，仓库根目录尚无数据库时会沿用旧路径。使用自定义路径时，启动反馈服务和本机 Web UI 时将 `ORBBEC_FEEDBACK_DATABASE` 指向同一个文件。也可以运行以下命令导出已保存的反馈，输出为 JSON Lines。

```bash
./run_feedback_server.sh --list
```

## 主页面测试助手

客户通过内网或 VPN 打开服务器上的 `/wall-e` 页面即可提问、拖动 WALL-E 或预览角色动作。同一浏览器保留站点 Cookie 时可以继续之前的对话。已有本地测试 Web UI 且未配置本地助手时，点击右下角的 WALL-E 会打开这个客户页面。地址默认取反馈服务器，可通过 `ORBBEC_AGENT_PORTAL_URL` 指定。[客户服务部署说明](../docs/agent/nanobot-runtime.md#客户浏览器接入)

以下安装步骤由服务器管理员执行。WALL-E 使用独立的 nanobot Gateway。请以运行服务的用户身份执行安装脚本，它会创建 Python 3.11+ 的独立环境。

```bash
./install_wall_e.sh
```

已有的 `agent.json` 或 `ANTHROPIC_BASE_URL`、`ANTHROPIC_AUTH_TOKEN`、`ANTHROPIC_MODEL` 配置可继续使用。多模型通过同一配置目录下的 `nanobot.json` 设置，在聊天中使用 `/model` 查看或切换预设。[模型配置示例](../docs/agent/models.example.json)

打开本机 Web UI 右下角的 WALL-E 头像，可以直接提问、关联反馈或通过 `/orbbec-camera-use` 查询本地资料。聊天窗口支持流式 Markdown、全屏、历史和新对话。右键机器人或点击「动作」可预览宠物动画。

Gateway 提供 Skills、MCP、Heartbeat 和定时任务。关闭页面后，运行中的 Gateway 继续处理调度，结果可在对应对话里查看。[架构、安装与运行说明](../docs/agent/nanobot-runtime.md)

WALL-E 动画随仓库提供，更新后即可在测试 Web UI 和客户聊天页使用。本机测试 Web UI 可以用 `${XDG_CONFIG_HOME:-$HOME/.config}/orbbec-auto-test/agent-pet.webp` 中的雪碧图覆盖默认动画。

## 环境

默认 ROS 环境：

- ROS2：`/opt/ros/humble/setup.bash`
- ROS1：`/opt/ros/one/setup.bash`

脚本先加载 ROS 环境，再加载 Orbbec 驱动环境。驱动环境使用 `--driver-setup` 或 `ORBBEC_DRIVER_SETUP` 传入，不在源码中写死。

Web UI 可分别预置两套驱动环境：

```bash
export ORBBEC_ROS2_CAMERA_SETUP=/path/to/ros2_driver/install/setup.bash
export ORBBEC_ROS1_CAMERA_SETUP=/path/to/ros1_driver/devel/setup.bash
./run_camera_auto_test_ui.sh
```

ROS 2 的 Domain ID 可在自动化框架和独立脚本页面配置，允许范围为 `0-232`。
配置后，测试进程以及顶部“相机信息”查询都会使用对应的 `ROS_DOMAIN_ID`；留空表示
不设置，执行前会清除从 Web UI 服务进程继承的 `ROS_DOMAIN_ID`。ROS 1 运行时不注入该变量。
“仅本机通信”开关默认开启，会限制上述 ROS 2 进程只通过本机接口发现和通信。加载 ROS 环境后，
Foxy、Galactic、Humble 及更早发行版使用 `ROS_LOCALHOST_ONLY=1`；Iron 及更新发行版使用
`ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`。关闭时会显式清除这两个变量，避免继承 Web UI
服务进程的发现范围配置。该开关可与 Domain ID 组合使用，以同时隔离其他主机和本机上的
不同测试组。独立脚本在其内部加载 ROS 环境，因此启动包装层会同时导出两个兼容变量；
对应 ROS 版本会使用其支持的变量。ROS 1 不注入上述变量。

依赖包括 `PyYAML`、`psutil` 以及对应 ROS 版本的 `rclpy` 或 `rospy`。运行 `stress` 场景还需要安装 `stress-ng`。

## 通用单相机模型

单相机测试由三部分组成：

1. **Launch**：决定使用哪个驱动入口。
2. **流参数**：可选地覆盖 `enable_color`、`enable_depth`、`enable_ir`、左右 IR、点云、IMU 等参数；“默认”表示不传参数，由 Launch 决定。
3. **必选接口与运行时发现**：按 ROS 版本、Launch 和流参数解析必选接口；其余接口按 ROS Graph 发现结果测试。

新增单相机 Launch 时，需要在必选接口表中登记其默认参数和适用型号；未登记的 Launch 会在设备探测和启动前失败。用户还需要确认所选 Launch 是否支持显式传入的流参数。

Web UI 内置驱动包当前的单相机 Launch 候选：ROS2 19 个，ROS1 21 个。`lidar` Launch 不包含丢帧场景所需的驱动参数，因此不放入通用单相机列表。

### 特殊模式

两个模式需要驱动配置 YAML：

| Launch | UI 配置 | 传入文件 |
| --- | --- | --- |
| `gemini_301_series.launch.py` / `.launch` | Dual Color | `gemini305_dual_color.yaml`，并传入 `device_preset=Dual Color Streams` |
| `gemini2L.launch.py` / `.launch` | Dual IR | `gemini2L_dual_ir.yaml` |

特殊模式会传入 `config_file_path`，并禁用普通流开关，避免同一参数同时由 UI 和 YAML 控制。ROS2 由驱动 Launch 在包内解析配置文件；ROS1 运行时使用 `rospack find orbbec_camera` 定位当前 ROS1 驱动包自己的 `config/` 文件。

## 测试模式

| 模式 | 作用 |
| --- | --- |
| `functional` | 校验 Launch 必选接口，并对已发现的 Topic、Service 执行功能检查 |
| `performance` | 对已发现的主数据流采集 FPS 与系统资源 |
| `transport_latency` | Web UI 中的 ROS 2 传输延迟测试，支持同进程 IPC 或跨进程 |
| `restart` | 反复启动 Launch 并等待图像流稳定 |
| `stream_stall` | 长时间监控断流；当前由 Web UI 或独立 runner 使用 |
| `all` | 功能测试成功后继续执行性能测试 |

### 功能测试

```bash
./run_camera_auto_test.sh \
  --mode functional \
  --launch-file gemini_301_series.launch.py \
  --launch-arg enable_color=true \
  --launch-arg enable_depth=true \
  --driver-setup /path/to/install/setup.bash
```

统一接口目录是 [all_topics_services.yaml](src/orbbec_camera_auto_test/profiles/base/all_topics_services.yaml)，ROS 版本/Launch 必选接口表是 [functional_required_interfaces.yaml](src/orbbec_camera_auto_test/profiles/base/functional_required_interfaces.yaml)。执行流程为：

1. 按 ROS 版本和 Launch 匹配必选接口配置；未配置时直接失败。
2. 合并 Launch 默认值、命令行/UI 覆盖值、驱动配置 YAML 和场景参数，解析本次必选接口。
3. 检查相机是否连接并启动用户选择的 Launch。
4. 等待相机节点和基础 Service，获取 ROS Graph 快照。
5. 必选接口缺失时记录失败；目录中的其他接口仍按发现结果检查。
6. 输出 JSON、Markdown 和详细日志，其中 Markdown 包含必选接口、Topic、Service、产物和重启结果表。

非必选接口未发布时仍会被发现过滤，不计为失败；必选接口未发布时会在结果表中显示 `required topic/service not advertised`，并使场景及整次功能测试失败。

节点和基础服务就绪后，功能 runner 会等待最多 10 秒并持续刷新 ROS Graph，兼容 `/tf_static` 等首帧到达后才发布的必选接口。等待超时仍缺失时，才停止当前 Launch 并跳过后续检查；等待期间出现 `[ERROR]`、`[FATAL]`（例如 `Failed to initialize device`）仍会立即终止。

自定义 `config_file_path` 会参与必选接口解析：可直接传入当前进程可读取的 YAML 路径；只传文件名时，需要在对应 Launch Profile 的 `config_overrides` 中登记。内置的 `gemini2L_dual_ir.yaml` 和 `gemini305_dual_color.yaml` 已登记。

### 性能测试

通用性能场景固定为：

- `default`：监控所有已发现的主数据流。
- `stress`：在 `stress-ng` 负载下监控相同数据流。
- `drop_frame`：开启驱动与接收端时间戳记录，分析丢帧。

未传 `--scenario` 时依次运行全部场景：

```bash
./run_camera_auto_test.sh \
  --mode performance \
  --launch-file gemini_330_series.launch.py \
  --duration 300 \
  --driver-setup /path/to/install/setup.bash
```

只运行压力场景：

```bash
./run_camera_auto_test.sh \
  --mode performance \
  --launch-file gemini_330_series.launch.py \
  --scenario stress \
  --duration 15m \
  --driver-setup /path/to/install/setup.bash
```

性能候选包括 Color、Depth、IR、左右 IR、左右 Color、普通/彩色点云和 IMU。`camera_info`、metadata、压缩传输、TF、状态和 diagnostics 不参与性能采样。候选 Topic 仍需先通过 ROS Graph 发现。

`--duration` 支持秒数以及 `15m`、`2h`、`1d` 等格式，并覆盖场景默认时长。

### 丢帧分析

```bash
./run_camera_auto_test.sh \
  --mode performance \
  --launch-file gemini_330_series.launch.py \
  --scenario drop_frame \
  --duration 300 \
  --driver-setup /path/to/install/setup.bash
```

该场景默认传入：

```text
enable_frame_drop_log=true
frame_timestamp_csv_file=<scenario_results_dir>/driver_frame_timestamp.csv
```

同时默认开启接收端帧时间戳记录。产物通常包括 `fps.csv`、`driver_frame_timestamp.csv` 和 `frame_timestamps/*.csv`。

### 单版本传输延迟测试

在 Web UI 的 **测试模式** 下拉框中直接选择 **传输延迟**，
然后选择通信方式和采样时长。每次运行使用当前选择的 Camera ROS Setup 和 Launch。
单相机和多相机都使用测试工具自己的订阅组件。测试工具启动所选驱动的相机 Launch。

**接收方式** 默认选择标准 ROS。选择相机 Launch 或修改驱动环境后，UI 检查支持的 GPU 后端。
选择 **GPU 测试** 直接开启驱动的 GPU 传输，完成一轮预热和采样。预热设置位于 **高级设置**。
NITROS 把相机和订阅组件放在同一个容器内，通过 IPC 接收。CUDA Buffer 在不同进程间接收 CUDA 缓冲。
需要采集 CPU 数据时，选择 **标准 ROS** 并指定通信方式。
所有传输时延都从帧时间戳计时到订阅回调开始。`time_domain=device` 时，该时延显示为
`n/a`，FPS 继续统计。GPU 测试的每路流要求至少两个有效时延样本、有效比例至少 95%、全窗口 FPS 至少为 1、最长收帧间隔不超过 2 秒。
GPU 测试使用 Best Effort、队列深度 1，默认预热超时 60 秒。采样时长范围为 1–3600 秒。
标准 ROS 和 GPU 测试共用一张传输延迟表，显示流、分辨率、格式、模式、接收后端、平均接收 FPS 和平均端到端时延。
多相机时显示相机列。两种测试的 CPU、内存和进程数均统计本轮相机和订阅者进程及其子进程。
「测试进程资源」显示正式采样开始以来的累计平均值。上方 GPU 卡片在运行中显示最新值，结束后显示有效采样均值。
GPU 占用率优先使用 NVIDIA NVML 的按进程 SM 利用率。每块 GPU 汇总测试 PID 的最新样本，多卡取最高值。未采到 GPU 占用时实时界面显示「—」，报告的均值和峰值基于有效采样，并列出采样覆盖率。
Jetson 无法提供按进程数据时读取 GPU 设备利用率，界面标为「GPU（设备总量）」，其中包含其他程序的负载。
两种 GPU 口径在报告中分别汇总，采样 CSV 的 `gpu_scope` 列记录每个样本的统计范围。
传输延迟测试通过后，点击「对比数据」即可与另一种接收方式的历史任务对比。工具优先选择配置匹配的最近任务，
也支持手动选择。对比表按相机和流显示平均端到端时延、变化量和 FPS，下方显示整轮资源均值。
两轮配置存在差异时，对比窗口会并列显示设置值，并显示两边都有记录的同一指标的变化量。完整报告可查看 P95 时延和 GPU 采样覆盖率。
原始汇总保存在 `transport_summary.csv`，可以查看样本数、最长收帧间隔及 CUDA Buffer 的 CPU 回退帧。
进程资源样本保存在 `system_usage.csv`。
命令行可用 `--transport-receiver gpu` 选择同一模式。

#### 指定多相机 Launch 和必测话题

传输延迟页面默认显示单相机配置。在 **相机配置** 点击 **多相机 → 配置相机**，在弹窗选择启动方式、
设置设备和必测流，然后保存。可逐台配置，也可复用已有的多相机 Launch。页面保存后直接使用这份配置。
命令行可通过 `--transport-camera-config` 传入 YAML。下面的配置复用已经设好设备和流开关的
`multi_camera.launch.py`。

```yaml
launch: multi_camera.launch.py
cameras:
  - name: camera_01
    streams: [color, depth]
  - name: camera_02
    streams: [color, depth]
```

Launch 可以使用绝对路径、相对 YAML 所在目录的路径，或已选驱动安装中的 Launch 文件名。流列表中的
名称可以是 `color`、`depth`、`ir`、`left_ir`、`right_ir`、`left_color`、`right_color`、`points`、
`colored_points`。话题经过重映射时，可以写成 `streams: {color: /rig/cam1/color/image_raw}`。
标准 ROS 和 NITROS 阶段都使用 `streams` 指定的话题。
指定的流都必须在本阶段完成预热，然后统一开始采样。报告按相机和流记录 FPS、端到端平均时延及 P95。
如果相机的帧时间戳用设备时钟，在对应相机下填写 `time_domain: device`。

标准 ROS 同进程 IPC 支持 `v2/develop` 中没有共享容器参数的相机 Launch。
工具复用原 Launch 的节点参数、命名空间、话题重映射和多机启动顺序，将相机组件加载到订阅节点所在的共享容器。
所选驱动安装需要注册 `orbbec_camera::OBCameraNodeDriver` 组件。
NITROS 测试需要 Launch 向各相机转发 `component_container_name`、`use_intra_process_comms`。

```yaml
cameras:
  - name: camera_01
    launch: gemini_330_series.launch.py
    arguments: {serial_number: "实际序列号1", enable_color: true, enable_depth: true}
    streams: [color, depth]
  - name: camera_02
    launch: gemini_330_series.launch.py
    arguments: {serial_number: "实际序列号2", enable_color: true, enable_depth: true}
    streams: [color, depth]
```

```bash
./run_camera_auto_test.sh --mode performance --scenario transport_latency \
  --ros-setup /opt/ros/jazzy/setup.bash --driver-setup /path/to/driver/install/setup.bash \
  --transport-camera-config /path/to/transport_cameras.yaml --duration 10
```

用 `--transport-receiver gpu` 可运行多机 GPU 测试。测试工作区按所选驱动的 GPU 后端构建订阅组件。
NITROS 把订阅组件加载到相机所在容器，图像和点云都使用标准话题，并核验实际经 IPC 交付。
CUDA Buffer 保持跨进程，核验实际接收的缓冲后端。
使用预配置的多相机 Launch 进行 GPU 测试时，Launch 需要把共享容器和 GPU 开关传给各台相机。
工具会记录读失败及 CUDA CPU 回退。结果文件为
`transport_summary.csv`、`result.json` 和 `summary.md`。

**流配置** 根据所选 ROS 2 Launch 显示可用开关。将一路图像设为「开启」后，在该流下方可填写宽度、高度、
FPS 和格式，支持彩色、深度、单红外、左右红外及左右彩色。留空采用 Launch 默认值，
相机 YAML 和额外 Launch 参数中的同名设置优先。Gemini 301 系列的「双彩色」和 Gemini 2L 的
「双红外」由预设启用左右两路，可分别覆盖其图像参数，留空采用预设值。

启动 Web UI 或在线更新重启时，工具按已保存的传输测试配置准备订阅组件。若上次选择了 GPU 测试，
则使用保存的 ROS 2 和相机驱动环境准备对应的 GPU 后端。已有可用构建时直接复用。启动后更换 ROS 2、
驱动环境或接收方式时，首次运行测试会按新的配置补齐组件。编译需要本机安装 `colcon` 和对应的 ROS 2 开发依赖。

已有独立测试组件时，可在启动 UI 前通过 `ORBBEC_TRANSPORT_SETUP` 指定对应的 `local_setup.bash`。

| 通信方式 | 测量路径 |
| --- | --- |
| 跨进程 | 驱动和 C++ 订阅器位于独立进程，使用标准 ROS 图像和点云消息 |
| 同进程 IPC | 驱动和同一 C++ 订阅器位于同一 ROS 2 组件容器，只采集实际经 IPC 交付的标准消息 |

同进程需要可组合的相机节点。支持能加入外部容器的 Launch，以及可加载标准相机组件的旧式
Orbbec 单相机 Launch。两种方式都支持选择流，明确开启的流必须参与测试，其余由发布话题发现。
明确关闭的流会跳过。标准传输测试在 Launch 声明支持时默认设置 `time_domain=global`
和 `enable_gpu_transport=false`，可通过额外 Launch 参数覆盖。

**订阅可靠性（QoS）** 可选择 Best Effort（默认）或 Reliable，两种设置都使用 `KEEP_LAST(1)`。
选择 Reliable 时，相机发布端也需提供 Reliable。实时表格和报告会显示本轮的订阅设置。

在 **测试配置** 中可填写每路预热帧数和预热超时，留空分别使用 30 帧和 60 秒。
超时涵盖等待话题出帧和预热，所有参与话题达到帧数后才开始计时，默认采样 60 秒。
延迟从图像或点云
`header.stamp` 算到 C++ 订阅回调入口，使用主机系统时钟。报告提供样本数、接收 FPS、
平均延迟、P95、无效时间戳和传输方式不符的帧数。资源统计覆盖测试进程树。
UI 表格每秒按流更新平均接收 FPS 和平均端到端时延。
结果保存在 `transport_summary.csv`、`result.json` 和 `summary.md`。
结果会记录实际加载的驱动路径和可读取的 SDK 校验值。

命令行也可运行同一场景，将 `--transport-mode` 改为 `intra_process` 可测试同进程。

```bash
./run_camera_auto_test.sh --mode performance --scenario transport_latency \
  --transport-mode cross_process --duration 10m \
  --transport-reliability reliable \
  --transport-warmup-frames 30 --transport-warmup-timeout-sec 60 \
  --launch-file gemini_330_series.launch.py \
  --ros-setup /opt/ros/jazzy/setup.bash \
  --driver-setup /path/to/driver/install/setup.bash
```

### Launch 重启测试

```bash
./run_camera_auto_test.sh \
  --mode restart \
  --launch-file gemini_330_series.launch.py \
  --duration 30m \
  --image-topic /camera/color/image_raw \
  --stable-seconds 10 \
  --stream-timeout 60 \
  --max-gap-seconds 1.5 \
  --restart-delay 2 \
  --driver-setup /path/to/install/setup.bash
```

`--image-topic` 可以重复传入。

### 长时间断流测试

Web UI 可直接选择 `stream_stall`。命令行可调用独立 runner：

```bash
PYTHONPATH=src/orbbec_camera_auto_test \
python3 -m orbbec_camera_auto_test.runners.stream_stall \
  --launch-file gemini_330_series.launch.py \
  --results-dir results/stream_stall \
  --duration 30m \
  --image-topic /camera/color/image_raw \
  --driver-setup /path/to/install/setup.bash
```

## 常用参数

| 参数 | 说明 |
| --- | --- |
| `--mode` | `functional`、`performance`、`restart` 或 `all` |
| `--launch-file FILE` | 必填，选择驱动 Launch |
| `--launch-arg KEY=VALUE` | 覆盖 Launch 参数，可重复 |
| `--config-file-path PATH` | 使用自定义驱动配置文件 |
| `--scenario NAME` | `default`、`stress` 或 `drop_frame` |
| `--duration VALUE` | 覆盖性能或重启时长 |
| `--camera-name NAME` | 覆盖相机命名空间，默认 `camera` |
| `--serial-number SERIAL` | 指定序列号 |
| `--usb-port PORT` | 指定 USB 端口 |
| `--ros-version 1\|2` | 选择 ROS 版本 |
| `--ros-setup PATH` | ROS 环境脚本 |
| `--driver-setup PATH` | 驱动工作区环境脚本 |

Launch 参数优先级为：显式 `--launch-arg` 和专用参数，高于驱动 Launch 默认值。

## 结果目录

默认结果写入 `auto_test_ws/results/`；Web UI 写入 `results/ui_runs/`。常见文件：

- `result.json`、`summary.md`、`events.jsonl`
- `launch_args.json`、`launch.log`
- `topic.log`、`service.log`
- `fps.csv`、`system_usage.csv`
- `driver_frame_timestamp.csv`、`frame_timestamps/*.csv`

`results/` 是运行产物，不应提交到 Git。

独立脚本的 `result.json` 缺失、格式错误或 `test_id` 不匹配时，Web UI 会将该任务
标记为失败。每个独立脚本的表单值按脚本分别保存在本机 UI 配置中。

## 目录结构

```text
auto_test_ws/
├── run_camera_auto_test.sh
├── run_camera_auto_test_ui.sh
├── src/
│   ├── orbbec_camera_auto_test/
│   │   ├── orbbec_camera_auto_test/
│   │   │   ├── checks/
│   │   │   ├── core/
│   │   │   ├── profile/
│   │   │   └── runners/
│   │   └── profiles/
│   │       ├── base/all_topics_services.yaml
│   │       ├── base/functional_required_interfaces.yaml
│   │       └── cameras/.../performance/   # 暂存的独立多相机配置
│   └── orbbec_camera_auto_test_ui/
└── results/
```

单相机功能测试读取统一接口目录和 Launch 必选接口表，性能测试仍使用统一运行时发现模型。多相机 Profile 暂时保留为独立能力，不出现在当前通用 Web UI 流程中。

## 验证

```bash
cd auto_test_ws
bash -n run_camera_auto_test.sh run_camera_auto_test_ui.sh
PYTHONPATH=src/orbbec_camera_auto_test:src/orbbec_camera_auto_test_ui \
python3 -m unittest discover -s src/orbbec_camera_auto_test/test -p 'test_*.py'
PYTHONPATH=src/orbbec_camera_auto_test:src/orbbec_camera_auto_test_ui \
python3 -m unittest discover -s src/orbbec_camera_auto_test_ui/test -p 'test_*.py'
```
