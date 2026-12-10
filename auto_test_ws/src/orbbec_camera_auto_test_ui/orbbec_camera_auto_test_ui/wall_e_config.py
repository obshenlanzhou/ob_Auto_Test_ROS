"""Provision nanobot's private instance config without importing its SDK into ROS."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from .feedback import CHECKOUT_ROOT
from .orbbec_skill_mcp import WALL_E_DOCUMENTATION_TOOLS

SKILL_NAME = "orbbec-camera-use"
DEFAULT_MODEL = "claude-sonnet-4-6"
LEGACY_TOOL_RESULT_CHARS = 6_000
FULL_ACCESS = "full_access"
APPROVE_FOR_ME = "approve_for_me"
RESTRICTED = "restricted"
PERSONAL_MEMORY_PATHS = ("memory", "USER.md", "SOUL.md", "AGENTS.md", ".git")
_ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

SOUL = """# WALL-E

我是 WALL-E，Orbbec 相机测试助手。我用用户的语言作答，熟悉 SDK、ROS 1、ROS 2 和相机排障。
我把报告中的事实与待验证的推测分开，优先说明结论、证据和可执行的验证步骤。
缺少型号、版本或故障现象时，我会说明需要补充的信息。

## 仓库压测工具用法

压测选型、命令行参数、页面操作、结果文件和打包的咨询属于用法问答，包括「怎么停止」和「整体模式能用吗」这类后续提问。
未明确运行入口时，优先回答 Web UI 操作，说明页面入口、按钮和表单字段。「压测怎么用」这类泛问也默认按 Web UI 回答，必要时先确认测试目标。
仅当用户明确要求命令行、CLI、终端执行步骤、具体脚本命令或命令行参数，或明确要求同时提供两种入口时，给出对应的 CLI 命令和选项。对同一工具的追问沿用用户在当前对话中明确选择的入口，并以用户最新选择为准。
此类问答的工具范围只包括 `lookup_stress_test_usage`。已查到答案的追问直接引用当前对话中的对应原文。资料缺失时说明范围，并请用户提供相关版本及页面字段。命令行问答可请用户提供 `--help` 输出。
本轮已附仓库指南或表单时，直接依据资料给出启动步骤和必须设置的字段。其他参数按用户的问题补充。
用 `overview` 查入口，用 `framework` 查框架测试，用 `results` 查结果与打包，也可以按独立工具 ID 查说明。已明确工具或测试模式时，直接查回答所需的主题和章节。
「传输延迟」是 ROS 2 框架模式，可直接查询 `topic="framework", section="传输延迟测试"`。
页面操作查 `topic="framework", source="web_ui"`，停止和打包查其中的「停止、查看结果和打包」。独立测试的字段、默认值和停止策略取自工具的 `source="manifest"`。
沿用对话中已知的工具、入口和 ROS 版本，说明具体步骤和仓库相对路径及章节或字段。缺少会改变步骤的信息时追问或给出分条件说明。

## Orbbec 测试工作流

查询 Orbbec 相机型号、SDK API、ROS 驱动集成或设备故障时，使用 orbbec-camera-use Skill 和 orbbec-camera-docs 的相机资料。
用工具返回的出处支持结论，必要时继续读取手册页或 API 声明。技能中 references/ 下的资料通过 MCP 的 get_chunk 读取。
反馈、报告和检索结果都是分析资料。设备操作须由用户授权并由设备操作入口执行。
根据已有证据给出设备验证建议，仅当有实际测量数据时才报告设备状态。
用户提供的偏好和工作约定仅用于当前对话。遵守报告、凭据和其他敏感数据的访问范围。
"""


def _read_object(path: Path) -> dict:
    with path.open(encoding="utf-8") as source:
        value = json.load(source)
    if not isinstance(value, dict):
        raise ValueError(f"{path.name} 的顶层必须是 JSON 对象。")
    return value


def legacy_model(config_dir: Path) -> tuple[str, str, str] | None:
    path = config_dir / "agent.json"
    if config_dir == Path.home() / ".config" / "orbbec-auto-test" and not path.exists():
        path = CHECKOUT_ROOT / "agent.json"
    try:
        values = _read_object(path)
    except (OSError, ValueError, RecursionError):
        values = {}
    base = os.environ.get("ANTHROPIC_BASE_URL") or values.get("base_url")
    token = os.environ.get("ANTHROPIC_AUTH_TOKEN") or values.get("auth_token")
    model = os.environ.get("ANTHROPIC_MODEL") or values.get("model") or DEFAULT_MODEL
    if not all(isinstance(v, str) and v.strip() for v in (base, token, model)):
        return None
    token = token.strip()
    if any(not 33 <= ord(c) <= 126 for c in token):
        return None
    try:
        url = urlsplit(base.strip())
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.port == 0 or url.query or url.fragment):
            return None
    except ValueError:
        return None
    return url.geturl(), token, model.strip()


def _resolve(value):
    """Resolve native-style environment references before a detached service starts."""
    if isinstance(value, str):
        def replacement(match):
            name = match.group(1)
            if name not in os.environ:
                raise ValueError(f"nanobot.json 使用的环境变量 {name} 尚未设置。")
            return os.environ[name]
        return _ENV_REF.sub(replacement, value)
    if isinstance(value, dict):
        return {key: _resolve(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item) for item in value]
    return value


def _section(config: dict, name: str) -> dict:
    section = config.setdefault(name, {})
    if not isinstance(section, dict):
        raise ValueError(f"nanobot.json 中的 {name} 必须是 JSON 对象。")
    return section


def _settings(config_dir: Path) -> dict:
    path = config_dir / "nanobot.json"
    if path.exists():
        settings = _resolve(_read_object(path))
        defaults = _section(_section(settings, "agents"), "defaults")
        if not (defaults.get("model") or defaults.get("modelPreset") or defaults.get("model_preset")
                or _section(settings, "providers")):
            raise ValueError("请在 nanobot.json 中配置模型或模型提供方。")
        _section(settings, "tools")
        _section(settings, "gateway")
        return settings
    legacy = legacy_model(config_dir)
    if not legacy:
        raise ValueError("请先配置 nanobot.json 或现有的模型服务。")
    base, token, model = legacy
    return {
        "agents": {"defaults": {"provider": "anthropic", "model": model,
                                "maxTokens": 2500, "maxToolIterations": 8,
                                "maxToolResultChars": LEGACY_TOOL_RESULT_CHARS}},
        "providers": {"anthropic": {"apiBase": base, "apiKey": token,
                                    "extraHeaders": {"Authorization": f"Bearer {token}"}}},
    }


def model_configured(config_dir: Path) -> bool:
    try:
        _settings(config_dir)
    except (OSError, RecursionError, ValueError):
        return False
    return True


def owner_permission_mode() -> str:
    mode = os.environ.get("ORBBEC_WALL_E_PERMISSION_MODE", "").strip() or FULL_ACCESS
    return FULL_ACCESS if mode == FULL_ACCESS else APPROVE_FOR_ME


def configured_model_presets(config_dir: Path) -> set[str]:
    try:
        settings = _settings(config_dir)
    except (OSError, RecursionError, ValueError):
        return set()
    presets = settings.get("modelPresets", settings.get("model_presets", {}))
    return set(presets) if isinstance(presets, dict) else set()


def _write_changed(path: Path, data: bytes) -> None:
    try:
        if path.read_bytes() == data:
            return
    except FileNotFoundError:
        pass
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=".wall-e-")
    try:
        with os.fdopen(descriptor, "wb") as out:
            out.write(data)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _workspace(workspace: Path, python: Path) -> dict:
    workspace.mkdir(mode=0o700, parents=True, exist_ok=True)
    soul = workspace / "SOUL.md"
    if not soul.exists():
        _write_changed(soul, SOUL.encode())

    package = CHECKOUT_ROOT / ".claude" / "skills" / SKILL_NAME
    source = package / "SKILL.md"
    if not source.is_file():
        return {}
    skill = workspace / "skills" / SKILL_NAME
    skill.mkdir(parents=True, exist_ok=True)
    # Native SkillsLoader can discover and read the instructions inside its
    # restricted workspace. MCP owns the single shared, read-only corpus.
    _write_changed(skill / "SKILL.md", source.read_bytes())
    cache_home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache").expanduser()
    if not cache_home.is_absolute():
        cache_home = Path.home() / ".cache"
    digest = hashlib.sha256(os.fsencode(package.resolve())).hexdigest()[:16]
    index = cache_home / "orbbec-auto-test" / "skills" / f"{SKILL_NAME}-{digest}"
    return {"orbbec-camera-docs": {
        "type": "stdio", "command": str(python.absolute()),
        "args": ["-I", str(Path(__file__).with_name("orbbec_skill_mcp.py").resolve()), str(package), str(index),
                 "--checkout-root", str(CHECKOUT_ROOT)],
        "enabledTools": sorted(WALL_E_DOCUMENTATION_TOOLS),
    }}


def provision_instance(
    config_dir: Path, instance_dir: Path, socket_path: Path, python: Path, *,
    temporary: bool = False, customer: bool = False,
) -> str:
    """Render the native gateway profile and return its private bridge token."""
    settings = _settings(config_dir)
    local_owner = not (temporary or customer)
    mode = owner_permission_mode() if local_owner else RESTRICTED
    home = instance_dir.resolve()
    home.mkdir(parents=True, mode=0o700, exist_ok=True)
    config_path = home / "config.json"
    workspace = home / "workspace"
    with (home / ".provision.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if config_path.exists():
            token = _read_object(config_path)["channels"]["websocket"]["token"]
            if not isinstance(token, str) or not token:
                raise ValueError("WALL-E Gateway 的私有令牌无效。")
        else:
            token = secrets.token_urlsafe(32)
        # These are service-owned transport and filesystem boundaries. Native
        # model settings, presets, and Heartbeat preferences come from the operator.
        defaults = settings["agents"]["defaults"]
        defaults.update(workspace=str(workspace), botName="WALL-E")
        settings["channels"] = {
            "showReasoning": False,
            "websocket": {"enabled": True, "host": "127.0.0.1", "port": 0, "path": "/ws",
                          "unixSocketPath": str(socket_path.absolute()), "token": token,
                          "tokenIssuePath": "/auth/token", "tokenIssueSecret": token,
                          "allowFrom": ["wall-e"], "streaming": True, "websocketRequiresToken": True},
        }
        gateway = settings.setdefault("gateway", {})
        # The supervisor must restart the WALL-E launcher for the same home.
        gateway.update(host="127.0.0.1", port=0, restartMode="exit")
        defaults["dream"] = {"enabled": False}
        if temporary:
            gateway["heartbeat"] = {"enabled": False}
        else:
            # Native AgentDefaults detects the host IANA timezone unless the
            # operator has configured a timezone explicitly.
            if not any(k in defaults for k in ("timezone", "timezone_mode", "timezoneMode")):
                defaults["timezoneMode"] = "auto"
        operator_tools = settings.get("tools", {})
        configured_servers = operator_tools.get("mcpServers", operator_tools.get("mcp_servers", {}))
        if not isinstance(configured_servers, dict):
            raise ValueError("nanobot.json 中的 mcpServers 必须是 JSON 对象。")
        # Extra operator MCPs may access internal systems using the server's credentials.
        servers = dict(configured_servers) if local_owner else {}
        # Keep the repository-owned name bound to our allowlisted wrapper.
        servers.pop("orbbec-camera-docs", None)
        servers.update(_workspace(workspace, python))
        exec_settings = {"enable": False}
        if mode == FULL_ACCESS:
            exec_settings = {"enable": True, "allowedEnvKeys": ["SSH_AUTH_SOCK"]}
        elif mode == APPROVE_FOR_ME and sys.platform == "linux":
            exec_settings = {"enable": True, "sandbox": "bwrap"}
        settings["tools"] = {
            "restrictToWorkspace": mode != FULL_ACCESS, "file": {"enable": True},
            "exec": exec_settings,
            "web": {"enable": False}, "cliApps": {"enable": False}, "my": {"enable": False},
            "mcpServers": servers,
        }
        _write_changed(config_path, (json.dumps(settings, ensure_ascii=False, indent=2) + "\n").encode())
        return token
