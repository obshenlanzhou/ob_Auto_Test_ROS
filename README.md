# Orbbec Camera Auto Test ROS

本仓库用于 Orbbec ROS 相机自动化测试，主要包含两类测试工具：

- `auto_test_ws/`：完整自动化测试工作区，包含功能测试、性能压测和 launch 重启出流测试。本地 Web UI 集成了 [WALL-E 相机测试助手](#wall-e-相机测试助手)。
- `standalone_test_scripts/`：可单独交付和运行的独立测试脚本，不依赖 `orbbec_camera_auto_test` 自动化测试框架。

## 仓库地址

- [GitHub 源仓库](https://github.com/obshenlanzhou/ob_Auto_Test_ROS)
- [Gitee 镜像](https://gitee.com/kong-yue1/ob_Auto_Test_ROS)

通过 HTTPS 克隆 Gitee 镜像。

```bash
git clone https://gitee.com/kong-yue1/ob_Auto_Test_ROS.git
```

## 文档入口

- 完整自动化测试工作区文档：[auto_test_ws/README.md](auto_test_ws/README.md)
- 独立测试脚本文档：[standalone_test_scripts/README.zh-CN.md](standalone_test_scripts/README.zh-CN.md)
- Standalone scripts English guide：[standalone_test_scripts/README.md](standalone_test_scripts/README.md)

## 目录结构

```text
ob_Auto_Test_ROS/
├── README.md
├── auto_test_ws/
│   ├── README.md
│   ├── run_camera_auto_test.sh
│   ├── run_camera_auto_test_ui.sh
│   ├── src/
│   └── results/                  # 运行时生成
└── standalone_test_scripts/
    ├── README.md
    ├── README.zh-CN.md
    ├── export_load_stress_test/
    │   └── results/              # 运行时生成
    ├── firmware_update_stress_test/
    │   └── results/              # 运行时生成
    ├── image_receive_stats_test/
    ├── launch_param_load_stress/
    │   └── results/              # 运行时生成
    ├── launch_restart_stream_check/
    │   └── results/              # 运行时生成
    └── preset_upgrade_stress_test/
        └── results/              # 运行时生成
```

## 快速入口

进入完整自动化测试工作区：

```bash
cd "$HOME/ORBBEC/ob_Auto_Test_ROS/auto_test_ws"
```

运行命令行测试：

```bash
./run_camera_auto_test.sh --help
```

启动本地 Web UI：

```bash
./run_camera_auto_test_ui.sh
```

浏览器访问：

```text
http://127.0.0.1:8000
```

页面顶部可在“自动化框架”和“独立脚本”之间切换；独立脚本入口也可直接访问
`http://127.0.0.1:8000/?workspace=standalone`。两类任务共用实时日志和历史结果。

运行独立测试脚本：

```bash
cd "$HOME/ORBBEC/ob_Auto_Test_ROS/standalone_test_scripts"
python3 ./launch_restart_stream_check/launch_restart_stream_check.py --help
```

更多独立脚本入口见 [standalone_test_scripts/README.zh-CN.md](standalone_test_scripts/README.zh-CN.md)。

## WALL-E 相机测试助手

**点击 WALL-E 就能提问。** 在能访问服务器的内网或 VPN 中，直接打开 [WALL-E 聊天页面](http://10.11.48.110:8765/wall-e)。已有本地测试 Web UI 的客户也可以点击右下角的 WALL-E。客户只需浏览器，nanobot、模型和 Orbbec 资料服务由管理员统一配置。

可以让 WALL-E 查相机手册、解读你提供的报告片段，并给出下一步验证建议。回答会逐步显示。浏览器通过 Cookie 识别自己的对话和记忆，下次在同一浏览器打开还可以继续追问。换浏览器或清除站点数据后会获得新的身份。相机操作和测试任务仍由你在测试页面发起。

| 你想做什么 | 在 WALL-E 中怎么做 |
| --- | --- |
| 查相机手册或 SDK API | 直接提问，或输入 `/orbbec-camera-use 如何查询相机支持的深度流分辨率？请给出 SDK 接口和出处。` 助手可通过 Orbbec Skill 的 8 个只读 MCP 工具检索本地资料，再根据查到的原文回答。 |
| 分析一次失败的测试 | 客户可以把自己的报告片段贴进对话，问“报告里哪条证据最能解释这次掉帧？”管理员在服务器本机的测试页面还可以通过「关联反馈」选择记录，将任务信息和 `summary.md` 随问题发送给模型。 |
| 授权 WALL-E 排查客户机 | 在客户机测试 Web UI 点击「允许 WALL-E 控制本机」，填写 SSH 地址和登录密码，再打开授权对话。确认 WALL-E 提出的操作后，服务端通过 SSH 执行。点击「停止控制」即可撤销。[客户机 SSH 控制说明](docs/agent/nanobot-runtime.md#客户机-ssh-控制) |
| 下次排查时复用经验 | 将验证结果补充在对话里即可。Dream 默认每两小时检查新的会话摘要，可以主动把有依据的经验写入长期记忆。同一浏览器新开的对话能继续使用这些记忆。输入 `/dream-log` 可查看最近的整理结果。 |
| 设置提醒或周期检查 | 在目标对话里说“明早九点提醒我复查掉帧报告”。定时任务会把提醒发回该对话。需要周期检查时，把事项写入工作区 `HEARTBEAT.md` 的 `## Active Tasks` 小节。只要 Gateway 在运行，关闭浏览器后这些任务仍可执行。 |

WALL-E 直接使用 nanobot 的原生 Agent Loop 来调用模型和工具。项目在 `SOUL.md` 中定义 Orbbec 测试助手的人格，nanobot 在对话时加载它和工作区记忆。Web UI 通过本机 Unix 套接字上的 WebSocket 连接独立 Gateway，ROS 1 和 ROS 2 继续使用各自的 Python 环境。

**由服务器管理员部署**

1. 在服务器的仓库根目录运行 `./auto_test_ws/install_wall_e.sh`，将 `nanobot-ai==0.4.2` 安装到独立的 Python 虚拟环境。
2. 在用户配置目录（默认 `~/.config/orbbec-auto-test/`）的 `agent.json` 中填写模型服务地址和凭据，已有配置或 `ANTHROPIC_*` 环境变量可继续使用。需要切换模型时，在同目录的 `nanobot.json` 中添加预设，再在聊天里输入 `/model`。[模型配置说明](docs/agent/nanobot-runtime.md#安装与模型) · [多模型示例](docs/agent/models.example.json)
3. 用 `./auto_test_ws/run_feedback_server.sh --host 0.0.0.0 --port 8765 --wall-e` 启动客户聊天和反馈服务。已有反馈服务时，在它的启动参数中加 `--wall-e` 并重启。
4. 把同一个聊天地址发给客户即可。如果服务器地址或端口有变化，请更新客户测试页面的入口地址。[客户服务部署说明](docs/agent/nanobot-runtime.md#客户浏览器接入)

服务器本机继续通过 `./auto_test_ws/run_camera_auto_test_ui.sh` 启动测试控制台，在 `http://127.0.0.1:8000` 查看反馈或管理测试。

## Web UI 在线更新

在本机 Web UI 顶部打开「在线更新」，点击「检查更新」查看当前提交和远端最新提交。
点击「更新并重启」后，工具会快进更新，重启 Web UI 并自动刷新页面。

- **Git 克隆版**跟踪当前分支的上游。直接从 GitHub 克隆时默认检查 GitHub，从 Gitee 镜像克隆时默认检查 Gitee。
- **ZIP 解压版**在首次启动时从 Gitee 识别 `main` 上对应的提交。匹配后只补齐 `.git`，保留解压目录、测试配置和结果。初始化失败时，可在弹窗点击「检查更新」重试。

通过启动脚本在 Ubuntu 等提供 `apt-get` 的系统上运行时，如果缺少 Git，终端会先询问是否安装。更新需要工作区干净、分支可快进，以及当前测试和结果打包已结束。

## Web UI 问题反馈

在 Web UI 顶部打开「问题反馈」，选择「工具优化建议」或「测试问题反馈」后填写内容。反馈由公司内网服务器接收，保存成功后会显示编号。通过公司内网或 VPN 也可以直接打开反馈服务器的 `/feedback` 页面。部署和客户端配置见[反馈服务](auto_test_ws/README.md#反馈服务)。

新问题自动进入 Agent 只读分析队列。提交人可通过回执链接查看执行进度、分析报告和回复草稿，按需补充信息。管理员在反馈服务器本机打开「问题反馈」→「Issue 工作台」，可以查看全局队列、检查各节点的工具调用与依据，并确认最终结果。

## 适用场景

- 需要完整测试流程、结果归档、Web UI 或 ROS package 方式运行时，使用 [auto_test_ws](auto_test_ws/README.md)。
- 需要把单个测试脚本交给客户、现场快速验证时，使用 [standalone_test_scripts](standalone_test_scripts/README.zh-CN.md)。
