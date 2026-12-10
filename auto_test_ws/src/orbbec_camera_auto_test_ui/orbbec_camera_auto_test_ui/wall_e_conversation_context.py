"""Configure Nanobot's conversation history and repository usage context."""

import json
from copy import copy
from dataclasses import replace
from pathlib import Path

from nanobot.agent import context, dream, loop
from nanobot.agent.memory import MemoryStore
from nanobot.agent.tools.registry import ToolRegistry
from nanobot.cli import gateway_runtime
from nanobot.command.router import CommandRouter
from nanobot.providers.anthropic_provider import AnthropicProvider
from nanobot.runtime_context import RuntimeContextBlock, wrap_runtime_context_lines
from nanobot.utils.helpers import load_bundled_template
from nanobot.utils.llm_runtime import LLMRuntime

from .feedback import CHECKOUT_ROOT
from .orbbec_skill_mcp import STRESS_USAGE_TOOL, lookup_stress_test_usage
from .wall_e_config import LEGACY_TOOL_RESULT_CHARS, SOUL
from .wall_e_usage_intent import usage_followup_mode, usage_request


class _ConversationMemory(MemoryStore):
    def _maybe_migrate_legacy_history(self) -> None:
        pass

    def _append_history_record(self, content: str, *, session_key: str | None = None) -> int:
        # Nanobot saves the checkpoint returned by the archiver in the session DB.
        return 0

    def raw_archive(self, messages, *, max_chars=None, session_key=None):
        return self._build_raw_checkpoint(messages, max_chars=max_chars)

    def get_latest_cursor(self) -> int:
        return 0

    def get_last_dream_cursor(self) -> int:
        return 0


class _ConversationContext(context.ContextBuilder):
    def build_system_prompt(self, *, include_memory=True, **kwargs):
        prompt = super().build_system_prompt(include_memory=False, **kwargs)
        if include_memory:
            # The upstream memory-free prompt is also used for temporary sessions.
            prompt = prompt.replace("This is a temporary session. ", "", 1)
        return f"{SOUL.rstrip()}\n\n---\n\n{prompt}"

    def _load_bootstrap_files(self, workspace=None, *, include_memory=True):
        # The native memory switch still loads AGENTS.md from the owner workspace.
        if workspace is None or workspace.resolve() == self.workspace.resolve():
            return ""
        return super()._load_bootstrap_files(workspace, include_memory=False)


_FRAMEWORK_GUIDES = {
    "framework/performance": ("性能测试", "自动化框架的性能压测或重启测试"),
    "framework/restart": ("Launch 重启测试", "自动化框架的性能压测或重启测试"),
    "framework/transport_latency": ("单版本传输延迟测试", "传输延迟测试"),
}


def _usage_context(topic: str, mode: str | None, ros_version: str | None) -> RuntimeContextBlock | None:
    lines = []
    if mode:
        lines.append("用户选择了 Web UI。" if mode == "web_ui" else "用户选择了命令行。")
    if ros_version:
        lines.append(f"用户的环境为 ROS {ros_version}。")

    if topic in _FRAMEWORK_GUIDES:
        guide, ui = _FRAMEWORK_GUIDES[topic]
        transport_latency = topic == "framework/transport_latency"
        documents = []
        if mode != "cli" or transport_latency:
            documents.append(lookup_stress_test_usage(CHECKOUT_ROOT, "framework", ui, source="web_ui"))
        if mode == "cli" or (mode is None and not transport_latency):
            documents.append(lookup_stress_test_usage(CHECKOUT_ROOT, "framework", guide))
    else:
        documents = []
        if mode != "cli":
            manifest = lookup_stress_test_usage(CHECKOUT_ROOT, topic, source="manifest")
            if manifest["status"] != "ok":
                return None
            form = {key: value for key, value in manifest["manifest"].items() if key != "advanced_fields"}
            lines.extend([
                f"仓库随附的表单来自 `{manifest['path']}` 的 `fields`。",
                json.dumps(form, ensure_ascii=False, separators=(",", ":")),
            ])
            documents.append(lookup_stress_test_usage(
                CHECKOUT_ROOT, topic, "独立压测和图像接收统计", source="web_ui",
            ))
        if mode != "web_ui":
            cli_section = "单相机"
            if topic == "firmware_update_stress_test":
                cli_section = f"ROS {ros_version}" if ros_version else "使用方法"
            elif topic == "image_receive_stats_test":
                cli_section = "使用示例"
            documents.append(lookup_stress_test_usage(CHECKOUT_ROOT, topic, cli_section))
        if topic != "image_receive_stats_test":
            documents.append(lookup_stress_test_usage(CHECKOUT_ROOT, topic, "工具介绍"))

    if any(doc["status"] != "ok" for doc in documents):
        return None
    if mode != "cli":
        results = lookup_stress_test_usage(CHECKOUT_ROOT, "framework", "停止、查看结果和打包", source="web_ui")
        if results["status"] == "ok":
            documents.append(results)
    for guide in documents:
        lines.extend([
            f"仓库随附的用法资料来自 `{guide['path']}` 的「{guide['section']}」章节。",
            guide["text"],
        ])

    content = wrap_runtime_context_lines(lines)
    if len(content) > LEGACY_TOOL_RESULT_CHARS:
        return None
    return RuntimeContextBlock(source="orbbec-stress-test-usage", content=content)


def _usage_runtime(runtime: LLMRuntime) -> LLMRuntime:
    provider = runtime.provider
    if not isinstance(provider, AnthropicProvider) or runtime.model.removeprefix("anthropic/") != "claude-sonnet-4-6":
        return runtime
    if runtime.generation.reasoning_effort is not None or "thinking" in provider._extra_body:
        return runtime

    # Anthropic-compatible proxies may enable thinking when the request leaves it unspecified.
    # Use a turn-local provider view so other requests retain their configured generation settings.
    usage_provider = copy(provider)
    usage_provider._extra_body = {**provider._extra_body, "thinking": {"type": "disabled"}}
    return replace(runtime, provider=usage_provider)


class _ConversationLoop(loop.AgentLoop):
    async def _resolve_runtime_context_for_turn(self, ctx):
        if ctx.msg.media:
            return await super()._resolve_runtime_context_for_turn(ctx)
        question = ctx.original_user_text or ""
        request = usage_request(question, ())
        if request is None and ctx.session is not None and usage_followup_mode(question):
            request = usage_request(question, ctx.session.get_history(include_runtime_context=False))
        if request is None:
            return await super()._resolve_runtime_context_for_turn(ctx)

        # A matched usage question has enough evidence to generate an answer directly.
        # Keep only the documentation tool available if a release lacks the matching guide.
        evidence = _usage_context(*request)
        tools = ctx.tools if ctx.tools is not None else self.tools
        usage_tools = ToolRegistry()
        if evidence is None and (tool := tools.get(f"mcp_orbbec-camera-docs_{STRESS_USAGE_TOOL}")) is not None:
            usage_tools.register(tool)
        ctx.tools = usage_tools

        blocks = await super()._resolve_runtime_context_for_turn(ctx)
        if evidence is not None:
            blocks.append(evidence)
            if ctx.runtime is not None:
                ctx.runtime = _usage_runtime(ctx.runtime)
        return blocks


_DREAM_COMMANDS = frozenset({"/dream", "/dream-log", "/dream-prompt", "/dream-restore"})


class _ConversationCommands(CommandRouter):
    def add_spec(self, spec, *, after=None):
        if spec.command not in _DREAM_COMMANDS:
            super().add_spec(spec, after=after)

    def exact(self, cmd, handler, *, session_queue=False):
        if cmd not in _DREAM_COMMANDS:
            super().exact(cmd, handler, session_queue=session_queue)

    def prefix(self, pfx, handler):
        if pfx.rstrip() not in _DREAM_COMMANDS:
            super().prefix(pfx, handler)


async def _skip_dream(_loop, *, commit_prefix):
    # Older workspaces can contain jobs named "dream" in addition to the system job.
    return dream.DreamResult()


def _sync_conversation_workspace(workspace: Path) -> None:
    # The regular template sync seeds a memory journal and initializes a memory Git repo.
    for name in ("HEARTBEAT.md", "prompts/README.md"):
        template = load_bundled_template(name)
        if template is not None:
            path = workspace / name
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("x", encoding="utf-8") as stream:
                    stream.write(template)
            except FileExistsError:
                pass


def configure_conversation_context() -> None:
    # These assembly hooks are scoped to the isolated, pinned Nanobot Gateway.
    context.MemoryStore = _ConversationMemory
    loop.ContextBuilder = _ConversationContext
    loop.CommandRouter = _ConversationCommands
    dream.run_dream = _skip_dream
    gateway_runtime.AgentLoop = _ConversationLoop
    gateway_runtime.sync_workspace_templates = _sync_conversation_workspace
