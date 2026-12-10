"""Translate one private nanobot gateway connection to WALL-E's local NDJSON protocol."""

from __future__ import annotations

import json
import sys
from urllib.parse import quote, urlencode
from uuid import uuid4


CONTEXT_MARKER = "\n\n[WALL-E 附加资料 v1]\n"
SKILL_NAME = "orbbec-camera-use"
MAX_TEXT_BYTES = 64 * 1024


class GatewayError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def emit(kind: str, **fields) -> None:
    print(json.dumps({"type": kind, **fields}, ensure_ascii=False), flush=True)


def encode(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def prompt(message, feedback, history, byte_limit, *, control_context="") -> tuple[str, bool]:
    """Keep the question intact, clip oversized reports, then fit recent history."""
    message = message.strip() or "请分析这条反馈并建议后续处理步骤。"
    command = message.split(maxsplit=1)[0]
    context = {}
    if command == f"/{SKILL_NAME}":
        message = "$" + message[1:]
        context["skill_alias"] = True
    elif message.startswith("/"):
        return message, False  # A native slash command must arrive verbatim.

    if feedback:
        context["feedback"] = dict(feedback)
    if control_context:
        context["device_control"] = control_context

    def rendered():
        if context or CONTEXT_MARKER in message:
            return message + CONTEXT_MARKER + encode(context)
        return message

    if len(rendered().encode()) > byte_limit and feedback and "summary.md" in feedback:
        summary = feedback["summary.md"]

        def set_excerpt(size):
            context["feedback"]["summary.md"] = summary[:size] + "\n[报告中段已省略]\n" + summary[len(summary) - size:]

        low, high = 0, len(summary) // 2
        while low <= high:
            size = (low + high) // 2
            set_excerpt(size)
            if len(rendered().encode()) <= byte_limit:
                low = size + 1
            else:
                high = size - 1
        set_excerpt(max(0, high))
    if len(rendered().encode()) > byte_limit:
        raise GatewayError(400, "消息超过网关的字节上限，请缩短问题或关联反馈。")

    # Import complete legacy turns only. The native session persists this context.
    retained = []
    end = len(history)
    for index in range(end - 1, -1, -1):
        if history[index].get("role") != "user":
            continue
        recent = [m for m in history[index:end] if m.get("role") in ("user", "assistant")
                  and isinstance(m.get("content"), str)]
        context["previous_messages"] = recent + retained
        if len(rendered().encode()) > byte_limit:
            break
        retained = context["previous_messages"]
        end = index
    if retained:
        context["previous_messages"] = retained
    else:
        context.pop("previous_messages", None)
    return rendered(), bool(retained)


def public_question(raw):
    question, marker, material = raw.rpartition(CONTEXT_MARKER)
    context = None
    if marker:
        try:
            context = json.loads(material)
        except ValueError:
            pass
    if not isinstance(context, dict):
        question, context = raw, {}
    if context.get("skill_alias") and question.startswith(f"${SKILL_NAME}"):
        question = "/" + question[1:]
    row = {"role": "user", "content": question}
    if isinstance(feedback := context.get("feedback"), dict) and "id" in feedback and "title" in feedback:
        row["feedback_label"] = f"#{feedback['id']} · {feedback['title']}"
    return row


class Answer:
    """A gateway stream_end may contain a full segment snapshot, not another delta."""

    def __init__(self, *, compact=False):
        self.parts = []
        self.segment = []
        self.separator = ""
        self.stream_id = None
        self.last_segment = ""
        self.compact = compact

    def accept(self, event):
        kind, text = event.get("event"), event.get("text") or ""
        if self.compact and kind == "context_compaction" and event.get("reason") == "manual":
            status = {
                "succeeded": "已压缩此会话的上下文。",
                "failed": "会话上下文压缩失败，请稍后重试。",
                "cancelled": "已取消上下文压缩。",
            }
            return self.append(status.get(event.get("phase"), ""))
        if self.compact and kind == "turn_end" and not self.parts:
            return self.append("此会话暂无需要压缩的上下文。")
        if kind == "message" and event.get("kind"):
            return ""
        if kind == "delta":
            key = event.get("stream_id")
            if self.stream_id != key and self.segment:
                self.close_segment()
            self.stream_id = key
            return self.append(text)
        if kind == "stream_end":
            current = "".join(self.segment)
            tail = self.append(text[len(current):]) if text.startswith(current) else ""
            if not event.get("merge_next"):
                self.close_segment()
            return tail
        if kind == "message" and text:
            # Some deliveries repeat a full answer already sent as deltas.
            if text in (self.last_segment, "".join(self.segment), "".join(self.parts)):
                return ""
            self.close_segment()
            return self.append(text)
        return ""

    def append(self, text):
        if not text:
            return ""
        self.segment.append(text)
        delta = self.separator + text
        self.separator = ""
        self.parts.append(delta)
        return delta

    def close_segment(self):
        if self.segment:
            self.last_segment = "".join(self.segment)
            self.separator = "\n\n"
            self.segment = []


def project_history(events, active):
    rows = []
    answers = {}
    incomplete = {active} if active else set()
    current = None
    for index, event in enumerate(events):
        kind = event.get("event")
        turn = event.get("turn_id")
        if kind == "user_message":
            current = turn or f"user-{index}"
            user = public_question(event["text"])
            rows.append((current, user))
            if user["content"].lower() == "/compact":
                answers[current] = Answer(compact=True)
                rows.append((current, answers[current]))
        elif kind == "turn_end":
            if event.get("outcome", "completed") != "completed":
                incomplete.add(turn or current)
            elif answer := answers.get(turn or current):
                answer.accept(event)
            current = None
        elif kind == "context_compaction":
            if answer := answers.get(turn or current):
                answer.accept(event)
        elif kind in ("message", "delta", "stream_end") and not event.get("kind"):
            turn = turn or current or f"notice-{index}"
            if turn not in answers:
                answers[turn] = Answer()
                rows.append((turn, answers[turn]))
            answers[turn].accept(event)

    visible = []
    for turn, row in rows:
        if turn in incomplete:
            continue
        if isinstance(row, Answer):
            text = "".join(row.parts).strip()
            if text:
                visible.append({"role": "assistant", "content": text})
        elif turn in answers and answers[turn].parts:
            visible.append(row)
    return visible


def thread_page(http, chat_id, params):
    path = f"/api/sessions/{quote('websocket:' + chat_id, safe='')}/webui-thread"
    response = http.get(path, params=params)
    if response.status_code == 404:
        return {}
    response.raise_for_status()
    return response.json()


def history(http, chat_id):
    params = {"direction": "latest", "limit": 100}
    pages = []
    active = None
    seen = set()
    while True:
        page = thread_page(http, chat_id, params)
        if not pages:
            active = page.get("active_turn_id")
        pages.append(page.get("events", []))
        cursor = page.get("page", {}).get("before_cursor")
        if not cursor:
            break
        if cursor in seen:
            raise GatewayError(502, "nanobot 返回了重复的会话分页。")
        seen.add(cursor)
        params = {"before": cursor, "limit": 100}
    return project_history((event for page in reversed(pages) for event in page), active), bool(active)


def receive(ws):
    event = json.loads(ws.recv(timeout=180))
    if not isinstance(event, dict):
        raise GatewayError(502, "nanobot 返回了无效的消息。")
    if event.get("event") == "error":
        if event.get("detail") == "temporary_chat_command_rejected":
            raise GatewayError(400, "此命令需要持久会话，请在 WALL-E 对话中使用。")
        raise GatewayError(502, "nanobot 网关拒绝了本次请求。")
    return event


def connect_chat(ws, chat_id, control):
    request_id = uuid4().hex
    if chat_id:
        ws.send(encode({"type": "attach", "chat_id": chat_id}))
    else:
        ws.send(encode({"type": "new_temporary_chat", "request_id": request_id}))
    while True:
        event = receive(ws)
        if event.get("event") != "attached":
            continue
        if chat_id and event.get("chat_id") != chat_id:
            continue
        if not chat_id and event.get("request_id") != request_id:
            continue
        if event.get("live_turn_ids") and not control:
            raise GatewayError(409, "此会话仍在处理上一条消息，请稍后重试。")
        return event["chat_id"]


def stream_turn(ws, chat_id, content, *, control, legacy_context_sent=False, full_access=False):
    access_mode = "full" if chat_id and full_access else "restricted"
    chat_id = connect_chat(ws, chat_id, control)
    turn = uuid4().hex
    # Explicitly replace any workspace scope saved by a previous permission profile.
    ws.send(encode({
        "type": "message", "webui": True, "chat_id": chat_id, "content": content, "turn_id": turn,
        "workspace_scope": {"access_mode": access_mode},
    }))
    answer = Answer(compact=content.lower() == "/compact")
    while True:
        event = receive(ws)
        if event.get("chat_id") != chat_id or event.get("turn_id") != turn:
            continue
        kind = event.get("event")
        if kind in ("delta", "stream_end", "message", "context_compaction"):
            if text := answer.accept(event):
                emit("delta", text=text)
            # Priority and side-channel commands can finish without turn_end.
            if control and kind == "message" and not event.get("kind") and answer.parts:
                break
        elif kind == "turn_end":
            if event.get("outcome", "completed") != "completed":
                reason = event.get("failure_error_kind")
                if reason == "rate_limit":
                    raise GatewayError(429, "模型服务请求过多，请稍后重试。")
                if reason == "timeout":
                    raise GatewayError(504, "模型服务响应超时，请稍后重试。")
                if reason == "connection":
                    attempts = event.get("failure_attempts")
                    if isinstance(attempts, int) and attempts > 1:
                        raise GatewayError(502, "模型服务连接失败，网关重试后仍未收到响应。")
                    raise GatewayError(502, "模型服务连接失败，请稍后重试。")
                raise GatewayError(502, "nanobot 未能完成本轮回复，请检查网关和模型配置。")
            if text := answer.accept(event):
                emit("delta", text=text)
            break
    if not answer.parts:
        raise GatewayError(502, "nanobot 未返回可显示的回复。")
    # The native loop handles length continuation itself; turn_end reports the final outcome.
    emit("done", truncated=False, **({"legacy_context_sent": True} if legacy_context_sent else {}))


def run(request):
    import httpx
    from websockets.sync.client import unix_connect

    socket_path = request["socket_path"]
    with httpx.Client(transport=httpx.HTTPTransport(uds=socket_path), base_url="http://localhost",
                      timeout=20, trust_env=False) as http:
        auth = {"Authorization": "Bearer " + request["token"]}
        response = http.get("/webui/bootstrap", headers=auth)
        response.raise_for_status()
        bootstrap = response.json()
        http.headers["Authorization"] = "Bearer " + bootstrap["api_token"]
        chat_id = request.get("chat_id")
        if request["operation"] == "history":
            rows, busy = history(http, chat_id)
            emit("history", messages=rows, busy=busy)
            return
        legacy = request.get("history") or []
        byte_limit = bootstrap.get("limits", {}).get("message", {}).get("max_text_bytes", MAX_TEXT_BYTES)
        message, legacy_context_sent = prompt(
            request["message"], request.get("feedback"), legacy, byte_limit,
            control_context=request.get("control_context", ""),
        )
        control = False
        if message.startswith("/"):
            from nanobot.command.application import builtin_command_starts_agent_turn
            control = not builtin_command_starts_agent_turn(message)
        query = urlencode({"token": bootstrap["token"], "client_id": "wall-e"})
        uri = f"ws://localhost{bootstrap['ws_path']}?{query}"
        with unix_connect(socket_path, uri=uri, open_timeout=10, close_timeout=1, proxy=None) as ws:
            if receive(ws).get("event") != "ready":
                raise GatewayError(502, "nanobot 网关握手失败。")
            stream_turn(ws, chat_id, message, control=control, legacy_context_sent=legacy_context_sent,
                        full_access=request.get("full_access") is True)


if __name__ == "__main__":
    try:
        run(json.load(sys.stdin))
    except GatewayError as exc:
        emit("error", status=exc.status, error=str(exc))
    except TimeoutError:
        emit("error", status=504, error="等待 nanobot 网关超时，请稍后重试。")
    except Exception:
        # Connection exceptions may contain the authenticated handshake URL.
        emit("error", status=503, error="无法与 nanobot 网关通信，请检查 WALL-E 服务。")
