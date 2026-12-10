"""Regression tests for the native gateway wire formats projected by WALL-E."""

import json
from contextlib import contextmanager

import pytest

from orbbec_camera_auto_test_ui import nanobot_ws_client as client


def test_alias_feedback_and_recent_legacy_turn_fit_text_limit():
    question = "/orbbec-camera-use  诊断"
    feedback = {"id": 42, "title": "丢帧"}
    recent = [{"role": "user", "content": "之前的问题"}, {"role": "assistant", "content": "答复"}]
    history = [{"role": "user", "content": "old" * 2000}, {"role": "assistant", "content": "old"}] + recent

    message, imported = client.prompt(question, feedback, history, 450)
    assert imported
    wire_question, context = message.split(client.CONTEXT_MARKER)
    assert wire_question == "$orbbec-camera-use  诊断"
    assert json.loads(context)["previous_messages"] == recent
    assert client.public_question(message) == {
        "role": "user", "content": question, "feedback_label": "#42 · 丢帧",
    }
    assert client.prompt("/model alternate", feedback, history, 450) == ("/model alternate", False)
    assert client.prompt("question", None, recent, 9) == ("question", False)
    for original in ("$orbbec-camera-use 原生语法", "文本" + client.CONTEXT_MARKER + "{}"):
        wire, imported = client.prompt(original, None, [], 450)
        assert not imported and client.public_question(wire)["content"] == original


def test_report_clipping_counts_encoded_utf8_and_preserves_both_ends():
    report = '首行\n' + '深度帧"\\' * 2000 + '\n末行'
    feedback = {"id": 3, "title": "诊断", "summary.md": report}
    message, _ = client.prompt("分析", feedback, [], 375)
    assert len(message.encode()) <= 375
    clipped = json.loads(message.split(client.CONTEXT_MARKER)[1])["feedback"]["summary.md"]
    assert clipped.startswith("首行\n") and clipped.endswith("\n末行")
    assert "报告中段已省略" in clipped
    assert feedback["summary.md"] == report
    with pytest.raises(client.GatewayError) as error:
        client.prompt("太长" * 200, None, [], 375)
    assert error.value.status == 400


def test_native_thread_pagination_pending_failure_and_proactive_delivery(monkeypatch):
    old = [
        {"event": "user_message", "turn_id": "complete", "text": "你好"},
        {"event": "reasoning_end", "turn_id": "complete", "text": "hidden"},
        {"event": "message", "turn_id": "complete", "kind": "tool_hint", "text": "hidden"},
        {"event": "stream_end", "turn_id": "complete", "text": "一", "resuming": True, "merge_next": True},
    ]
    recent = [
        {"event": "stream_end", "turn_id": "complete", "text": "一二"},
        {"event": "message", "turn_id": "complete", "text": "一二"},
        {"event": "turn_end", "turn_id": "complete"},
        {"event": "user_message", "turn_id": "failed", "text": "上次失败"},
        {"event": "message", "turn_id": "failed", "text": "partial"},
        {"event": "turn_end", "turn_id": "failed", "outcome": "failed"},
        {"event": "message", "side_channel": True, "text": "定时提醒"},
        {"event": "user_message", "turn_id": "pending", "text": "进行中"},
        {"event": "delta", "turn_id": "pending", "text": "partial"},
    ]
    requests = []

    def page(http, chat_id, params):
        requests.append(params)
        if params.get("before") == "older":
            return {"events": old, "page": {}}
        return {"events": recent, "active_turn_id": "pending", "page": {"before_cursor": "older"}}

    monkeypatch.setattr(client, "thread_page", page)
    rows, busy = client.history(None, "chat")
    assert busy and requests == [{"direction": "latest", "limit": 100}, {"before": "older", "limit": 100}]
    assert rows == [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "一二"},
        {"role": "assistant", "content": "定时提醒"},
    ]


class Socket:
    """An attach handshake and correlated native events, generated at send time."""

    def __init__(self, replies, *, busy=False):
        self.replies = replies
        self.busy = busy
        self.events = []
        self.sent = []

    def send(self, raw):
        cmd = json.loads(raw)
        self.sent.append(cmd)
        if cmd["type"] == "attach":
            self.events.append({"event": "attached", "chat_id": cmd["chat_id"],
                                "live_turn_ids": ["other"] if self.busy else []})
        elif cmd["type"] == "new_temporary_chat":
            self.events.append({"event": "attached", "chat_id": "temp-123", "request_id": cmd["request_id"]})
        else:
            self.events.extend(
                {"turn_id": cmd["turn_id"], "chat_id": cmd["chat_id"], **reply} for reply in self.replies
            )

    def recv(self, *, timeout):
        assert timeout > 0
        return json.dumps(self.events.pop(0))


def records(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines()]


def test_correlated_stream_segments_are_emitted_once(capsys):
    ws = Socket([
        {"event": "message", "chat_id": "other", "text": "other chat"},
        {"event": "delta", "turn_id": "unrelated", "text": "other turn"},
        {"event": "delta", "stream_id": "first", "text": "检查"},
        {"event": "stream_end", "stream_id": "first", "text": "检查结果", "resuming": True},
        {"event": "message", "kind": "progress", "text": "hidden"},
        {"event": "delta", "stream_id": "second", "text": "通过"},
        {"event": "stream_end", "stream_id": "second", "text": "通过"},
        {"event": "message", "text": "通过"},
        {"event": "turn_end"},
    ])
    client.stream_turn(ws, None, "运行检查", control=False, legacy_context_sent=True)
    assert ws.sent[0]["type"] == "new_temporary_chat"
    assert ws.sent[1]["chat_id"] == "temp-123" and ws.sent[1]["webui"]
    assert ws.sent[1]["workspace_scope"] == {"access_mode": "restricted"}
    events = records(capsys)
    assert "".join(item["text"] for item in events[:-1]) == "检查结果\n\n通过"
    assert events[-1] == {"type": "done", "truncated": False, "legacy_context_sent": True}


def test_control_can_return_side_channel_reply_and_busy_turn_cannot_take_new_input(capsys):
    ws = Socket([{"event": "message", "text": "model-name", "side_channel": True}], busy=True)
    client.stream_turn(ws, "stable", "/model", control=True)
    assert ws.sent[0] == {"type": "attach", "chat_id": "stable"}
    assert ws.sent[1]["workspace_scope"] == {"access_mode": "restricted"}
    assert records(capsys) == [{"type": "delta", "text": "model-name"}, {"type": "done", "truncated": False}]
    ws = Socket([], busy=True)
    with pytest.raises(client.GatewayError) as error:
        client.stream_turn(ws, "stable", "hello", control=False)
    assert error.value.status == 409
    assert len(ws.sent) == 1


@pytest.mark.parametrize(("chat_id", "access_mode"), [("stable", "full"), (None, "restricted")])
def test_full_access_scope_applies_only_to_persistent_chat(chat_id, access_mode, capsys):
    ws = Socket([{"event": "message", "text": "ready"}, {"event": "turn_end"}])
    client.stream_turn(ws, chat_id, "hello", control=False, full_access=True)
    assert ws.sent[1]["workspace_scope"] == {"access_mode": access_mode}
    assert records(capsys) == [{"type": "delta", "text": "ready"}, {"type": "done", "truncated": False}]


@pytest.mark.parametrize(("owner_key", "chat_id", "mode", "full_access"), [
    ("a" * 64, "stable", "full_access", True),
    ("a" * 64, "stable", "approve_for_me", False),
    ("customer-" + "a" * 64, "stable", "restricted", False),
    ("temporary", None, "restricted", False),
])
def test_gateway_bridge_attaches_permission_resolved_for_owner(owner_key, chat_id, mode, full_access,
                                                               monkeypatch, tmp_path):
    from orbbec_camera_auto_test_ui import agent_nanobot as bridge

    def select_mode(key):
        assert key == owner_key
        return mode

    @contextmanager
    def gateway_client(config, endpoint, **request):
        assert request["full_access"] is full_access
        yield iter(({"type": "delta", "text": "ready"}, {"type": "done", "truncated": False}))

    monkeypatch.setattr(bridge, "permission_mode", select_mode)
    monkeypatch.setattr(bridge, "ensure_gateway", lambda *_: ())
    monkeypatch.setattr(bridge, "_client", gateway_client)
    with bridge.nanobot_stream(tmp_path, data_dir=tmp_path, owner_key=owner_key, chat_id=chat_id,
                               message="hello", feedback=None, history=[]) as stream:
        assert next(stream) == {"type": "delta", "text": "ready"}


@pytest.mark.parametrize(("phase", "expected"), [(None, "此会话暂无需要压缩的上下文。"), ("succeeded", "已压缩此会话的上下文。")])
def test_compact_without_text_renders_the_native_status_in_stream_and_history(phase, expected, capsys):
    events = []
    if phase:
        events.append({"event": "context_compaction", "reason": "manual", "phase": phase})
    events.append({"event": "turn_end"})
    client.stream_turn(Socket(events), "stable", "/compact", control=True)
    assert records(capsys) == [{"type": "delta", "text": expected}, {"type": "done", "truncated": False}]
    rows = client.project_history([{"event": "user_message", "text": "/compact"}, *events], None)
    assert rows == [{"role": "user", "content": "/compact"}, {"role": "assistant", "content": expected}]


@pytest.mark.parametrize(("failure", "attempts", "status", "message"), [
    ("connection", 4, 502, "模型服务连接失败，网关重试后仍未收到响应。"),
    ("connection", None, 502, "模型服务连接失败，请稍后重试。"),
    ("timeout", None, 504, "模型服务响应超时，请稍后重试。"),
    ("rate_limit", None, 429, "模型服务请求过多，请稍后重试。"),
    ("unknown", None, 502, "nanobot 未能完成本轮回复，请检查网关和模型配置。"),
])
def test_native_model_failure_reaches_caller(failure, attempts, status, message, capsys):
    event = {"event": "turn_end", "outcome": "failed", "failure_error_kind": failure}
    if attempts is not None:
        event["failure_attempts"] = attempts
    ws = Socket([event])
    with pytest.raises(client.GatewayError) as error:
        client.stream_turn(ws, "stable", "hello", control=False)
    assert error.value.status == status
    assert str(error.value) == message
    assert records(capsys) == []
