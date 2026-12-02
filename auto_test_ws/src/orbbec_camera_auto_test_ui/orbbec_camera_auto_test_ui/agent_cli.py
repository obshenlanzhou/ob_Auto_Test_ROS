from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import os
import selectors
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from http import HTTPStatus
from pathlib import Path
from uuid import UUID

from .feedback import CHECKOUT_ROOT, FeedbackError


SKILL_NAME = "orbbec-camera-use"
MCP_NAME = "orbbec-camera-docs"
MCP_TOOLS = (
    "research", "search", "get_chunk", "lookup_api", "get_api_entry",
    "search_resources", "list_manuals", "get_manual_page",
)
MCP_TOOL_NAMES = tuple(f"mcp__{MCP_NAME}__{tool}" for tool in MCP_TOOLS)
BUNDLED_SKILLS = (
    "update-config", "debug", "simplify", "batch", "fewer-permission-prompts",
    "loop", "claude-api", "init", "security-review", "code-review",
)
MAX_CLI_SECONDS = 180
MAX_CLI_BYTES = 8 * 1024 * 1024
HEARTBEAT_SECONDS = 5
SESSION_RETENTION_DAYS = 3650
LOGGER = logging.getLogger(__name__)


def native_skill_directory() -> Path:
    return CHECKOUT_ROOT / ".claude" / "skills" / SKILL_NAME


def native_skill_installed() -> bool:
    return (native_skill_directory() / "SKILL.md").is_file()


def native_skill_index(package: Path) -> Path:
    cache_home = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache").expanduser()
    if not cache_home.is_absolute():
        cache_home = Path.home() / ".cache"
    package_id = hashlib.sha256(os.fsencode(package.resolve())).hexdigest()[:16]
    return cache_home / "orbbec-auto-test" / "skills" / f"{SKILL_NAME}-{package_id}"


def _find_claude() -> str:
    executable = shutil.which("claude")
    if executable:
        return str(Path(executable).resolve())
    installed = Path.home() / ".local/bin/claude"
    if installed.is_file() and os.access(installed, os.X_OK):
        return str(installed)
    raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "未找到 Claude Code CLI，请先安装 Claude Code。")


def _records(process: subprocess.Popen[bytes]) -> Iterator[dict | None]:
    assert process.stdout is not None
    buffer = b""
    total = 0
    deadline = time.monotonic() + MAX_CLI_SECONDS
    heartbeat = time.monotonic() + HEARTBEAT_SECONDS
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if now >= deadline:
                raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "相机助手响应超时，请缩小问题范围后重试。")
            if now >= heartbeat:
                yield None
                heartbeat = now + HEARTBEAT_SECONDS
            if not selector.select(min(deadline, heartbeat) - now):
                continue
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                return
            total += len(chunk)
            if total > MAX_CLI_BYTES:
                raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手输出过长，请缩小问题范围后重试。")
            lines = (buffer + chunk).split(b"\n")
            buffer = lines.pop()
            for line in lines:
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except (ValueError, RecursionError) as exc:
                    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手返回了无效的数据，请重试。") from exc
                if not isinstance(record, dict):
                    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手返回了无效的数据，请重试。")
                yield record


def _events(process: subprocess.Popen[bytes]) -> Iterator[dict]:
    found_text = False
    truncated = False
    message_count = 0
    last_block: tuple[int, int] | None = None
    for record in _records(process):
        if record is None:
            # The existing chat protocol ignores empty deltas. A write also lets
            # the HTTP handler notice a disconnected client while CLI tools run.
            yield {"type": "delta", "text": ""}
            continue
        kind = record.get("type")
        if kind == "system" and record.get("subtype") == "init":
            tools = record.get("tools", [])
            skills = record.get("skills", [])
            if not isinstance(tools, list) or any(tool not in ("Skill", *MCP_TOOL_NAMES) for tool in tools):
                raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "Claude Code 的工具配置与相机助手不符。")
            if not isinstance(skills, list) or SKILL_NAME not in skills or f"mcp__{MCP_NAME}__research" not in tools:
                raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "Claude Code 未加载相机技能或本地知识查询工具。")
            if any(skill not in (SKILL_NAME, *BUNDLED_SKILLS) for skill in skills):
                raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "Claude Code 加载了相机助手配置之外的技能。")
        elif kind == "assistant" and record.get("error"):
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, "Claude Code 无法完成模型请求，请检查网关配置后重试。")
        elif kind == "result":
            if record.get("is_error") or record.get("subtype") != "success":
                raise FeedbackError(HTTPStatus.BAD_GATEWAY, "Claude Code 未能完成相机分析，请重试。")
            if not found_text:
                answer = record.get("result")
                if not isinstance(answer, str) or not answer.strip():
                    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手未返回可显示的分析，请重试。")
                yield {"type": "delta", "text": answer}
            yield {"type": "done", "truncated": truncated}
            return
        elif kind == "stream_event":
            event = record.get("event")
            if not isinstance(event, dict):
                continue
            event_kind = event.get("type")
            if event_kind == "message_start":
                message_count += 1
            elif event_kind == "message_delta":
                delta = event.get("delta")
                if isinstance(delta, dict) and delta.get("stop_reason"):
                    truncated = delta["stop_reason"] == "max_tokens"
            elif event_kind in {"content_block_start", "content_block_delta"}:
                start = event_kind == "content_block_start"
                item = event.get("content_block" if start else "delta")
                if not isinstance(item, dict) or item.get("type") != ("text" if start else "text_delta"):
                    continue
                text = item.get("text")
                index = event.get("index")
                if not isinstance(text, str) or not text or not isinstance(index, int):
                    continue
                block = (message_count, index)
                if found_text and last_block != block:
                    text = "\n\n" + text
                last_block = block
                found_text = found_text or bool(text.strip())
                yield {"type": "delta", "text": text}
    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "Claude Code 提前结束回复，请重试。")


def _stop(process: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
    if process.stdout is not None:
        process.stdout.close()


def _private_directory(path: Path) -> Path:
    path.mkdir(mode=0o700, exist_ok=True)
    directory = path.lstat()
    if not stat.S_ISDIR(directory.st_mode) or directory.st_uid != os.geteuid() or directory.st_mode & 0o077:
        raise OSError(f"Unsafe private Claude Code directory: {path}")
    return path


def _session_transcript(home: Path, session_id: str) -> Path | None:
    transcripts = list((home / ".claude/projects").glob(f"*/{session_id}.jsonl"))
    if len(transcripts) > 1:
        raise FeedbackError(HTTPStatus.BAD_GATEWAY, "找到多个相机助手会话记录，无法安全恢复对话。")
    return transcripts[0] if transcripts else None


def _restore_session(home: Path, session_id: str, offset: int) -> None:
    transcript = _session_transcript(home, session_id)
    if offset == 0:
        if transcript is not None:
            transcript.unlink()
        return
    if transcript is None or (size := transcript.stat().st_size) < offset:
        raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手会话记录缺失或不完整，无法恢复这段对话。")
    if size > offset:
        # Claude resumes by appending to the same JSONL. Discard any turn that
        # was written by the CLI before its corresponding database commit.
        with transcript.open("r+b") as session_file:
            session_file.truncate(offset)


def _saved_session_offset(process: subprocess.Popen[bytes], home: Path, session_id: str, previous_offset: int) -> int:
    try:
        status = process.wait(timeout=5)
    except subprocess.TimeoutExpired as exc:
        raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手未及时保存会话，请重试。") from exc
    transcript = _session_transcript(home, session_id)
    if status != 0 or transcript is None:
        raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手未保存本轮会话，请重试。")
    with transcript.open("rb") as session_file:
        offset = os.fstat(session_file.fileno()).st_size
        if offset <= previous_offset:
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, "相机助手未保存本轮会话，请重试。")
        os.fsync(session_file.fileno())
    return offset


@contextmanager
def native_agent_stream(
    config: Path, *, base_url: str, auth_token: str, model: str, system: str, message: str,
    session_id: str | None = None, session_home: Path | None = None, session_offset: int = 0,
) -> Iterator[Iterator[dict]]:
    config = config.resolve()
    package = native_skill_directory()
    python = config / "skills" / ".mcp-venv/bin/python"
    if not (package / "SKILL.md").is_file() or not python.is_file() or not os.access(python, os.X_OK):
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "相机技能或它的本地查询组件未安装。")
    executable = _find_claude()

    index = native_skill_index(package)
    wrapper = Path(__file__).with_name("orbbec_skill_mcp.py").resolve()
    mcp_config = json.dumps({"mcpServers": {MCP_NAME: {
        "command": str(python), "args": ["-I", str(wrapper), str(package), str(index)],
        "env": {"ANTHROPIC_BASE_URL": "", "ANTHROPIC_AUTH_TOKEN": ""},
    }}})
    with ExitStack() as resources:
        try:
            session_lock = None
            settings = {"disableAllHooks": True, "disableBundledSkills": True}
            if session_id is None:
                project = Path(resources.enter_context(tempfile.TemporaryDirectory(prefix="orbbec-agent-")))
                home = _private_directory(project / "home")
                session_flags = ["--no-session-persistence"]
            else:
                if session_home is None or str(UUID(session_id)) != session_id or session_offset < 0:
                    raise ValueError("Invalid persistent Claude Code session")
                data_dir = _private_directory(session_home)
                home = _private_directory(data_dir / session_id)
                session_lock = resources.enter_context((home / ".lock").open("ab"))
                try:
                    fcntl.flock(session_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise FeedbackError(HTTPStatus.CONFLICT, "此对话仍在生成回复，请稍后重试。") from exc
                # Keep the native project away from other checkout settings, and
                # keep its path stable so Claude can find the persisted session.
                runtime = _private_directory(Path("/tmp") / f"orbbec-agent-{os.geteuid()}")
                project = _private_directory(runtime / session_id)
                _restore_session(home, session_id, session_offset)
                session_flags = ["--resume" if session_offset else "--session-id", session_id]
                settings["cleanupPeriodDays"] = SESSION_RETENTION_DAYS

            skill = project / ".claude/skills" / SKILL_NAME
            skill.parent.mkdir(parents=True, exist_ok=True)
            if not skill.is_symlink() or skill.readlink() != package:
                skill.symlink_to(package, target_is_directory=True)
            prompt_file = project / "system.txt"
            prompt_file.write_text(system, encoding="utf-8")
            command = [
                executable, "--print", "--setting-sources", "project", "--strict-mcp-config",
                "--mcp-config", mcp_config, "--permission-mode", "dontAsk", "--tools", "Skill",
                "--allowedTools", ",".join((f"Skill({SKILL_NAME})", *MCP_TOOL_NAMES)),
                "--disallowedTools", ",".join(f"Skill({name})" for name in BUNDLED_SKILLS),
                "--settings", json.dumps(settings), *session_flags,
                "--no-chrome", "--max-turns", "8", "--verbose",
                "--include-partial-messages", "--output-format", "stream-json",
                "--system-prompt-file", str(prompt_file), f"--model={model}",
            ]
            environment = {
                "PATH": os.defpath,
                "HOME": str(home),
                "CLAUDE_CONFIG_DIR": str(home / ".claude"),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "XDG_CACHE_HOME": str(home / ".cache"),
                "LANG": "C.UTF-8",
                "ANTHROPIC_BASE_URL": base_url,
                "ANTHROPIC_AUTH_TOKEN": auth_token,
                "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                "DISABLE_AUTOUPDATER": "1",
                "DISABLE_TELEMETRY": "1",
                "ENABLE_TOOL_SEARCH": "false",
            }
            with tempfile.TemporaryFile(dir=project) as prompt:
                prompt.write(message.encode("utf-8"))
                prompt.seek(0)
                process = subprocess.Popen(
                    command, cwd=project, env=environment, stdin=prompt,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
                    pass_fds=(session_lock.fileno(),) if session_lock is not None else (),
                )
        except (OSError, UnicodeError, ValueError) as exc:
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法启动 Claude Code 相机助手。") from exc

        saved_offset = None

        def events() -> Iterator[dict]:
            nonlocal saved_offset
            for event in _events(process):
                if session_id is not None and event["type"] == "done":
                    saved_offset = _saved_session_offset(process, home, session_id, session_offset)
                    event["native_offset"] = saved_offset
                yield event

        keep_session = False
        try:
            yield events()
            keep_session = saved_offset is not None
        except OSError as exc:
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, "无法读取 Claude Code 相机助手的回复。") from exc
        finally:
            _stop(process)
            if session_id is not None and not keep_session:
                try:
                    _restore_session(home, session_id, session_offset)
                except (FeedbackError, OSError):
                    LOGGER.warning("Could not roll back unfinished Claude Code turn", exc_info=True)
