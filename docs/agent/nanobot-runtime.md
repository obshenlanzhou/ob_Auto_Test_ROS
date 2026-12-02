# WALL-E 的 nanobot Gateway

## 架构与开发计划

WALL-E 使用 `nanobot-ai==0.4.2`。相机测试 Web UI 继续在原来的 ROS Python 下启动，宠物、反馈选择、聊天窗口和历史列表沿用现有界面。Gateway 和 WebSocket 客户端使用独立虚拟环境。[上游版本](https://github.com/HKUDS/nanobot/tree/v0.4.2)

| 层次 | 源码分析与实现决策 |
| --- | --- |
| 页面入口 | 浏览器向现有 `/api/agent/analyze/stream` 发请求。Web UI 校验本机来源、Cookie 和对话归属，筛选反馈字段，向页面发送 NDJSON。 |
| 进程间通信 | 服务端用隔离解释器运行轻量客户端，通过权限受限的 Unix 套接字取得短期凭证、建立 WebSocket。客户端按对话和本次请求 ID 接收原生事件，把生成的文字送回已有聊天气泡。 |
| 常驻 Runtime | 同一浏览器所有者的会话共用一个 Gateway，不同所有者使用各自的实例目录、长期记忆和任务队列。上游以工作区为记忆边界，单独的聊天 ID 只区分会话。 |
| 原生服务 | Gateway 启动原生 AgentLoop、模型路由、Skills、MCP、会话存储和 Cron。Dream 与 Heartbeat 使用同一原生调度器。WALL-E 提供人格初始内容、Orbbec 资料服务及工作区工具范围。 |
| 迁移和验收 | 原有 SQLite 继续负责浏览器归属、旧问答和已完成回复的离线缓存。新会话上下文及后台任务结果来自 Gateway。验收覆盖旧对话、原生工具往返、模型预设、定时投递、断线及重启恢复。 |

上游的 `nanobot/cli/gateway_runtime.py` 负责组装后台服务，`nanobot/channels/websocket/` 提供流式通道和会话接口。原生 `stream_end` 仅结束一段输出，一次工具调用后的下一段仍属于同一轮。启动器使用上游内部的 `_run_gateway` 装配工具注册表，因此固定版本。升级前需重跑 Gateway、工具和 WebSocket 协议回归。[Gateway 源码](https://github.com/HKUDS/nanobot/blob/v0.4.2/nanobot/cli/gateway_runtime.py) · [WebSocket 协议](https://github.com/HKUDS/nanobot/blob/v0.4.2/docs/websocket.md)

## 安装与模型

在仓库根目录安装环境并启动 Web UI。

```bash
./auto_test_ws/install_wall_e.sh
./auto_test_ws/run_camera_auto_test_ui.sh
```

安装脚本为当前用户建立 `${XDG_CONFIG_HOME:-$HOME/.config}/orbbec-auto-test/nanobot-venv`。有 `uv` 时默认选择 Python 3.12，也可以向脚本传入 Python 3.11+ 解释器路径。已有独立环境可用 `ORBBEC_NANOBOT_PYTHON` 指定解释器。运行 Web UI 的用户需要能访问该环境。

**单模型。** 已有的 `agent.json` 和 `ANTHROPIC_BASE_URL`、`ANTHROPIC_AUTH_TOKEN`、`ANTHROPIC_MODEL` 可以直接使用。首次配置时，在 `${XDG_CONFIG_HOME:-$HOME/.config}/orbbec-auto-test/agent.json` 中填写自己的 Anthropic 兼容服务地址、凭据和模型 ID，将文件权限设为 `600`。Web UI 进程的同名环境变量优先于文件。

```json
{
  "base_url": "https://your-model-service.example",
  "auth_token": "<服务端令牌>",
  "model": "<模型 ID>"
}
```

**多模型。** 将示例复制为同一配置目录下的 `nanobot.json`，保留需要的 Provider 和预设，为其中的环境变量提供值。此文件存在时优先于旧配置，服务端支持解析 `${变量名}`。默认模型由 `agents.defaults.modelPreset` 指定。在对话输入 `/model` 可列出预设，输入 `/model local` 可为当前对话选择示例中的第二个模型。需要故障回退时，可以将已有预设名加入 `agents.defaults.fallbackModels`。模型密钥只保存在服务端。[配置示例](models.example.json) · [上游模型配置](https://github.com/HKUDS/nanobot/blob/v0.4.2/docs/configuration.md)

## 在聊天窗口使用

| 能力 | 使用方式 |
| --- | --- |
| 相机 Skill 与 MCP | 直接问相机问题，或输入 `/orbbec-camera-use` 加问题。WALL-E 将原有快捷指令映射为原生 Skill 调用，本地 MCP 提供手册页、SDK API 和资料段落等 8 个查询工具。资料库仍使用仓库中的原件。 |
| 人格与长期记忆 | `workspace/SOUL.md` 定义人格，`USER.md` 记录用户偏好，`memory/MEMORY.md` 和 `memory/wiki/` 保存长期知识。同一浏览器所有者新建的对话可使用这些资料。 |
| 压缩与 Dream | `/compact` 汇总当前会话，`/dream` 处理待整理的历史摘要，`/dream-log` 查看最近记忆变更。默认每两小时检查一次。没有新摘要时，Dream 无需请求模型。 |
| Heartbeat | 在实例的 `workspace/HEARTBEAT.md` 的 `## Active Tasks` 小节中列出检查事项。默认每 30 分钟检查一次。空清单会跳过，有需要通知的结果时，原生服务投递到近期活跃会话。 |
| 定时任务 | 在目标对话中说“明天上午九点提醒我检查 Gemini 305 的测试报告”。原生 Cron 保存任务并在 Gateway 运行期间执行。面板打开时定期读取新消息，离线期间完成的投递可在重新打开历史时查看。 |
| 报告分析 | 关联反馈会带入描述、任务与报告正文。超长报告保留首尾，同步受原生通道单条消息 64 KiB 的 UTF-8 字节上限约束。原生命令单独发送，需要结合报告分析时使用普通问题。 |

Heartbeat 和 Cron 按配置的时区调度。Gateway 停止期间错过的触发时间遵循上游语义，重启后从下一次有效触发时间继续。工作区工具可用于记忆文件，相机知识查询通过只读 MCP 进行。[原生记忆](https://github.com/HKUDS/nanobot/blob/v0.4.2/docs/memory.md) · [原生自动化](https://github.com/HKUDS/nanobot/blob/v0.4.2/docs/automations.md)

## 进程与数据目录

首次向一个新所有者的会话发送消息时，服务端准备该所有者的专用实例。启用用户级 systemd 的安装使用 `wall-e-nanobot@.service` 模板管理 Gateway。关闭浏览器和重启 Web UI 后，Gateway 仍独立运行。无用户级 systemd 时使用独立后台进程，也可以设置 `ORBBEC_NANOBOT_SERVICE_MODE=standalone` 选择该模式。

- 浏览器对话索引和离线缓存默认在仓库的 `.wall-e/conversations.sqlite3`。升级前的可见问答仍可查看，首次继续普通问答时会在通道预算内带入近期旧对话。Gateway 接管后使用自己的会话上下文。
- 默认仓库内的数据目录对应的 Gateway 状态位于 `${XDG_STATE_HOME:-$HOME/.local/state}/orbbec-auto-test/nanobot/<数据目录摘要>/owners/<所有者摘要>/`。这样 Dream 的记忆版本库独立于项目 Git。若 `ORBBEC_AGENT_DATA_DIR` 指向 Git 工作树外的目录，默认使用其 `nanobot/` 子目录。
- `ORBBEC_NANOBOT_STATE_DIR` 可显式指定原生实例的父目录。实例内的 `config.json` 由服务端生成。模型在共用的 `nanobot.json` 中配置。实例的 `workspace/` 保存人格和记忆，`workspace/cron/jobs.json` 保存任务，`sessions/` 保存原生会话。备份时同时保存 SQLite 和完整实例目录。
- 已保存的聊天服从浏览器 Cookie 归属。无对话 ID 的 API 使用独立的临时实例与原生临时聊天。清除浏览器站点数据会失去原所有者身份。

可以用 systemd 查看指定实例的状态和日志，也可以单独重启它。

```bash
systemctl --user list-units 'wall-e-nanobot@*.service'
# instance_home 为该所有者的实例目录绝对路径
unit=$(systemd-escape --path --template=wall-e-nanobot@.service "$instance_home")
systemctl --user status "$unit"
journalctl --user -u "$unit" -n 50
systemctl --user restart "$unit"
```

独立后台模式可使用隔离环境的原生命令 `nanobot --home "$instance_home" gateway status` 和 `gateway stop`，日志写入实例内的 `gateway.log`。需要调整启动时读取的 Heartbeat、Dream 或 MCP 配置时，保存共享配置、发起一次对话以生成实例配置，然后在该实例任务空闲时重启 Gateway。

若要停用已不用的浏览器实例，可执行 `systemctl --user disable --now "$unit"`。该所有者下次在 WALL-E 中提问时会重新启动它。
