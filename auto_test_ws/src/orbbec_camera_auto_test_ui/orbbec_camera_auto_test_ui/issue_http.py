"""Issue workspace HTTP endpoints shared by the local console and receipt page."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

from . import issue_store
from .feedback import FeedbackError, read_field, read_json_object
from .feedback_credentials import open_ssh_password

PROGRESS_PATH = "/api/feedback/progress"
ISSUES_PATH = "/api/issues"
TRACKING_HEADER = "X-Feedback-Tracking"
COOKIE = "ob_issue_receipt"


def tracking_key(value) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[a-f0-9]{64}", value) is None:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "反馈回执密钥无效。")
    return value


def _digest(key: str) -> bytes:
    return hashlib.sha256(key.encode("ascii")).digest()


def bind_receipt(db, receipt: int, key: str, *, created: bool) -> None:
    digest = _digest(tracking_key(key))
    if created:
        db.execute("INSERT INTO issue_receipts(feedback_id, digest) VALUES (?, ?)", (receipt, digest))
    else:
        row = db.execute("SELECT digest FROM issue_receipts WHERE feedback_id = ?", (receipt,)).fetchone()
        if not row or not secrets.compare_digest(row[0], digest):
            raise FeedbackError(HTTPStatus.CONFLICT, "回执与原提交不一致，请重新提交。")


def _invalid_receipt() -> FeedbackError:
    return FeedbackError(HTTPStatus.NOT_FOUND, "问题回执无效。请使用提交成功时生成的完整链接。")


def _authorize_key(db: sqlite3.Connection, receipt: int, key: object) -> None:
    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{64}", key):
        raise _invalid_receipt()
    row = db.execute("SELECT digest FROM issue_receipts WHERE feedback_id = ?", (receipt,)).fetchone()
    if not row or not secrets.compare_digest(row[0], _digest(key)):
        raise _invalid_receipt()


def _authorize(path: Path, receipt: int, key: object) -> None:
    if not path.is_file():
        raise _invalid_receipt()
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        _authorize_key(db, receipt, key)


def feedback_from_receipt(path: Path, value: object) -> dict:
    """Read the original submission only after validating its reporter capability."""
    if not isinstance(value, dict) or value.keys() != {"id", "key"} or not path.is_file():
        raise _invalid_receipt()
    try:
        receipt = _number(value["id"])
    except FeedbackError:
        raise _invalid_receipt() from None
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        _authorize_key(db, receipt, value["key"])
        row = db.execute("SELECT id, category, title, suggestion, diagnostics FROM feedback WHERE id = ?", (receipt,)).fetchone()
    if row is None:
        raise _invalid_receipt()
    try:
        return {**dict(row), "diagnostics": json.loads(row["diagnostics"]) if row["diagnostics"] is not None else None}
    except json.JSONDecodeError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "暂时无法读取所选反馈。") from None


def _same_origin(request, *, write: bool) -> None:
    hosts = request.headers.get_all("Host", [])
    origins = request.headers.get_all("Origin", [])
    site = request.headers.get("Sec-Fetch-Site")
    if (len(hosts) != 1 or site not in {None, "none", "same-origin"}
            or ((write or origins) and origins not in ([f"http://{hosts[0]}"], [f"https://{hosts[0]}"]))):
        raise FeedbackError(HTTPStatus.FORBIDDEN, "请在问题工作台页面操作。")


def _payload(request, limit=32_000) -> dict:
    if request.headers.get_content_type() != "application/json":
        raise FeedbackError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "请使用 JSON 请求。")
    return read_json_object(request, limit=limit)


def _number(value, minimum=1):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
        value = int(value)
    if type(value) is not int or not minimum <= value < 2**63:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请求中的编号无效。")
    return value


STREAM_EVENT_TYPES = {
    "claimed": "RUN_STARTED", "run_finished": "RUN_FINISHED", "run_failed": "RUN_ERROR",
    "step_started": "STEP_STARTED", "step_finished": "STEP_FINISHED",
    "tool_started": "TOOL_CALL_START", "tool_finished": "TOOL_CALL_END",
    "tool_failed": "TOOL_CALL_END", "tool_result": "TOOL_CALL_RESULT",
}


def _stream_event(receipt: int, event: dict) -> dict:
    kind = event["kind"]
    frame = {**event, "type": STREAM_EVENT_TYPES.get(kind, "CUSTOM"), "threadId": f"issue-{receipt}"}
    if event["attempt"]:
        frame["runId"] = f"issue-{receipt}-run-{event['attempt']}"
    if event["step"]:
        frame["stepName"] = event["step"]
    if "tool_call_id" in event:
        frame.update(toolCallId=event["tool_call_id"], toolCallName=event["tool_name"])
    if frame["type"] == "CUSTOM":
        frame["name"] = kind
    return frame


def _events(request, path: Path, receipt: int, cursor: int) -> None:
    # EventSource reconnects using Last-Event-ID. Validate before committing headers.
    batch = issue_store.issue_events(path, receipt, after=cursor)
    request.send_response(HTTPStatus.OK)
    request.send_header("Content-Type", "text/event-stream; charset=utf-8")
    request.send_header("Cache-Control", "no-store")
    request.send_header("X-Accel-Buffering", "no")
    request.end_headers()
    try:
        request.wfile.write(b"retry: 1500\n: connected\n\n")
        deadline = time.monotonic() + 30
        heartbeat = time.monotonic() + 8
        while True:
            for event in batch["events"]:
                cursor = event["id"]
                frame = json.dumps(_stream_event(receipt, event), ensure_ascii=False, separators=(",", ":"))
                request.wfile.write(f"id: {cursor}\ndata: {frame}\n\n".encode())
            now = time.monotonic()
            if now >= deadline:
                break
            if now >= heartbeat:
                request.wfile.write(b": heartbeat\n\n")
                heartbeat = now + 8
            request.wfile.flush()
            time.sleep(0.45)
            batch = issue_store.issue_events(path, receipt, after=cursor)
    except (OSError, sqlite3.Error, FeedbackError):
        # After SSE headers, closing the connection lets the browser resume safely.
        pass
    finally:
        request.close_connection = True


def serve_issue_request(request, path: Path, route: str, query: dict, send_json, *, reporter: bool) -> None:
    """Respond using send_json(payload, status=200, set_cookie=''). Caller validates admin access."""
    base = PROGRESS_PATH if reporter else ISSUES_PATH
    writing = request.command == "POST"
    _same_origin(request, write=writing)
    if not reporter and route == base and not writing:
        before = query.get("before", [None])[0]
        send_json(issue_store.issue_list(path, before=_number(before) if before is not None else None,
                                        status=query.get("status", [None])[0]))
        return
    match = re.fullmatch(re.escape(base) + r"/([0-9]{1,19})(?:/(actions|events|session|ssh-password))?", route)
    if match is None:
        raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到问题接口。")
    receipt, operation = _number(match[1]), match[2]
    if operation == "ssh-password":
        if reporter or not writing:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到问题接口。")
        _payload(request, 512)
        ciphertext = issue_store.saved_ssh_password_ciphertext(path, receipt)
        if ciphertext is None:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "这条反馈没有可用的 SSH 登录密码。")
        send_json({"password": open_ssh_password(ciphertext)})
        return
    if reporter:
        if operation == "session" and writing:
            key = _payload(request, 512).get("key")
            _authorize(path, receipt, key)
            secure = "; Secure" if request.headers.get("Origin", "").startswith("https://") else ""
            cookie = (f"{COOKIE}={key}; Path={base}/{receipt}; Max-Age=2592000; HttpOnly; SameSite=Strict{secure}")
            send_json({"id": receipt}, set_cookie=cookie)
            return
        try:
            cookie = SimpleCookie(request.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            cookie = None
        _authorize(path, receipt, cookie.value if cookie else None)
    if operation == "events" and not writing:
        cursor = request.headers.get("Last-Event-ID") or query.get("after", ["0"])[0]
        _events(request, path, receipt, _number(cursor, 0))
        return
    if operation == "actions" and writing:
        payload = _payload(request)
        action = payload.get("action")
        if not isinstance(action, str):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "请选择处理动作。")
        if reporter and action != "supplement":
            raise FeedbackError(HTTPStatus.FORBIDDEN, "回执仅支持补充问题信息。")
        detail = issue_store.issue_action(path, receipt, action, read_field(payload.get("note", ""), 4000),
                                          _number(payload.get("expected_revision"), 0),
                                          include_ssh_password=not reporter)
    elif not operation and not writing:
        detail = issue_store.issue_detail(path, receipt, include_ssh_password=not reporter)
    else:
        raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到问题接口。")
    if reporter:
        detail["actions"] = [action for action in detail["actions"] if action == "supplement"]
    send_json(detail)
