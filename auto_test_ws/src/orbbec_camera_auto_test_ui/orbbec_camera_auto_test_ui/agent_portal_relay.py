"""Relay the local WALL-E panel to the configured customer chat service."""

from __future__ import annotations

import hashlib
import json
import re
import socket
from contextlib import closing, contextmanager, suppress
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from http.cookies import CookieError, SimpleCookie
from ipaddress import IPv6Address
from threading import Event, Timer
from urllib.parse import urlsplit

from .agent import ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, MAX_MESSAGE_CHARS
from .agent_http import agent_conversation_id, send_agent_stream
from .customer_access import SESSION_SECONDS, customer_portal_url
from .customer_portal import CUSTOMER_COOKIE, SESSION_PATH
from .feedback import FeedbackError, read_field, read_json_object
from .wall_e_control_protocol import CONTROL_PATH, TOKEN_PATTERN


PORTAL_API_PREFIX = "/api/agent/portal"
PORTAL_COOKIE = "orbbec_wall_e_portal"
_TOKEN = re.compile(r"v1\.[0-9a-f]{64}\.[0-9]{1,12}\.[0-9a-f]{64}|[A-Za-z0-9_-]{43}")
_PROPOSAL_ID = re.compile(r"[0-9a-f]{32}")
_MAX_STREAM = 2 * 1024 * 1024
_MAX_HISTORY = 8 * 1024 * 1024
_REMOTE_ERRORS = {400, 401, 403, 404, 409, 413, 429, 502, 503, 504}


def _invalid() -> FeedbackError:
    return FeedbackError(HTTPStatus.BAD_GATEWAY, "托管 WALL-E 返回了无效数据。")


def _text(value: object, max_bytes: int) -> str:
    try:
        if isinstance(value, str) and len(value.encode("utf-8")) <= max_bytes:
            return value
    except UnicodeEncodeError:
        pass
    raise _invalid()


def _object(raw: bytes) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise _invalid() from None
    if not isinstance(data, dict):
        raise _invalid()
    return data


def _json(response, limit: int) -> dict:
    length = response.length
    if response.headers.get_content_type() != "application/json" or length is not None and length > limit:
        raise _invalid()
    data = response.read(limit + 1)
    if len(data) > limit or length is not None and len(data) != length:
        raise _invalid()
    return _object(data)


def _error_text(value: object) -> str:
    message = " ".join(_text(value, 1024).split())
    if not message or not message.isprintable():
        raise _invalid()
    return message


def _remote_error(response) -> FeedbackError:
    if response.status not in _REMOTE_ERRORS:
        return _invalid()
    try:
        message = _error_text(_json(response, 4096).get("error"))
    except FeedbackError:
        message = "托管 WALL-E 暂时无法处理请求。"
    return FeedbackError(HTTPStatus(response.status), message)


def _device(data: object) -> dict:
    if not isinstance(data, dict) or "device" not in data:
        raise _invalid()
    device = data["device"]
    if device is None:
        return {"device": None}
    if not isinstance(device, dict):
        raise _invalid()
    return {"device": {"label": _text(device.get("label"), 480)}}


def _conversation(data: object, expected_id: str | None = None) -> dict:
    if not isinstance(data, dict):
        raise _invalid()
    try:
        received = agent_conversation_id(data.get("id"))
    except FeedbackError:
        raise _invalid() from None
    row = {"id": received, "title": _text(data.get("title"), 1024),
           "created_at": _text(data.get("created_at"), 128), "updated_at": _text(data.get("updated_at"), 128)}
    if expected_id is None:
        return row
    if received != expected_id or not isinstance(data.get("messages"), list) or type(data.get("busy")) is not bool:
        raise _invalid()
    messages = []
    for message in data["messages"]:
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant"):
            raise _invalid()
        messages.append({"role": message["role"], "content": _text(message.get("content"), _MAX_STREAM)})
    return {**row, "messages": messages, "busy": data["busy"], "gateway_offline": data.get("gateway_offline") is True}


def _events(response, *, ssh: bool):
    left = _MAX_STREAM
    while line := response.readline(min(left, 512 * 1024) + 1):
        left -= len(line)
        if left < 0 or len(line) > 512 * 1024 or not line.endswith(b"\n"):
            raise _invalid()
        if not line.strip():
            continue
        event = _object(line)
        kind = event.get("type")
        if kind == "delta":
            yield {"type": "delta", "text": _text(event.get("text"), 512 * 1024)}
        elif kind == "done" and type(event.get("truncated")) is bool:
            result = {"type": "done", "truncated": event["truncated"]}
            proposal = event.get("ssh_proposal")
            if ssh and isinstance(proposal, dict) and not result["truncated"]:
                proposal_id = proposal.get("id")
                if isinstance(proposal_id, str) and _PROPOSAL_ID.fullmatch(proposal_id):
                    result["ssh_proposal"] = {"id": proposal_id, "label": _text(proposal.get("label"), 480),
                                              "device": _text(proposal.get("device"), 480)}
            yield result
            return
        elif kind == "error":
            raise FeedbackError(HTTPStatus.BAD_GATEWAY, _error_text(event.get("error")))
        else:
            raise _invalid()
    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "托管 WALL-E 提前结束回复，请稍后重试。")


class _Portal:
    def __init__(self, url: str):
        parsed = urlsplit(url)
        self.secure = parsed.scheme == "https"
        self.port = parsed.port
        if parsed.netloc.startswith("["):
            if not re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", parsed.netloc) or "%" in parsed.netloc:
                raise ValueError
            self.host = str(IPv6Address(parsed.hostname))
            authority = f"[{self.host}]"
        else:
            self.host = parsed.hostname.encode("idna").decode("ascii").lower()
            if not re.fullmatch(r"[a-z0-9_][a-z0-9_.-]{0,252}", self.host) or parsed.netloc.endswith(":"):
                raise ValueError
            authority = self.host
        if self.port is not None and self.port != (443 if self.secure else 80):
            authority += f":{self.port}"
        self.authority = authority
        self.origin = f"{parsed.scheme}://{authority}"
        self.scope = hashlib.sha256(self.origin.encode("ascii")).hexdigest()

    def token(self, cookie: str) -> str:
        try:
            morsel = SimpleCookie(cookie).get(PORTAL_COOKIE)
        except CookieError:
            return ""
        scope, _, token = (morsel.value if morsel is not None else "").partition(".")
        return token if scope == self.scope and _TOKEN.fullmatch(token) else ""

    def session(self, response) -> tuple[dict, str]:
        data = _json(response, 4096)
        if data.get("ready") is not True:
            raise _invalid()
        values = []
        for header, value in response.getheaders():
            if header.lower() == "set-cookie":
                try:
                    token = SimpleCookie(value).get(CUSTOMER_COOKIE)
                except CookieError:
                    raise _invalid() from None
                if token is not None:
                    values.append(token.value)
        if len(values) != 1 or not _TOKEN.fullmatch(values[0]):
            raise _invalid()
        ready = {"ready": True}
        if self.secure and "ssh_control" in data:
            ready["ssh_control"] = _device(data["ssh_control"])
        cookie = (f"{PORTAL_COOKIE}={self.scope}.{values[0]}; Path={PORTAL_API_PREFIX}; Max-Age={SESSION_SECONDS}; "
                  "HttpOnly; SameSite=Strict")
        return ready, cookie

    @contextmanager
    def response(self, method: str, path: str, token: str, expected: int, body: dict | None, *, stream: bool = False):
        headers = {"Origin": self.origin, "Host": self.authority,
                   "Accept": "application/x-ndjson" if stream else "application/json"}
        if token:
            headers["Cookie"] = f"{CUSTOMER_COOKIE}={token}"
        encoded = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
        connection_type = HTTPSConnection if self.secure else HTTPConnection
        timeout = 195 if stream else 20
        expired = Event()
        timer = None
        try:
            with closing(connection_type(self.host, self.port, timeout=8)) as connection:
                connection.connect()
                network = connection.sock

                def expire() -> None:
                    expired.set()
                    with suppress(OSError):
                        network.shutdown(socket.SHUT_RDWR)

                network.settimeout(timeout)
                timer = Timer(timeout, expire)
                timer.daemon = True
                timer.start()
                connection.request(method, path, encoded, headers)
                with closing(connection.getresponse()) as response:
                    if response.status != expected:
                        raise _remote_error(response)
                    yield response
        except (FeedbackError, OSError, HTTPException) as exc:
            if expired.is_set() or isinstance(exc, TimeoutError):
                raise FeedbackError(HTTPStatus.GATEWAY_TIMEOUT, "连接托管 WALL-E 超时，请稍后重试。") from None
            if isinstance(exc, FeedbackError):
                raise
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法连接托管 WALL-E，请检查服务地址和网络。") from None
        finally:
            if timer is not None:
                timer.cancel()

    @contextmanager
    def stream(self, token: str, body: dict):
        with self.response("POST", ANALYZE_STREAM_PATH, token, HTTPStatus.OK, body, stream=True) as response:
            if response.headers.get_content_type() != "application/x-ndjson":
                raise _invalid()
            yield _events(response, ssh=self.secure)


def configured_portal() -> _Portal | None:
    url = customer_portal_url()
    try:
        return _Portal(url) if url else None
    except (ValueError, AttributeError):
        return None


def _body(request, fields: set[str], limit: int = 1024) -> dict:
    if request.headers.get_content_type() != "application/json":
        raise FeedbackError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "请使用 JSON 请求。")
    body = read_json_object(request, limit=limit)
    if body.keys() != fields:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "托管 WALL-E 请求格式无效。")
    return body


def serve_portal_request(request, path: str) -> None:
    origins, hosts = request.headers.get_all("Origin", []), request.headers.get_all("Host", [])
    if (not request._device_control_local() or len(hosts) != 1
            or not (origins == [f"http://{hosts[0]}"] or request.command == "GET" and not origins)):
        raise FeedbackError(HTTPStatus.FORBIDDEN, "请在客户机的本机测试 Web UI 打开托管 WALL-E。")
    if "?" in request.path or request.command == "GET" and (request.headers.get_all("Content-Length", []) not in ([], ["0"])
                                                               or request.headers.get("Transfer-Encoding") is not None):
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "托管 WALL-E 请求格式无效。")
    portal = configured_portal()
    if portal is None:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "托管 WALL-E 服务地址无效。")
    method = request.command
    suffix = path.removeprefix(PORTAL_API_PREFIX)
    token = portal.token(request.headers.get("Cookie", ""))
    if (method, suffix) == ("POST", "/session"):
        body = _body(request, set())
        with portal.response(method, SESSION_PATH, token, HTTPStatus.OK, body) as response:
            data, cookie = portal.session(response)
        request._send_json(data, set_cookie=cookie)
        return

    detail = method == "GET" and suffix.startswith("/conversations/")
    control = (method, suffix) in {("GET", "/control/status"), ("POST", "/control/bind"),
                                   ("POST", "/control/approve"), ("POST", "/control/dismiss")}
    stream = (method, suffix) == ("POST", "/analyze/stream")
    if not (detail or control or stream or suffix == "/conversations" and method in {"GET", "POST"}):
        raise FeedbackError(HTTPStatus.NOT_FOUND, "托管 WALL-E 接口不存在。")
    if not token:
        raise FeedbackError(HTTPStatus.UNAUTHORIZED, "托管 WALL-E 会话已失效，请重新连接。")
    if stream:
        body = _body(request, {"conversation_id", "question"}, 48_000)
        body["conversation_id"] = agent_conversation_id(body["conversation_id"])
        body["question"] = read_field(body["question"], MAX_MESSAGE_CHARS, required=True)
        send_agent_stream(request, portal.stream(token, body))
        return
    if control and not portal.secure:
        raise FeedbackError(HTTPStatus.NOT_FOUND, "托管 WALL-E 未启用 HTTPS 客户机控制。")
    body = None
    conversation_id = None
    status = HTTPStatus.OK
    if control:
        central_path = CONTROL_PATH + suffix.removeprefix("/control")
        if suffix.endswith("/bind"):
            body = _body(request, {"code"})
            if not isinstance(body["code"], str) or not TOKEN_PATTERN.fullmatch(body["code"]):
                raise FeedbackError(HTTPStatus.BAD_REQUEST, "客户机连接码无效。")
        elif method == "POST":
            body = _body(request, {"conversation_id", "proposal_id"})
            body["conversation_id"] = agent_conversation_id(body["conversation_id"])
            if not isinstance(body["proposal_id"], str) or not _PROPOSAL_ID.fullmatch(body["proposal_id"]):
                raise FeedbackError(HTTPStatus.BAD_REQUEST, "客户机操作编号无效。")
    else:
        central_path = CONVERSATIONS_PATH
        if detail:
            conversation_id = agent_conversation_id(suffix.removeprefix("/conversations/"))
            central_path += f"/{conversation_id}"
        elif method == "POST":
            body = _body(request, set())
            status = HTTPStatus.CREATED
    with portal.response(method, central_path, token, status, body) as response:
        data = _json(response, 64 * 1024 if control else _MAX_HISTORY)
    if control:
        if suffix.endswith(("/bind", "/status")):
            data = _device(data)
        elif suffix.endswith("/dismiss") and data.get("dismissed") is True:
            data = {"dismissed": True}
        elif suffix.endswith("/approve") and type(data.get("exit_code")) is int and type(data.get("truncated")) is bool:
            data = {"exit_code": data["exit_code"], "output": _text(data.get("output"), 16 * 1024),
                    "truncated": data["truncated"]}
        else:
            raise _invalid()
    elif detail or method == "POST":
        data = {"conversation": _conversation(data.get("conversation"), conversation_id)}
    elif isinstance(data.get("conversations"), list):
        data = {"conversations": [_conversation(item) for item in data["conversations"]]}
    else:
        raise _invalid()
    request._send_json(data, status=status)
