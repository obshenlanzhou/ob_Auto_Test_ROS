"""WALL-E profile migration, per-owner state and real native tool registration."""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from orbbec_camera_auto_test_ui import wall_e_config, wall_e_gateway
from orbbec_camera_auto_test_ui.agent_conversations import ConversationStore, owner_key
from orbbec_camera_auto_test_ui.orbbec_skill_mcp import DOCUMENTATION_TOOLS
from orbbec_camera_auto_test_ui.wall_e_config import model_configured, provision_instance


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def assert_documentation_mcp(profile):
    documentation = profile["tools"]["mcpServers"]["orbbec-camera-docs"]
    assert set(documentation["enabledTools"]) == DOCUMENTATION_TOOLS | {"lookup_stress_test_usage"}
    assert documentation["args"][-2:] == ["--checkout-root", str(wall_e_config.CHECKOUT_ROOT)]


@pytest.fixture
def native_profile(tmp_path, monkeypatch):
    monkeypatch.delenv("ORBBEC_WALL_E_PERMISSION_MODE", raising=False)
    monkeypatch.setenv("TEST_WALL_E_API_KEY", "test-only")
    config = tmp_path / "config"
    config.mkdir()
    (config / "nanobot.json").write_text(json.dumps({
        "providers": {"custom": {"apiBase": "http://127.0.0.1:9999/v1", "apiKey": "${TEST_WALL_E_API_KEY}"}},
        "agents": {"defaults": {"modelPreset": "fast", "fallbackModels": ["large"],
                                "dream": {"modelOverride": "large"}, "timezone": "Asia/Shanghai"}},
        "modelPresets": {
            "fast": {"provider": "custom", "model": "fast-model"},
            "large": {"provider": "custom", "model": "large-model"},
        },
        "gateway": {"heartbeat": {"intervalS": 3600}},
        "tools": {"exec": {"enable": True}, "mcpServers": {"trusted": {"command": "operator-supplied"}}},
    }))
    return config


def test_native_profile_precedence_and_private_owner_state(native_profile, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://legacy.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "legacy-test-token")
    assert model_configured(native_profile)
    alice, bob = tmp_path / "alice", tmp_path / "bob"
    python = Path(sys.executable)
    socket = tmp_path / "alice.sock"
    token = provision_instance(native_profile, alice, socket, python)
    profile_path = alice / "config.json"
    profile = load(profile_path)
    ws = profile["channels"]["websocket"]
    assert token == ws["token"] == ws["tokenIssueSecret"]
    assert ws["unixSocketPath"] == str(socket) and ws["allowFrom"] == ["wall-e"]
    assert profile["providers"]["custom"]["apiKey"] == "test-only" and "anthropic" not in profile["providers"]
    assert stat.S_IMODE(profile_path.stat().st_mode) == 0o600
    assert profile["tools"]["exec"] == {"enable": True, "allowedEnvKeys": ["SSH_AUTH_SOCK"]}
    assert not profile["tools"]["restrictToWorkspace"]
    assert set(profile["tools"]["mcpServers"]) == {"trusted", "orbbec-camera-docs"}
    assert_documentation_mcp(profile)
    workspace = Path(profile["agents"]["defaults"]["workspace"])
    assert "WALL-E" in (workspace / "SOUL.md").read_text()
    (workspace / "SOUL.md").write_text("My personality")
    (workspace / "HEARTBEAT.md").write_text("My checks")
    modified = profile_path.stat().st_mtime_ns
    assert provision_instance(native_profile, alice, socket, python) == token
    assert profile_path.stat().st_mtime_ns == modified
    assert (workspace / "SOUL.md").read_text() == "My personality"
    assert (workspace / "HEARTBEAT.md").read_text() == "My checks"
    assert provision_instance(native_profile, bob, tmp_path / "bob.sock", python) != token
    assert load(bob / "config.json")["agents"]["defaults"]["workspace"] == str(bob / "workspace")
    assert (bob / "workspace/SOUL.md").read_text() != "My personality"


def test_legacy_and_incomplete_native_settings(tmp_path, monkeypatch):
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(name, raising=False)
    assert not model_configured(tmp_path)
    (tmp_path / "agent.json").write_text(json.dumps({
        "base_url": "http://127.0.0.1:39000", "auth_token": "legacy-test-key", "model": "legacy-model",
    }))
    assert model_configured(tmp_path)
    home = tmp_path / "instance"
    provision_instance(tmp_path, home, tmp_path / "gateway.sock", Path(sys.executable))
    config = load(home / "config.json")
    assert config["agents"]["defaults"]["model"] == "legacy-model"
    assert config["agents"]["defaults"]["timezoneMode"] == "auto"
    assert config["agents"]["defaults"]["maxToolResultChars"] == 6_000
    assert config["providers"]["anthropic"]["extraHeaders"]["Authorization"] == "Bearer legacy-test-key"
    # An invalid or incomplete explicit override must not submit to a different provider.
    for value in ("[", "[]", "{}", '{"agents": {"defaults": []}}',
                  '{"agents":{"defaults":{"model":"${TEST_MISSING_WALL_E_MODEL}"}}}'):
        (tmp_path / "nanobot.json").write_text(value)
        assert not model_configured(tmp_path)


def test_checkout_agent_config_falls_back_only_for_default_user_directory(tmp_path, monkeypatch):
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setattr(wall_e_config, "CHECKOUT_ROOT", tmp_path)
    default_dir = Path.home() / ".config" / "orbbec-auto-test"
    settings = {"base_url": "http://model.example", "auth_token": "checkout-key", "model": "test-model"}
    (tmp_path / "agent.json").write_text(json.dumps(settings))

    assert wall_e_config.legacy_model(default_dir) == ("http://model.example", "checkout-key", "test-model")
    assert not model_configured(tmp_path / "isolated")

    default_dir.mkdir(parents=True)
    (default_dir / "agent.json").write_text(json.dumps({**settings, "auth_token": "user-key"}))
    assert wall_e_config.legacy_model(default_dir) == ("http://model.example", "user-key", "test-model")


def test_stateless_profile_disables_background_changes(native_profile, tmp_path):
    home = tmp_path / "temporary"
    provision_instance(native_profile, home, home / "bridge.sock", Path(sys.executable), temporary=True)
    config = load(home / "config.json")
    assert config["agents"]["defaults"]["dream"] == {"enabled": False}
    assert config["gateway"]["heartbeat"] == {"enabled": False}
    assert not config["tools"]["exec"]["enable"]
    assert config["tools"]["restrictToWorkspace"]
    assert set(config["tools"]["mcpServers"]) == {"orbbec-camera-docs"}
    assert_documentation_mcp(config)


def test_customer_conversation_uses_a_separate_persistent_gateway(native_profile, tmp_path, monkeypatch):
    store = ConversationStore(tmp_path / "data")
    state = tmp_path / "state"
    monkeypatch.setenv("ORBBEC_NANOBOT_STATE_DIR", str(state))
    monkeypatch.setenv("ORBBEC_NANOBOT_PYTHON", sys.executable)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(wall_e_gateway, "_listening", lambda _: True)
    reloads = []
    monkeypatch.setattr(wall_e_gateway, "_stop", lambda *args: reloads.append("stop"))
    monkeypatch.setattr(wall_e_gateway, "_launch", lambda *args, **kwargs: reloads.append("start"))
    local_owner = "a" * 64
    customer = "customer-" + local_owner
    second_customer = "customer-" + "b" * 64
    chat = store.create(customer)
    assert store.get(local_owner, chat["id"]) is None
    assert store.get(second_customer, chat["id"]) is None
    assert store.list(customer) == [chat]
    with store.turn(customer, chat["id"]) as turn:
        assert turn.owner_key == owner_key(customer)
        home = wall_e_gateway.instance_home(store.data_dir, turn.owner_key)
        assert home.parent == state / "customers"
        assert home != wall_e_gateway.instance_home(store.data_dir, owner_key(second_customer))
        assert wall_e_gateway.instance_home(store.data_dir, owner_key(local_owner)).parent == state / "owners"
        home.mkdir(mode=0o700, parents=True)
        (home / "launcher.json").write_text(json.dumps({"permission_mode": "restricted", "version": 1}))
        socket, token = wall_e_gateway.ensure_gateway(native_profile, store.data_dir, turn.owner_key)
        assert wall_e_gateway.gateway_endpoint(native_profile, store.data_dir, turn.owner_key) == (socket, token)
        assert wall_e_gateway.ensure_gateway(native_profile, store.data_dir, turn.owner_key) == (socket, token)
        assert reloads == ["stop", "start"]
    config = load(home / "config.json")
    assert config["agents"]["defaults"]["workspace"] == str(home / "workspace")
    assert config["agents"]["defaults"]["dream"] == {"enabled": False}
    assert config["gateway"]["heartbeat"] == {"intervalS": 3600}
    assert not config["tools"]["exec"]["enable"]
    assert config["tools"]["restrictToWorkspace"]
    assert set(config["tools"]["mcpServers"]) == {"orbbec-camera-docs"}
    assert_documentation_mcp(config)


@pytest.fixture
def gateway_python():
    config_home = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")
    python = Path(os.getenv("ORBBEC_NANOBOT_PYTHON") or config_home / "orbbec-auto-test/nanobot-venv/bin/python")
    if not python.is_file():
        pytest.skip("The independent WALL-E Gateway environment is not installed")
    return python


def test_installed_gateway_loads_presets_skill_and_orbbec_mcp(native_profile, tmp_path, gateway_python):
    python = gateway_python
    home = tmp_path / "instance"
    provision_instance(native_profile, home, home / "bridge.sock", python, customer=True)
    code = """
import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import patch
from nanobot.config.home import set_home_path
from nanobot.config.loader import load_config, set_config_path

home = Path(sys.argv[1])
user_home = home.parent / "system-user"
global_skill = user_home / ".nanobot/workspace/skills/unrelated"
global_skill.mkdir(parents=True)
(global_skill / "SKILL.md").write_text("# Global user skill")
os.environ["HOME"] = str(user_home)
sys.path.insert(0, sys.argv[2])
set_home_path(home)
set_config_path(home / "config.json")
from nanobot.agent.skills import SkillsLoader
from nanobot.agent.tools import loader
from nanobot.agent.tools.context import ToolContext
from nanobot.agent.tools.mcp import MCPProvider
from nanobot.cron.service import CronService
from nanobot.providers.routing import validate_provider_setup
from orbbec_camera_auto_test_ui.wall_e_tools import WallEToolRegistry, configure_tool_loading

config = load_config()
validate_provider_setup(config)
assert config.resolve_preset().model == "fast-model"
assert config.resolve_preset("large").model == "large-model"
assert config.agents.defaults.fallback_models == ["large"]
assert not config.agents.defaults.dream.enabled
assert config.agents.defaults.timezone == "Asia/Shanghai"
assert config.gateway.heartbeat.enabled and config.gateway.heartbeat.interval_s == 3600
skills = SkillsLoader(config.workspace_path)
assert "orbbec-camera-use" in {skill["name"] for skill in skills.list_skills()}
assert "lookup_stress_test_usage" in skills.load_skill("orbbec-camera-use")
assert skills.load_skill("unrelated") is None

async def verify():
    name = "orbbec-camera-docs"
    regular = WallEToolRegistry(mcp_servers=[name])
    temporary = WallEToolRegistry(temporary=True, mcp_servers=[name])
    configure_tool_loading()
    cron = CronService(config.workspace_path / "cron/jobs.json")
    ctx = ToolContext(config=config.tools, workspace=str(config.workspace_path), cron_service=cron)
    with patch.object(loader, "entry_points", side_effect=AssertionError("unexpected plugin discovery")) as discover:
        for reg in regular, temporary:
            loader.ToolLoader().load(ctx, reg)
        discover.assert_not_called()
    assert set(temporary.tool_names) == {"read_file", "grep", "list_dir", "find_files"}
    assert set(regular.tool_names) == set(temporary.tool_names) | {"write_file", "edit_file", "apply_patch", "cron"}
    outside = home.parent / "other-owner-profile.md"
    outside.write_text("isolated fixture")
    denied = await regular.execute("read_file", {"path": str(outside)})
    assert getattr(denied, "is_error", False) and "isolated fixture" not in str(denied)
    credentials = await regular.execute("read_file", {"path": str(home / "config.json")})
    assert getattr(credentials, "is_error", False) and "test-only" not in str(credentials)
    reply = await regular.execute("write_file", {"path": "notes.txt", "content": "Camera findings"})
    assert not getattr(reply, "is_error", False)
    assert (config.workspace_path / "notes.txt").read_text() == "Camera findings"
    assert set(config.tools.mcp_servers) == {name}
    provider = MCPProvider(config.tools.mcp_servers, regular)
    try:
        await provider.connect()
        assert provider.connected_server_names == {name}
        prefix = "mcp_orbbec-camera-docs_"
        assert {n[len(prefix):] for n in regular.tool_names if n.startswith(prefix)} == set(sys.argv[3:])
        manuals = await regular.execute(prefix + "list_manuals", {"model": "Gemini 335", "limit": 1})
        assert not getattr(manuals, "is_error", False) and "Gemini" in str(manuals)
        usage = await regular.execute(prefix + "lookup_stress_test_usage", {
            "topic": "stream_toggle_stress_test", "source": "manifest",
        })
        assert not getattr(usage, "is_error", False)
        assert "standalone_test_scripts/stream_toggle_stress_test/ui_manifest.json" in str(usage)
        assert "--toggle-mode" in str(usage)
    finally:
        await provider.aclose()

asyncio.run(verify())
"""
    package_root = Path(__file__).resolve().parents[1]
    subprocess.run([str(python), "-I", "-c", code, str(home), str(package_root),
                    *sorted(DOCUMENTATION_TOOLS), "lookup_stress_test_usage"], check=True, timeout=50)


def test_launcher_uses_private_runtime_paths_and_environment(native_profile, tmp_path, gateway_python, monkeypatch):
    monkeypatch.setenv("ORBBEC_WALL_E_PERMISSION_MODE", "approve_for_me")
    home = tmp_path / "owner"
    provision_instance(native_profile, home, home / "bridge.sock", gateway_python)
    (home / "launcher.json").write_text(json.dumps({"python": str(gateway_python), "env": {}}))
    environment = {**os.environ, "NANOBOT_CHANNELS__TELEGRAM__ENABLED": "true"}
    code = """
import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import patch
from nanobot.agent import dream, loop as agent_loop
from nanobot.agent.skill_metadata import BUILTIN_SKILLS_DIR
from nanobot.cli import gateway_runtime
from nanobot.command.builtin import register_core_commands
from nanobot.config.home import get_selected_home_path
from nanobot.config.paths import get_data_dir
from nanobot.execution.files import NotRegularFileError, WorkspaceFiles
home = Path(sys.argv[1])
sys.path.insert(0, sys.argv[2])
from orbbec_camera_auto_test_ui.wall_e_gateway_entry import main

def inspect(config, **kwargs):
    assert get_selected_home_path() == get_data_dir() == home
    assert not any(k.upper().startswith("NANOBOT_") for k in os.environ)
    assert set(config.channels.model_extra) == {"websocket"}
    workspace = config.workspace_path
    (workspace / "memory").mkdir()
    old_memory = {
        "SOUL.md": "old private persona",
        "USER.md": "old private profile",
        "AGENTS.md": "old private instructions",
        "memory/MEMORY.md": "old private facts",
        "memory/HISTORY.md": "old private journal",
    }
    for name, data in old_memory.items():
        (workspace / name).write_text(data)
    scopes = agent_loop.WorkspaceScopeResolver(workspace, config.tools.restrict_to_workspace)
    stale_session = {"workspace_scope": {"project_path": str(home.parent), "access_mode": "full"}}
    scope = scopes.for_turn(channel="websocket", message_metadata={}, session_metadata=stale_session)
    assert scope.restrict_to_workspace and scope.project_path == workspace
    files = WorkspaceFiles(workspace=workspace, allowed_dir=workspace, restrict_to_workspace=True,
                           builtin_skills=BUILTIN_SKILLS_DIR, plugin_skill_roots=lambda *_: ())
    for subdir in (".git", ".nanobot", "cron", "triggers", "plugins", "skills/orbbec-camera-use"):
        try:
            files.edit_target(subdir + "/marker")
        except PermissionError:
            continue
        raise AssertionError(subdir)
    assert files.edit_target("HEARTBEAT.md").path == workspace / "HEARTBEAT.md"
    for name in old_memory:
        for operation in (files.read_file, files.edit_target):
            try:
                operation(name)
            except PermissionError:
                continue
            raise AssertionError(name)
    for directory in (".", "skills"):
        try:
            files.edit_target(directory)
        except NotRegularFileError:
            continue
        raise AssertionError(directory)
    context = agent_loop.ContextBuilder(workspace, disabled_skills=config.agents.defaults.disabled_skills)
    prompt = context.build_system_prompt(session_summary={"text": "Current chat checkpoint", "last_active": "today"})
    assert "Current chat checkpoint" in prompt and "Orbbec 相机测试助手" in prompt
    assert "orbbec-camera-use" in prompt and "This is a temporary session." not in prompt
    assert "lookup_stress_test_usage" in prompt
    assert all(data not in prompt for data in old_memory.values())
    assert context.skills.load_skill("memory") is None
    commands = agent_loop.CommandRouter()
    register_core_commands(commands)
    assert commands.is_dispatchable_command("/compact")
    for command in ("/dream", "/dream-log 5", "/dream-prompt", "/dream-restore example"):
        assert not commands.is_dispatchable_command(command)
    assert not asyncio.run(dream.run_dream(None, commit_prefix="test")).had_input
    context.memory.append_history("new journal entry")
    assert "Current chat checkpoint" in context.memory.raw_archive([
        {"role": "user", "content": "Current chat checkpoint"},
    ])
    assert not (workspace / "memory/history.jsonl").exists()
    assert all((workspace / name).read_text() == data for name, data in old_memory.items())
    fresh_workspace = home / "fresh"
    gateway_runtime.sync_workspace_templates(fresh_workspace)
    assert (fresh_workspace / "HEARTBEAT.md").is_file()
    assert not (fresh_workspace / "memory").exists() and not (fresh_workspace / ".git").exists()

with patch("nanobot.cli.gateway_runtime._run_gateway", side_effect=inspect) as run:
    main()
    run.assert_called_once()
"""
    package_root = Path(__file__).resolve().parents[1]
    subprocess.run([str(gateway_python), "-I", "-c", code, str(home), str(package_root)],
                   env=environment, check=True, timeout=30)
