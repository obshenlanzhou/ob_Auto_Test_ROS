"""The HTTP surface offered to remote WALL-E customers on the feedback listener."""

from __future__ import annotations

import re
import ssl
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from ipaddress import IPv6Address, ip_address
from pathlib import Path
from urllib.parse import urlsplit

from .agent import (
    ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, MAX_MESSAGE_CHARS, PET_SPRITE_PATH, agent_config_dir, stream_conversation,
)
from .agent_conversations import agent_data_dir
from .agent_http import agent_conversation_id, conversation_response, conversation_store, send_agent_stream
from .customer_access import SESSION_SECONDS, browser_owner, open_browser_session, open_panel_session, panel_owner
from .feedback import FeedbackError, read_field, read_json_object
from .issue_http import feedback_from_receipt
from .wall_e_config import configured_model_presets, model_configured
from .wall_e_control_protocol import CONTROL_PATH, clean_control_reply, control_prompt, control_reply


CUSTOMER_COOKIE = "orbbec_wall_e_customer"
SESSION_PATH = "/api/agent/session"
PANEL_PATH = "/api/agent/panel"
CONTROL_ROUTES = {"status": "GET", "bind": "POST", "approve": "POST", "dismiss": "POST"}
CLIENT_ROUTES = {f"{CONTROL_PATH}/connect", f"{CONTROL_PATH}/release"}
PANEL_ROUTES = {
    "/session": ("POST",), "/conversations": ("GET", "POST"), "/analyze/stream": ("POST",),
    **{f"/control/{operation}": (method,) for operation, method in CONTROL_ROUTES.items()},
}
_LOOPBACK_ORIGIN = re.compile(r"https?://(?:localhost|[0-9.]+|\[[0-9a-f:.]+\])(?::[0-9]{1,5})?")
PORTAL_FILES = {
    "/wall-e": ("templates/customer_agent.html", "text/html; charset=utf-8"),
    "/static/customer-agent.css": ("static/customer-agent.css", "text/css; charset=utf-8"),
    "/static/customer-agent.js": ("static/customer-agent.js", "text/javascript; charset=utf-8"),
    "/static/agent-pet.css": ("static/agent-pet.css", "text/css; charset=utf-8"),
    "/static/agent-pet.js": ("static/agent-pet.js", "text/javascript; charset=utf-8"),
    "/static/agent-stream.js": ("static/agent-stream.js", "text/javascript; charset=utf-8"),
    "/static/markdown.js": ("static/markdown.js", "text/javascript; charset=utf-8"),
    "/static/assets/agent-avatar.webp": ("static/assets/agent-avatar.webp", "image/webp"),
    PET_SPRITE_PATH: (PET_SPRITE_PATH.lstrip("/"), "image/webp"),
}


def _check_origin(request) -> None:
    origins = request.headers.get_all("Origin", [])
    hosts = request.headers.get_all("Host", [])
    same_site = request.headers.get("Sec-Fetch-Site") in {None, "none", "same-origin"}
    host = hosts[0] if len(hosts) == 1 else ""
    same_origin = len(origins) == 1 and origins[0] in {f"http://{host}", f"https://{host}"}
    if not host or not same_site or not (same_origin or (not origins and request.command == "GET")):
        raise FeedbackError(HTTPStatus.FORBIDDEN, "请在当前 WALL-E 页面操作。")


def _payload(request, limit: int) -> dict:
    if request.headers.get_content_type() != "application/json":
        raise FeedbackError(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "请使用 JSON 请求。")
    return read_json_object(request, limit=limit)


def _cookie(request, value: str) -> str:
    secure = "; Secure" if request.headers["Origin"].startswith("https://") else ""
    return (f"{CUSTOMER_COOKIE}={value}; Path=/api/agent; Max-Age={SESSION_SECONDS}; "
            f"HttpOnly; SameSite=Strict{secure}")


def _session(request) -> str:
    try:
        morsel = SimpleCookie(request.headers.get("Cookie", "")).get(CUSTOMER_COOKIE)
    except CookieError:
        morsel = None
    return morsel.value if morsel else ""


def _owner(request) -> str:
    owner = browser_owner(agent_config_dir(), _session(request))
    if owner is None:
        raise FeedbackError(HTTPStatus.UNAUTHORIZED, "请允许此站点保存 Cookie，然后重新打开 WALL-E。")
    return owner


def _customer_question(payload: dict, config_dir: Path) -> str:
    if payload.get("feedback_id") is not None:
        raise FeedbackError(HTTPStatus.FORBIDDEN, "客户对话无法关联服务器反馈。")
    question = read_field(payload.get("question"), MAX_MESSAGE_CHARS, required=True)
    if not question.startswith(("/", "!")):
        return question
    command, *args = question.split(maxsplit=1)
    if command == "/orbbec-camera-use":
        return question
    if not args and command in {"/compact", "/dream", "/dream-log", "/model"}:
        return question
    if command == "/model" and args and args[0] in configured_model_presets(config_dir):
        return question
    raise FeedbackError(HTTPStatus.FORBIDDEN, "客户对话不支持这条指令。")


def _remote_control(request, *, panel: bool = False):
    forwarded = ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP")
    origin = request.headers.get("Origin")
    if (isinstance(request.connection, ssl.SSLSocket) and not any(name in request.headers for name in forwarded)
            and (panel or origin is None or origin.startswith("https://"))):
        return request.remote_control
    return None


def _serve_control(request, control, owner: str, operation: str) -> None:
    if operation == "status":
        result = control.status(owner, verify=True)
    else:
        payload = _payload(request, 1024)
        expected = {"code"} if operation == "bind" else {"proposal_id", "conversation_id"}
        if payload.keys() != expected:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "客户机控制请求格式无效。")
        if operation == "bind":
            result = control.bind(owner, request.client_address[0], payload["code"])
        else:
            conversation_id = agent_conversation_id(payload["conversation_id"])
            result = control.resolve(owner, conversation_id, payload["proposal_id"], approve=operation == "approve")
    request.send_json(HTTPStatus.OK, result)


def _serve_client_control(request, path: str) -> None:
    control = _remote_control(request)
    if control is None:
        raise FeedbackError(HTTPStatus.NOT_FOUND, "此连接未启用客户机 SSH 控制。")
    if ("Origin" in request.headers or "Sec-Fetch-Site" in request.headers
            or len(request.headers.get_all("Host", [])) != 1):
        raise FeedbackError(HTTPStatus.FORBIDDEN, "请从客户机的本机测试 Web UI 开启控制。")
    peer = request.client_address[0]
    payload = _payload(request, 8192)
    if path == f"{CONTROL_PATH}/connect":
        try:
            result = control.connect(peer, payload)
        finally:
            payload.pop("password", None)
    else:
        if payload.keys() != {"token"}:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "客户机控制请求格式无效。")
        result = control.release(peer, payload["token"])
    request.send_json(HTTPStatus.OK, result)


def _panel_scope(request) -> tuple[str, str]:
    origins = request.headers.get_all("Origin", [])
    hosts = request.headers.get_all("Host", [])
    origin = origins[0] if len(origins) == 1 else ""
    host = hosts[0] if len(hosts) == 1 else ""
    if not host or len(host) > 300 or not host.isascii() or not host.isprintable() or " " in host:
        raise FeedbackError(HTTPStatus.FORBIDDEN, "请从本机测试页面连接 WALL-E。")
    try:
        if not _LOOPBACK_ORIGIN.fullmatch(origin):
            raise ValueError
        parsed = urlsplit(origin)
        if parsed.port == 0:
            raise ValueError
        if parsed.hostname != "localhost":
            address = ip_address(parsed.hostname)
            if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
                address = address.ipv4_mapped
            if not address.is_loopback:
                raise ValueError
    except ValueError:
        raise FeedbackError(HTTPStatus.FORBIDDEN, "请从本机测试页面连接 WALL-E。") from None
    scheme = "https" if isinstance(request.connection, ssl.SSLSocket) else "http"
    return origin, f"{scheme}://{host.lower()}"


def _panel_method(request, suffix: str) -> tuple[str, str | None]:
    methods = PANEL_ROUTES.get(suffix)
    detail = None
    if suffix.startswith("/conversations/"):
        detail = agent_conversation_id(suffix.removeprefix("/conversations/"))
        methods = ("GET",)
    preflight = request.command == "OPTIONS"
    method = request.headers.get_all("Access-Control-Request-Method", []) if preflight else [request.command]
    if "?" in request.path or methods is None or len(method) != 1 or method[0] not in methods:
        raise FeedbackError(HTTPStatus.NOT_FOUND, "本机测试助手接口不存在。")
    return method[0], detail


def _panel_preflight(request, method: str, origin: str) -> None:
    allowed = {"authorization", "content-type"}
    raw = request.headers.get_all("Access-Control-Request-Headers", [])
    if len(raw) > 1 or raw and (len(raw[0]) > 128 or {part.strip().lower() for part in raw[0].split(",")} - allowed):
        raise FeedbackError(HTTPStatus.FORBIDDEN, "本机测试助手请求头无效。")
    private = request.headers.get_all("Access-Control-Request-Private-Network", [])
    if private not in ([], ["true"]):
        raise FeedbackError(HTTPStatus.FORBIDDEN, "本机测试助手请求头无效。")
    request.panel_cors_origin = origin
    request.send_response(HTTPStatus.NO_CONTENT)
    request.send_header("Access-Control-Allow-Methods", method)
    request.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
    if private:
        request.send_header("Access-Control-Allow-Private-Network", "true")
    request.send_header("Cache-Control", "no-store")
    request.end_headers()


def _panel_owner(request, config_dir: Path, *, origin: str, issuer: str, session: bool) -> str | None:
    headers = request.headers.get_all("Authorization", [])
    if session and not headers:
        return None
    if len(headers) == 1 and headers[0].startswith("Bearer "):
        owner = panel_owner(config_dir, headers[0][7:], origin=origin, issuer=issuer)
        if owner is not None:
            return owner
    raise FeedbackError(HTTPStatus.UNAUTHORIZED, "本机测试助手会话已失效，请重新连接。")


def _serve_panel(request, suffix: str) -> None:
    method, detail = _panel_method(request, suffix)
    origin, issuer = _panel_scope(request)
    if request.command == "OPTIONS":
        _panel_preflight(request, method, origin)
        return
    request.panel_cors_origin = origin
    config_dir = agent_config_dir()
    owner = _panel_owner(request, config_dir, origin=origin, issuer=issuer, session=suffix == "/session")
    control = _remote_control(request, panel=True)
    if suffix == "/session":
        if _payload(request, 1024):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "本机测试助手会话请求格式无效。")
        token = open_panel_session(config_dir, owner, origin=origin, issuer=issuer)
        body = {"ready": True, "token": token}
        if control is not None:
            body["ssh_control"] = control.status(panel_owner(config_dir, token, origin=origin, issuer=issuer))
        request.send_json(HTTPStatus.OK, body)
    elif suffix.startswith("/control/"):
        if control is None:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "此连接未启用客户机 SSH 控制。")
        _serve_control(request, control, owner, suffix.removeprefix("/control/"))
    else:
        _serve_chat(request, owner, control, stream=suffix == "/analyze/stream", detail=detail, panel=True)


def _serve_chat(request, owner: str, control, *, stream: bool, detail: str | None = None, panel: bool = False) -> None:
    store = conversation_store(agent_data_dir() / "customers")
    if stream:
        payload = _payload(request, 48_000)
        required = {"conversation_id", "question"}
        if panel and not required <= payload.keys() <= required | {"feedback_receipt", "device_control"}:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "本机测试助手对话请求格式无效。")
        if "device_control" in payload and payload["device_control"] is not False:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "设备控制选项无效。")
        conversation_id = agent_conversation_id(payload.get("conversation_id"))
        question = _customer_question(payload, agent_config_dir())
        feedback = None
        if "feedback_receipt" in payload:
            if question.startswith("/") and question.split(maxsplit=1)[0] != "/orbbec-camera-use":
                raise FeedbackError(HTTPStatus.BAD_REQUEST, "该快捷指令无法关联反馈，请使用普通提问。")
            feedback = feedback_from_receipt(request.database, payload["feedback_receipt"])
        if not model_configured(agent_config_dir()):
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "模型服务暂不可用，请联系服务管理员。")
        access = (control.access(owner) if control is not None and "device_control" not in payload
                  and not question.startswith("/") else None)
        reply = stream_conversation(store, owner, conversation_id, question, feedback,
                                    control_context=control_prompt(access.actions) if access is not None else "")
        if access is not None:
            reply = control_reply(reply, lambda action: control.propose(access, conversation_id, action))
        send_agent_stream(request, reply, finish_on_disconnect=True)
    else:
        create = request.command == "POST"
        if create:
            payload = _payload(request, 1024)
            if panel and payload:
                raise FeedbackError(HTTPStatus.BAD_REQUEST, "本机测试助手对话请求格式无效。")
        body, status = conversation_response(store, owner, conversation_id=detail, create=create)
        if detail is not None:
            for row in body["conversation"]["messages"]:
                if row["role"] == "assistant":
                    row["content"] = clean_control_reply(row["content"])
        request.send_json(status, body)


def serve_customer_request(request, path: str) -> bool:
    """Return False outside the customer surface so the feedback routes remain independent."""
    if path.startswith(PANEL_PATH + "/"):
        _serve_panel(request, path.removeprefix(PANEL_PATH))
        return True
    if request.command == "GET" and path in PORTAL_FILES:
        relative, mime = PORTAL_FILES[path]
        request.send_body(HTTPStatus.OK, (Path(__file__).parent / relative).read_bytes(), mime)
        return True
    if request.command == "POST" and path in CLIENT_ROUTES:
        _serve_client_control(request, path)
        return True
    detail = request.command == "GET" and path.startswith(CONVERSATIONS_PATH + "/")
    operation = path.removeprefix(CONTROL_PATH + "/") if path.startswith(CONTROL_PATH + "/") else ""
    control_route = CONTROL_ROUTES.get(operation) == request.command
    if path != CONVERSATIONS_PATH and not detail and not control_route and not (
        request.command == "POST" and path in {SESSION_PATH, ANALYZE_STREAM_PATH}
    ):
        return False

    _check_origin(request)
    control = _remote_control(request)
    if control_route:
        if control is None:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "此连接未启用客户机 SSH 控制。")
        _serve_control(request, control, _owner(request), operation)
        return True
    if path == SESSION_PATH:
        _payload(request, 1024)
        config_dir = agent_config_dir()
        session = open_browser_session(config_dir, _session(request))
        body = {"ready": True}
        if control is not None:
            body["ssh_control"] = control.status(browser_owner(config_dir, session))
        request.send_json(HTTPStatus.OK, body, cookie=_cookie(request, session))
        return True

    owner = _owner(request)
    conversation_id = agent_conversation_id(path[len(CONVERSATIONS_PATH) + 1:]) if detail else None
    _serve_chat(request, owner, control, stream=path == ANALYZE_STREAM_PATH, detail=conversation_id)
    return True
