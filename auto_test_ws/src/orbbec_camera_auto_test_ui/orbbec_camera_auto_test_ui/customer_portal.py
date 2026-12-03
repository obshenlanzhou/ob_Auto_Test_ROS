"""The HTTP surface offered to remote WALL-E customers on the feedback listener."""

from __future__ import annotations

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


CUSTOMER_COOKIE = "orbbec_wall_e_customer"
SESSION_PATH = "/api/agent/session"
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


def serve_customer_request(request, path: str) -> bool:
    """Return False outside the customer surface so the feedback routes remain independent."""
    if request.command == "GET" and path in PORTAL_FILES:
        relative, mime = PORTAL_FILES[path]
        request.send_body(HTTPStatus.OK, (Path(__file__).parent / relative).read_bytes(), mime)
        return True
    detail = request.command == "GET" and path.startswith(CONVERSATIONS_PATH + "/")
    if path != CONVERSATIONS_PATH and not detail and not (
        request.command == "POST" and path in {SESSION_PATH, ANALYZE_STREAM_PATH}
    ):
        return False

    _check_origin(request)
    if path == SESSION_PATH:
        _payload(request, 1024)
        session = open_browser_session(agent_config_dir(), _session(request))
        request.send_json(HTTPStatus.OK, {"ready": True}, cookie=_cookie(request, session))
        return True

    owner = _owner(request)
    store = conversation_store(agent_data_dir() / "customers")
    if path == ANALYZE_STREAM_PATH:
        payload = _payload(request, 48_000)
        conversation_id = agent_conversation_id(payload.get("conversation_id"))
        question = _customer_question(payload, agent_config_dir())
        if not model_configured(agent_config_dir()):
            raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "模型服务暂不可用，请联系服务管理员。")
        reply = stream_conversation(store, owner, conversation_id, question, None)
        send_agent_stream(request, reply, finish_on_disconnect=True)
    else:
        create = request.command == "POST"
        if create:
            _payload(request, 1024)
        conversation_id = agent_conversation_id(path[len(CONVERSATIONS_PATH) + 1:]) if detail else None
        body, status = conversation_response(store, owner, conversation_id=conversation_id, create=create)
        request.send_json(status, body)
    return True
