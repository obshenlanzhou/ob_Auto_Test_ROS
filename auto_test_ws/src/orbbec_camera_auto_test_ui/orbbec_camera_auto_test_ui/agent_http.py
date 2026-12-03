"""Conversation responses and streaming shared by the operator UI and the customer portal."""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import AbstractContextManager
from functools import lru_cache
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from .agent import read_conversation
from .agent_conversations import ConversationStore
from .feedback import FeedbackError


@lru_cache(maxsize=4)
def conversation_store(data_dir: Path) -> ConversationStore:
    try:
        return ConversationStore(data_dir)
    except (OSError, sqlite3.Error) as exc:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法打开对话记录。") from exc


def agent_conversation_id(value: object) -> str:
    if isinstance(value, str):
        try:
            if str(uuid.UUID(value)) == value:
                return value
        except ValueError:
            pass
    raise FeedbackError(HTTPStatus.BAD_REQUEST, "对话编号无效。")


def conversation_response(
    store: ConversationStore, owner: str, *, conversation_id: str | None = None, create: bool = False,
) -> tuple[dict, HTTPStatus]:
    try:
        if conversation_id is not None:
            conversation = read_conversation(store, owner, conversation_id)
            if conversation is None:
                raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到该对话。")
            return {"conversation": conversation}, HTTPStatus.OK
        if create:
            return {"conversation": store.create(owner)}, HTTPStatus.CREATED
        return {"conversations": store.list(owner)}, HTTPStatus.OK
    except (OSError, sqlite3.Error) as exc:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法读取或创建对话。") from exc


def _write_agent_event(handler: BaseHTTPRequestHandler, event: dict) -> bool:
    try:
        line = json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
        handler.wfile.write(line.encode("utf-8"))
        handler.wfile.flush()
    except OSError:
        return False
    return True


def send_agent_stream(
    handler: BaseHTTPRequestHandler, stream: AbstractContextManager[Iterator[dict]], *, finish_on_disconnect: bool = False,
) -> None:
    started = False
    connected = True
    completed = None
    try:
        with stream as events:
            handler.close_connection = True
            try:
                handler.connection.settimeout(30)
                handler.send_response(HTTPStatus.OK)
                handler.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                handler.send_header("Cache-Control", "no-store")
                handler.send_header("Connection", "close")
                handler.end_headers()
            except OSError:
                connected = False
            started = True
            for event in events:
                if event["type"] == "done":
                    completed = event
                    break
                if connected:
                    connected = _write_agent_event(handler, event)
                if not connected and not finish_on_disconnect:
                    return
        if connected and completed is not None:
            _write_agent_event(handler, completed)
    except FeedbackError as exc:
        if not started:
            raise
        if connected:
            _write_agent_event(handler, {"type": "error", "error": str(exc)})
