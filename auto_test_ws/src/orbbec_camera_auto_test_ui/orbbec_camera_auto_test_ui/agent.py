from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from http import HTTPStatus
from pathlib import Path
from threading import Lock

from .agent_conversations import ConversationStore, ConversationTurn, agent_data_dir, owner_key
from .agent_nanobot import gateway_history, nanobot_stream
from .feedback import ISSUE_DETAILS_VERSION, FeedbackError, read_field


ANALYZE_PATH = "/api/agent/analyze"
ANALYZE_STREAM_PATH = ANALYZE_PATH + "/stream"
CONVERSATIONS_PATH = "/api/agent/conversations"
PET_SPRITE_PATH = "/static/assets/agent-pet.webp"
MAX_SUMMARY_CHARS = 40_000
MAX_MESSAGE_CHARS = 4000
MAX_HISTORY_TURNS = 4
_request_lock = Lock()


def agent_config_dir() -> Path:
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config_home / "orbbec-auto-test"


def _feedback_context(record: dict) -> dict:
    context = {key: record[key] for key in ("id", "category", "title", "suggestion")}
    diagnostics = record["diagnostics"] or {}
    if diagnostics.get("schema_version") != ISSUE_DETAILS_VERSION:
        return context
    if task := diagnostics.get("task"):
        context["task"] = task
    if summary := diagnostics.get("summary"):
        content = summary["content"]
        if len(content) > MAX_SUMMARY_CHARS:
            half = MAX_SUMMARY_CHARS // 2
            content = f"{content[:half]}\n\n[报告中段已省略]\n\n{content[-half:]}"
        context["summary.md"] = content
    return context


def read_history(value: object) -> list[dict[str, str]]:
    if not isinstance(value, list) or len(value) > MAX_HISTORY_TURNS:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "对话记录格式无效。")
    messages = []
    for turn in value:
        if not isinstance(turn, dict):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "对话记录格式无效。")
        messages.extend((
            {"role": "user", "content": read_field(turn.get("question"), MAX_MESSAGE_CHARS, required=True)},
            {"role": "assistant", "content": read_field(turn.get("answer"), MAX_MESSAGE_CHARS, required=True)},
        ))
    return messages


@contextmanager
def _analysis_slot() -> Iterator[None]:
    if not _request_lock.acquire(blocking=False):
        raise FeedbackError(HTTPStatus.TOO_MANY_REQUESTS, "测试助手正在处理上一条消息，请稍后重试。")
    try:
        yield
    finally:
        _request_lock.release()


def _reply_events(
    events: Iterator[dict], turn: ConversationTurn | None, question: str, feedback: dict | None,
) -> Iterator[dict]:
    pieces = []
    for event in events:
        if event["type"] == "delta":
            if turn is not None:
                pieces.append(event["text"])
            yield event
        elif event["type"] == "done":
            if turn is not None:
                turn.finish(
                    question, "".join(pieces).strip(),
                    feedback_label=f"#{feedback['id']} · {feedback['title']}" if feedback else None,
                    sent_legacy_context=bool(event.get("legacy_context_sent")),
                )
            yield {"type": "done", "truncated": event["truncated"]}
            return
    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "助手提前结束回复，请重试。")


@contextmanager
def stream_analysis(
    question: str, feedback: dict | None, history: list[dict], *, turn: ConversationTurn | None = None,
    control_context: str = "",
) -> Iterator[Iterator[dict]]:
    prompt = question or "请分析这条反馈并建议后续处理步骤。"
    with (_analysis_slot() if turn is None else nullcontext()), nanobot_stream(
        agent_config_dir(), data_dir=turn.store.data_dir if turn else agent_data_dir(),
        owner_key=turn.owner_key if turn else "temporary", chat_id=turn.conversation_id if turn else None,
        message=prompt, feedback=_feedback_context(feedback) if feedback else None, history=history,
        **({"control_context": control_context} if control_context else {}),
    ) as events:
        yield _reply_events(events, turn, prompt, feedback)


def collect_answer(events: Iterator[dict]) -> dict:
    pieces = []
    for event in events:
        if event["type"] == "delta":
            pieces.append(event["text"])
        elif event["type"] == "done":
            return {"answer": "".join(pieces).strip(), "truncated": event["truncated"]}
    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "助手提前结束回复，请重试。")


@contextmanager
def stream_conversation(
    store: ConversationStore, owner: str, conversation_id: str,
    question: str, feedback: dict | None, *, control_context: str = "",
) -> Iterator[Iterator[dict]]:
    try:
        with store.turn(owner, conversation_id) as turn, stream_analysis(
            question, feedback, turn.legacy_history, turn=turn, control_context=control_context,
        ) as events:
            yield events
    except (OSError, sqlite3.Error) as exc:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法保存对话，请稍后重试。") from exc


def read_conversation(store: ConversationStore, owner: str, conversation_id: str) -> dict | None:
    # Verify browser ownership before deriving a private instance or reading native history.
    snapshot = store.get(owner, conversation_id)
    if snapshot is None:
        return None
    legacy_count = snapshot.pop("legacy_count")
    try:
        native = gateway_history(agent_config_dir(), store.data_dir, owner_key(owner), conversation_id)
    except (OSError, ValueError, RuntimeError):
        native = None
    if native is not None:
        snapshot["messages"] = snapshot["messages"][:legacy_count] + native["messages"]
        snapshot["busy"] = snapshot["busy"] or bool(native.get("busy"))
    elif len(snapshot["messages"]) > legacy_count:
        snapshot["gateway_offline"] = True
    return snapshot
