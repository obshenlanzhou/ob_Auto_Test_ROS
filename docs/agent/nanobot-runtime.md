# WALL-E 的 nanobot Gateway

## 架构与开发计划

WALL-E 使用 `nanobot-ai==0.4.2`。相机测试 Web UI 继续在原来的 ROS Python 下启动，宠物、反馈选择、聊天窗口和历史列表沿用现有界面。Gateway 和 WebSocket 客户端使用独立虚拟环境。[上游版本](https://github.com/HKUDS/nanobot/tree/v0.4.2)

Issue 工作台与 WALL-E 聊天共享模型配置和虚拟环境。反馈接收服务的单个后台 worker 从 SQLite 领取问题，通过 nanobot 的模型提供方完成分类、分析和草稿生成。本地只读检索根据分类阶段生成的关键词读取 Orbbec 知识库。反馈带有设备登录信息时，worker 先通过 SFTP 读取指定任务的输出和相机启动日志，再发起模型分析。首次 SSH 连接无需预先登记设备的主机密钥。采集状态和脱敏日志摘录可供分析，登录密码单独加密保存并在审核通过后删除。[自动取日志部署](../../auto_test_ws/README.md#自动获取测试日志)

上游 `AgentProgressHook` 提供 Agent Runner 的通用进度钩子。工作台直接在受限模型调用和只读工具的实际执行边界记录事件，并将事件关联到问题、执行批次和节点。SSE 的生命周期命名参考 AG-UI，回放游标为 SQLite 事件编号。运行流程和审核入口见[反馈服务](../../auto_test_ws/README.md#反馈服务)。[nanobot 0.4.2 进度钩子](https://github.com/HKUDS/nanobot/blob/v0.4.2/nanobot/agent/progress_hook.py) · [AG-UI 事件](https://docs.ag-ui.com/concepts/events)

| 层次 | 源码分析与实现决策 |
| --- | --- |
| 页面入口 | 浏览器向现有 `/api/agent/analyze/stream` 发请求。Web UI 校验本机来源、Cookie 和对话归属，筛选反馈字段，向页面发送 NDJSON。 |
| 进程间通信 | 服务端用隔离解释器运行轻量客户端，通过权限受限的 Unix 套接字取得短期凭证、建立 WebSocket。客户端按对话和本次请求 ID 接收原生事件，把生成的文字送回已有聊天气泡。 |
| 常驻 Runtime | 同一浏览器所有者的会话共用一个 Gateway，不同所有者使用各自的实例目录、长期记忆和任务队列。上游以工作区为记忆边界，单独的聊天 ID 只区分会话。 |
| 原生服务 | Gateway 启动原生 AgentLoop、模型路由、Skills、MCP、会话存储和 Cron。Dream 与 Heartbeat 使用同一原生调度器。WALL-E 提供人格初始内容、Orbbec 资料服务及工作区工具范围。 |
| 迁移和验收 | 原有 SQLite 继续负责浏览器归属、旧问答和已完成回复的离线缓存。新会话上下文及后台任务结果来自 Gateway。验收覆盖旧对话、原生工具往返、模型预设、定时投递、断线及重启恢复。 |

上游的 `nanobot/cli/gateway_runtime.py` 负责组装后台服务，`nanobot/channels/websocket/` 提供流式通道和会话接口。原生 `stream_end` 仅结束一段输出，一次工具调用后的下一段仍属于同一轮。启动器使用上游内部的 `_run_gateway` 装配工具注册表，因此固定版本。升级前需重跑 Gateway、工具和 WebSocket 协议回归。[Gateway 源码](https://github.com/HKUDS/nanobot/blob/v0.4.2/nanobot/cli/gateway_runtime.py) · [WebSocket 协议](https://github.com/HKUDS/nanobot/blob/v0.4.2/docs/websocket.md)

## 安装与模型

以下操作在服务器上执行。客户通过浏览器接入，由服务器统一运行模型客户端和 Gateway。在仓库根目录安装环境并启动本机管理 Web UI。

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

## 客户浏览器接入

在运行反馈服务的同一个操作系统用户下安装 WALL-E 并配置模型。反馈服务的 `--wall-e` 开关启用客户聊天页面及其 API。现有部署在原启动命令后追加这个参数并重启即可。首次部署可在仓库根目录运行下列命令。

```bash
./auto_test_ws/run_feedback_server.sh --host 0.0.0.0 --port 8765 --wall-e
```

将同一个聊天地址发给客户，默认是 `http://10.11.48.110:8765/wall-e`。凡是能访问这个内网或 VPN 地址的浏览器，打开后就能提问。若使用不同的地址，可在启动客户本地测试 UI 时设置 `ORBBEC_AGENT_PORTAL_URL`。未设置时会沿用 `ORBBEC_FEEDBACK_URL` 对应的主机及端口。

在客户电脑的本机测试 Web UI 点击 WALL-E，会在测试页面内展开浮动聊天框。测试工具优先使用本机配置的模型。本机助手不可用时，浏览器用 `agent_portal_url` 直接请求反馈服务的 `/api/agent/panel` 接口。反馈服务需要运行支持浮窗接口的版本。每个本机页面来源与反馈服务地址组合各自保留直连会话和聊天历史，独立 `/wall-e` 页面和旧版中转会话各有自己的历史。

客户聊天页使用随仓库发布的 WALL-E 动画。可拖动角色，或通过右键和「动作」按钮预览动画。角色会在等待回复、收到回复及发送失败时播放相应动作。

独立 `/wall-e` 页面通过 HttpOnly Cookie 自动识别浏览器，直连浮窗使用单独的会话令牌。保留站点数据并用同一浏览器配置文件再次打开时，可以继续对应的对话和个人记忆。不同浏览器配置文件分别使用各自的工作区，共用同一浏览器配置文件的人会看到相同的历史。第一次发送消息时才会启动对应的 nanobot Gateway。备份时同时保存对话数据目录、原生实例目录和用户配置目录。

客户可以粘贴自己的报告片段。管理员的反馈收件箱、模型凭据、附加 MCP 和 ROS 测试控制台仅供服务端使用。测试管理员继续在服务器上访问 `http://127.0.0.1:8000`。

## 客户机 SSH 控制

客户可以在服务端 `/wall-e` 聊天框上方点击「允许 WALL-E 控制本机」，打开客户机的本机授权窗口。也可以在本机 Web UI 的 WALL-E 对话框输入区开启授权。填写客户机 SSH 地址和运行 Web UI 的 Linux 用户登录密码后，使用反馈服务的浮动聊天框会自动关联设备。授权窗口也可将设备关联到发起授权的独立 HTTPS 聊天页。可以问“请查看这台测试机连接的 Orbbec USB 相机”，核对目标设备和操作后点击确认。SSH 由服务端发起，结果显示在对话里，客户可主动将结果放入聊天输入框。密码只用于建立此次 SSH 连接，聊天模型只收到可提议的操作。点击本机测试 Web UI 的「停止控制」即可撤销，重启后需要重新授权。

服务端和客户机需要通过内网或 VPN 直连。点击 SSH 地址旁的「自动获取」可填入本机地址和检测到的 SSH 端口，填入后可以修改。也可手动输入服务器能访问的 IPv4 或 IPv6 地址，默认端口为 22，可用 `192.0.2.10:2222` 或 `[2001:db8::10]:2222` 指定其他端口。服务端核对该地址与客户机直连 HTTPS 的源地址，使用测试工具自动读取的系统 SSH 主机公钥校验连接。客户机需要运行 OpenSSH，并允许当前 Linux 用户通过密码登录。

服务端需要在反馈服务的 Python 环境安装 `paramiko>=3.2` 并启用 HTTPS。客户机的浏览器和测试 Web UI 的 Python 环境都需要信任服务端证书。将客户机启动环境里的 `ORBBEC_AGENT_PORTAL_URL` 指向 HTTPS `/wall-e` 地址。现有 HTTP 地址仍可用于普通聊天。

```bash
./auto_test_ws/run_feedback_server.sh --host 0.0.0.0 --port 8765 --wall-e \
  --tls-cert /srv/wall-e/tls/cert.pem --tls-key /srv/wall-e/tls/key.pem
```

客户机支持查看系统状态和通过 `lsusb` 查看 Orbbec USB 相机。若客户机已有相机用户服务，启动测试 Web UI 前可将 `ORBBEC_WALL_E_CLIENT_CAMERA_SERVICE` 设为其 `systemd --user` 服务名，例如 `orbbec-camera.service`，启用查看和重启这一服务。正在执行的 SSH 操作会在停止控制时断开，已发送给系统服务管理器的重启请求仍可能完成。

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
- 本机管理页面和客户入口都按浏览器身份保存对话，清除站点数据会失去原身份。客户实例使用独立的 `customers/` 命名空间。本机无对话 ID 的 API 使用独立的临时实例。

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
