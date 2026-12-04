"""The HTTP surface offered to remote WALL-E customers on the feedback listener."""

from __future__ import annotations

import ssl
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

from .agent import (
    ANALYZE_STREAM_PATH, CONVERSATIONS_PATH, MAX_MESSAGE_CHARS, PET_SPRITE_PATH, agent_config_dir, stream_conversation,
)
from .agent_conversations import agent_data_dir
from .agent_http import agent_conversation_id, conversation_response, conversation_store, send_agent_stream
from .customer_access import SESSION_SECONDS, browser_owner, open_browser_session
from .feedback import FeedbackError, read_field, read_json_object
from .wall_e_config import configured_model_presets, model_configured
from .wall_e_control_protocol import CONTROL_PATH, clean_control_reply, control_prompt, control_reply


CUSTOMER_COOKIE = "orbbec_wall_e_customer"
SESSION_PATH = "/api/agent/session"
CONTROL_ROUTES = {"status": "GET", "bind": "POST", "approve": "POST", "dismiss": "POST"}
CLIENT_ROUTES = {f"{CONTROL_PATH}/connect", f"{CONTROL_PATH}/release"}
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


def _remote_control(request):
    forwarded = ("Forwarded", "X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP")
    origin = request.headers.get("Origin")
    if (isinstance(request.connection, ssl.SSLSocket) and not any(name in request.headers for name in forwarded)
            and (origin is None or origin.startswith("https://"))):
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


def serve_customer_request(request, path: str) -> bool:
    """Return False outside the customer surface so the feedback routes remain independent."""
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
    store = conversation_store(agent_data_dir() / "customers")
    if path == ANALYZE_STREAM_PATH:
        payload = _payload(request, 48_000)
        conversation_id = agent_conversation_id(payload.get("conversation_id"))
        question = _customer_question(payload, agent_config_dir())
        if not model_configured(agent_config_dir()):
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "模型服务暂不可用，请联系服务管理员。")
        access = control.access(owner) if control is not None and not question.startswith("/") else None
        reply = stream_conversation(store, owner, conversation_id, question, None,
                                    control_context=control_prompt(access.actions) if access is not None else "")
        if access is not None:
            reply = control_reply(reply, lambda action: control.propose(access, conversation_id, action))
        send_agent_stream(request, reply, finish_on_disconnect=True)
    else:
        create = request.command == "POST"
        if create:
            _payload(request, 1024)
        conversation_id = agent_conversation_id(path[len(CONVERSATIONS_PATH) + 1:]) if detail else None
        body, status = conversation_response(store, owner, conversation_id=conversation_id, create=create)
        if detail:
            for row in body["conversation"]["messages"]:
                if row["role"] == "assistant":
                    row["content"] = clean_control_reply(row["content"])
        request.send_json(status, body)
    return True
