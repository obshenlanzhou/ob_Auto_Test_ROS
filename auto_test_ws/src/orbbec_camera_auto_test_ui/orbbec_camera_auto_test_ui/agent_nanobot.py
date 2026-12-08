"""Bridge the synchronous ROS UI to a native nanobot WebSocket client in its venv."""

from __future__ import annotations

import json
import os
import selectors
import signal
import subprocess
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http import HTTPStatus
from itertools import chain
from pathlib import Path

from .feedback import FeedbackError
from .wall_e_gateway import ensure_gateway, gateway_endpoint, permission_mode, runtime_python


RUN_TIMEOUT = 180
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
HEARTBEAT_SECONDS = 5


def _records(process: subprocess.Popen[bytes]) -> Iterator[dict]:
    assert process.stdout is not None
    buffer = b""
    total = 0
    deadline = time.monotonic() + RUN_TIMEOUT
    heartbeat = time.monotonic() + HEARTBEAT_SECONDS
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if now >= deadline:
                raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "相机助手响应超时，请缩小问题范围后重试。")
            if now >= heartbeat:
                # Report startup and gateway failures with their HTTP status until
                # the worker has begun its reply.
                if total:
                    yield {"type": "delta", "text": ""}
                heartbeat = now + HEARTBEAT_SECONDS
            if not selector.select(min(deadline, heartbeat) - now):
                continue
            chunk = os.read(process.stdout.fileno(), 65536)
            if not chunk:
                return
            total += len(chunk)
            if total > MAX_OUTPUT_BYTES:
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


def _events(records: Iterator[dict]) -> Iterator[dict]:
    has_text = False
    for event in records:
        kind = event.get("type")
        if (kind == "error" and event.get("status") in (400, 409, 429, 502, 503, 504)
                and isinstance(event.get("error"), str)):
            raise FeedbackError(HTTPStatus(event["status"]), event["error"])
        if kind == "delta" and isinstance(event.get("text"), str):
            has_text = has_text or bool(event["text"].strip())
            yield event
        elif kind == "done" and has_text and isinstance(event.get("truncated"), bool):
            yield event
            return
        else:
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, "nanobot 返回的回复无效，请重试。")
    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "nanobot 提前结束回复，请重试。")


@contextmanager
def _client(config_dir: Path, endpoint: tuple[Path, str], **request) -> Iterator[Iterator[dict]]:
    socket_path, token = endpoint
    client = Path(__file__).with_name("nanobot_ws_client.py").resolve()
    with tempfile.TemporaryFile() as incoming:
        incoming.write(json.dumps({
            **request, "socket_path": str(socket_path), "token": token,
        }, ensure_ascii=False).encode("utf-8"))
        incoming.seek(0)
        try:
            process = subprocess.Popen(
                [str(runtime_python(config_dir)), "-I", str(client)], stdin=incoming,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
                env={"PATH": os.defpath, "LANG": "C.UTF-8"},
            )
        except OSError as exc:
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法启动 WALL-E 的 WebSocket 客户端。") from exc
        try:
            yield _records(process)
        finally:
            # Only the short-lived client belongs to this request. The gateway
            # also serves background jobs and other WALL-E conversations.
            _stop(process)


@contextmanager
def nanobot_stream(
    config_dir: Path, *, data_dir: Path, owner_key: str, chat_id: str | None,
    message: str, feedback: dict | None, history: list[dict], control_context: str = "",
) -> Iterator[Iterator[dict]]:
    try:
        endpoint = ensure_gateway(config_dir, data_dir, owner_key)
        full_access = bool(chat_id) and permission_mode(owner_key) == "full_access"
    except FeedbackError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "WALL-E Gateway 未就绪，请检查模型配置和服务日志。") from exc
    with _client(config_dir, endpoint, operation="chat", chat_id=chat_id, message=message,
                 history=history, feedback=feedback, control_context=control_context,
                 full_access=full_access) as records:
        events = _events(records)
        first = next(events)
        yield chain((first,), events)


def gateway_history(config_dir: Path, data_dir: Path, owner_key: str, chat_id: str) -> dict | None:
    """Read a native snapshot without starting a gateway just to display old chats."""
    endpoint = gateway_endpoint(config_dir, data_dir, owner_key)
    if endpoint is None:
        return None
    with _client(config_dir, endpoint, operation="history", chat_id=chat_id) as records:
        for record in records:
            if record.get("type") == "history" and isinstance(record.get("messages"), list):
                return record
            if record.get("type") == "error":
                break
    raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法读取 Gateway 会话。")
