"""Keep Nanobot's session history without its cross-conversation memory."""

from pathlib import Path

from nanobot.agent import context, dream, loop
from nanobot.agent.memory import MemoryStore
from nanobot.cli import gateway_runtime
from nanobot.command.router import CommandRouter
from nanobot.utils.helpers import load_bundled_template

from .wall_e_config import SOUL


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
    gateway_runtime.sync_workspace_templates = _sync_conversation_workspace
