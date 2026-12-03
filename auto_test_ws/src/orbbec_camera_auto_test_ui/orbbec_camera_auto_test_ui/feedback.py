from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import ssl
from collections.abc import Iterator
from contextlib import closing
from http import HTTPStatus
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler
from ipaddress import IPv6Address, ip_address, ip_network
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import SplitResult, urlsplit


CHECKOUT_ROOT = Path(__file__).resolve().parents[4]
SUBMIT_PATH = "/api/feedback"
TEST_ISSUE_PATH = "/api/feedback/test-issue"
ATTACHED_ISSUE_PATH = f"{TEST_ISSUE_PATH}/diagnostics"
LOG_ISSUE_PATH = f"{TEST_ISSUE_PATH}/log"
REMOTE_ISSUE_PATH = f"{TEST_ISSUE_PATH}/remote-log"
SUBMISSION_PATHS = {SUBMIT_PATH, TEST_ISSUE_PATH, ATTACHED_ISSUE_PATH, LOG_ISSUE_PATH}
CAPTURE_PATH = "/api/feedback/diagnostics"
SSH_INFO_PATH = "/api/feedback/ssh"
TASK_SUMMARY_PATH = "/api/feedback/task-summary"
INBOX_PATH = "/api/feedback/inbox"
INBOX_PAGE_SIZE = 30
DEFAULT_PORT = 8765
DEFAULT_FEEDBACK_URL = f"http://10.11.48.110:{DEFAULT_PORT}"
MAX_BYTES = 16_000
DIAGNOSTICS_BYTES = 64_000
DIAGNOSTICS_VERSION = 1
ISSUE_DETAILS_VERSION = 2
SUMMARY_MAX_BYTES = 256 * 1024
ATTACHED_ISSUE_BYTES = SUMMARY_MAX_BYTES * 2 + 32_000
IO_TIMEOUT = 8
REMOTE_SUBMISSION_TIMEOUT = 20
LAN_FEEDBACK_NETWORKS = tuple(ip_network(network) for network in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7",
))
RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,191}")
SSH_USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")
DEFAULT_CATEGORY = "tool_suggestion"
TEST_ISSUE_CATEGORY = "test_issue"
DEFAULT_TITLES = {DEFAULT_CATEGORY: "工具优化", TEST_ISSUE_CATEGORY: "测试问题"}
WORKFLOW_TRANSITIONS = {
    "pending": {"in_progress"},
    "in_progress": {"blocked", "resolved"},
    "blocked": {"in_progress"},
    "resolved": {"in_progress"},
}


class FeedbackSubmission(NamedTuple):
    request_id: str
    title: str
    suggestion: str
    category: str
    diagnostics: dict[str, Any] | None = None


class FeedbackError(ValueError):
    def __init__(self, status: HTTPStatus, message: str):
        super().__init__(message)
        self.status = status


def default_database() -> Path:
    if path := os.environ.get("ORBBEC_FEEDBACK_DATABASE"):
        return Path(path).expanduser()
    database = CHECKOUT_ROOT / "feedback.sqlite3"
    state_dir = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    legacy_database = state_dir / "orbbec-auto-test" / "feedback.sqlite3"
    if not database.exists() and legacy_database.is_file():
        return legacy_database
    return database


def feedback_columns(database: sqlite3.Connection) -> set[str]:
    return {column[1] for column in database.execute("PRAGMA table_info(feedback)")}


def _has_workflow_events(database: sqlite3.Connection) -> bool:
    return database.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'feedback_workflow_events'"
    ).fetchone() is not None


def _feedback_list_query(database: sqlite3.Connection, *, workflow: bool) -> str:
    columns = feedback_columns(database)
    category = "category" if "category" in columns else f"'{DEFAULT_CATEGORY}' AS category"
    attached = "diagnostics IS NOT NULL" if "diagnostics" in columns else "0"
    fields = f"id, received_at, title, suggestion, {category}, {attached} AS has_diagnostics"
    if not workflow:
        return f"SELECT {fields} FROM feedback"
    if not _has_workflow_events(database):
        return f"SELECT {fields}, 'pending' AS status, 0 AS revision, received_at AS updated_at FROM feedback"
    return f"""
        SELECT {fields}, COALESCE(e.status, 'pending') AS status,
               COALESCE(e.revision, 0) AS revision, COALESCE(e.created_at, received_at) AS updated_at
        FROM feedback LEFT JOIN feedback_workflow_events AS e
          ON e.feedback_id = feedback.id AND e.revision = (
              SELECT MAX(revision) FROM feedback_workflow_events WHERE feedback_id = feedback.id
          )
    """


def _feedback_rows(
    database: sqlite3.Connection, select: str, before: int | None, limit: int, status: str | None = None,
) -> Iterator[dict]:
    predicates = []
    params = []
    if before is not None:
        predicates.append("id < ?")
        params.append(before)
    if status is not None:
        predicates.append("status = ?")
        params.append(status)
    where = " WHERE " + " AND ".join(predicates) if predicates else ""
    for row in database.execute(f"SELECT * FROM ({select}){where} ORDER BY id DESC LIMIT ?", (*params, limit)):
        yield {**dict(row), "has_diagnostics": bool(row["has_diagnostics"])}


def list_feedback(path: Path, *, before: int | None = None, limit: int = -1) -> Iterator[dict]:
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as database:
        database.row_factory = sqlite3.Row
        yield from _feedback_rows(database, _feedback_list_query(database, workflow=False), before, limit)


def feedback_inbox_page(path: Path, *, before: int | None, status: str | None, overview: bool) -> dict:
    if status is not None and status not in WORKFLOW_TRANSITIONS:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "反馈处理状态无效。")
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as database:
        database.row_factory = sqlite3.Row
        database.execute("BEGIN")
        select = _feedback_list_query(database, workflow=True)
        rows = list(_feedback_rows(database, select, before, INBOX_PAGE_SIZE + 1, status))
        page = rows[:INBOX_PAGE_SIZE]
        result = {"entries": page, "next_before": page[-1]["id"] if len(rows) > INBOX_PAGE_SIZE else None}
        if overview:
            counts = dict.fromkeys(WORKFLOW_TRANSITIONS, 0)
            counts.update(database.execute(f"SELECT status, COUNT(*) FROM ({select}) GROUP BY status"))
            result["counts"] = counts
        return result


def feedback_workflow(path: Path, receipt: int) -> dict:
    """Read the manual history recorded before the Agent workspace was installed."""
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as database:
        database.row_factory = sqlite3.Row
        database.execute("BEGIN")
        row = database.execute("SELECT received_at FROM feedback WHERE id = ?", (receipt,)).fetchone()
        if row is None:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到这条反馈。")
        events = [{"status": "pending", "note": "", "created_at": row["received_at"]}]
        if _has_workflow_events(database):
            events.extend(dict(event) for event in database.execute("""
                SELECT status, note, created_at FROM feedback_workflow_events
                WHERE feedback_id = ? ORDER BY revision
            """, (receipt,)))
        return {"status": events[-1]["status"], "updated_at": events[-1]["created_at"],
                "revision": len(events) - 1, "events": events}


def get_feedback_record(path: Path, receipt: int) -> dict | None:
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as database:
        database.row_factory = sqlite3.Row
        columns = feedback_columns(database)
        category = "category" if "category" in columns else f"'{DEFAULT_CATEGORY}' AS category"
        diagnostics = "diagnostics" if "diagnostics" in columns else "NULL AS diagnostics"
        row = database.execute(
            f"SELECT id, received_at, {category}, title, suggestion, {diagnostics} FROM feedback WHERE id = ?",
            (receipt,),
        ).fetchone()
        if row is None:
            return None
        raw = row["diagnostics"]
        return {**dict(row), "diagnostics": json.loads(raw) if raw is not None else None}


def get_feedback_diagnostics(path: Path, receipt: int) -> dict | None:
    record = get_feedback_record(path, receipt)
    return record if record is not None and record["diagnostics"] is not None else None


def read_feedback_json(
    request: BaseHTTPRequestHandler, *, require_origin: bool, limit: int = MAX_BYTES
) -> dict:
    origin = request.headers.get("Origin")
    if request.headers.get_content_type() != "application/json" or (
        (require_origin or origin is not None)
        and origin not in {f"http://{request.headers.get('Host', '')}", f"https://{request.headers.get('Host', '')}"}
    ):
        raise FeedbackError(HTTPStatus.FORBIDDEN, "请在问题反馈页面提交。")

    return read_json_object(request, limit=limit)


def read_json_object(request: BaseHTTPRequestHandler, *, limit: int) -> dict:
    """Read one bounded JSON object after a route has validated its origin and content type."""
    try:
        lengths = request.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or request.headers.get("Transfer-Encoding") is not None:
            raise ValueError
        length = int(lengths[0])
        if length <= 0:
            raise ValueError
        if length > limit:
            raise FeedbackError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "请求内容过长，请精简后提交。")
        previous_timeout = request.connection.gettimeout()
        request.connection.settimeout(IO_TIMEOUT)
        try:
            body = request.rfile.read(length)
        finally:
            request.connection.settimeout(previous_timeout)
        if len(body) != length:
            raise ValueError
        data = json.loads(body.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError
    except FeedbackError:
        raise
    except TimeoutError as exc:
        raise FeedbackError(HTTPStatus.REQUEST_TIMEOUT, "提交超时，请重试。") from exc
    except (ValueError, RecursionError) as exc:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请求格式无效。") from exc
    return data


def encode_diagnostics(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def read_summary(value: object, label: str = "summary.md") -> str:
    if (not isinstance(value, str) or not value.strip() or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value)):
        raise FeedbackError(HTTPStatus.BAD_REQUEST, f"{label} 必须是非空的 UTF-8 文本。")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, f"{label} 必须使用 UTF-8 编码。") from exc
    if size > SUMMARY_MAX_BYTES:
        raise FeedbackError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"{label} 超过 256 KiB。")
    return value


def _valid_ssh_host(host: object) -> bool:
    if not isinstance(host, str) or not 0 < len(host) <= 253:
        return False
    if ":" in host:
        try:
            IPv6Address(host)
        except ValueError:
            return False
        return re.fullmatch(r"[0-9a-fA-F:.]+(?:%[A-Za-z0-9_.-]+)?", host) is not None
    return re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", host) is not None


def _read_issue_details(value: dict) -> dict:
    details: dict[str, Any] = {"schema_version": ISSUE_DETAILS_VERSION}
    if ssh := value.get("ssh"):
        if not isinstance(ssh, dict):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "SSH 连接信息格式无效。")
        host, username, port = (ssh.get(key) for key in ("host", "username", "port"))
        if (not _valid_ssh_host(host) or not isinstance(username, str)
                or not SSH_USERNAME_PATTERN.fullmatch(username)
                or type(port) is not int or not 1 <= port <= 65535):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "请填写有效的 SSH 地址、用户名和端口。")
        details["ssh"] = {"host": host, "username": username, "port": port}
    if task := value.get("task"):
        run_id = task.get("run_id") if isinstance(task, dict) else None
        if not isinstance(run_id, str) or not RUN_ID_PATTERN.fullmatch(run_id):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "测试任务编号无效。")
        details["task"] = {"run_id": run_id, **{
            key: read_field(task.get(key, ""), 120) for key in ("status", "mode", "test_id")
        }}
    if summary := value.get("summary"):
        if not isinstance(summary, dict) or summary.get("filename") != "summary.md":
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "请选择 summary.md。")
        details["summary"] = {
            "filename": "summary.md", "content": read_summary(summary.get("content")),
            "source": read_field(summary.get("source", ""), 320),
        }
    if "log" in value:
        log = value["log"]
        name = log.get("filename") if isinstance(log, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"[\w .()-]{1,116}\.(?:log|txt)", name, re.I):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "请选择 .log 或 .txt 文本日志。")
        details["log"] = {"filename": name, "content": read_summary(log.get("content"), "日志")}
    if len(details) == 1:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请添加日志、SSH 信息、测试任务或 summary.md。")
    return details


def read_diagnostics(value: object) -> dict:
    if isinstance(value, dict) and type(value.get("schema_version")) is int and value["schema_version"] == ISSUE_DETAILS_VERSION:
        return _read_issue_details(value)
    if (not isinstance(value, dict) or type(value.get("schema_version")) is not int
            or value["schema_version"] != DIAGNOSTICS_VERSION
            or not all(isinstance(value.get(key), dict) for key in ("host", "scenario", "devices"))):
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请选择本工具生成的诊断 JSON。")
    try:
        size = len(encode_diagnostics(value).encode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "诊断资料格式无效。") from exc
    if size > DIAGNOSTICS_BYTES:
        raise FeedbackError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "诊断资料过长，请重新采集。")
    return value


def read_submission(request: BaseHTTPRequestHandler, *, require_origin: bool) -> FeedbackSubmission:
    route = urlsplit(request.path).path
    attached_route = route in {ATTACHED_ISSUE_PATH, LOG_ISSUE_PATH}
    limit = ATTACHED_ISSUE_BYTES * 2 if route == LOG_ISSUE_PATH else ATTACHED_ISSUE_BYTES
    data = read_feedback_json(
        request, require_origin=require_origin, limit=limit if attached_route else MAX_BYTES,
    )
    return _parse_submission(data, route)


def _parse_submission(data: dict, route: str) -> FeedbackSubmission:
    request_id = data.get("request_id")
    if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-f]{32}", request_id):
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "反馈格式无效。")
    category = data.get("category", DEFAULT_CATEGORY)
    if not isinstance(category, str) or category not in DEFAULT_TITLES:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请选择有效的反馈类型。")
    title = read_field(data.get("title", ""), 100)
    suggestion = read_field(data.get("suggestion", ""), 1500)
    diagnostics = data.get("diagnostics")
    remote = route == REMOTE_ISSUE_PATH
    if remote and category != TEST_ISSUE_CATEGORY:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "远程日志仅用于测试问题反馈。")
    if remote and diagnostics is not None:
        if (not isinstance(diagnostics, dict) or diagnostics.get("schema_version") != ISSUE_DETAILS_VERSION
                or "ssh" in diagnostics):
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "远程日志反馈的附件格式无效。")
    attached_route = route in {ATTACHED_ISSUE_PATH, LOG_ISSUE_PATH} or (remote and diagnostics is not None)
    if attached_route and category == TEST_ISSUE_CATEGORY:
        diagnostics = read_diagnostics(diagnostics)
        if route == LOG_ISSUE_PATH and "log" not in diagnostics:
            raise FeedbackError(HTTPStatus.BAD_REQUEST, "请添加要分析的日志。")
    elif diagnostics is not None or attached_route:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "诊断资料仅用于测试问题反馈。")
    return FeedbackSubmission(request_id, " ".join(title.split()) or DEFAULT_TITLES[category], suggestion, category,
                              diagnostics)


def read_remote_submission(
    request: BaseHTTPRequestHandler, *, require_origin: bool,
) -> tuple[FeedbackSubmission, str, object]:
    data = read_feedback_json(request, require_origin=require_origin, limit=ATTACHED_ISSUE_BYTES * 2)
    password = data.pop("ssh_password", None)
    try:
        valid = (isinstance(password, str) and 0 < len(password.encode("utf-8")) <= 1024
                 and not re.search(r"[\x00\r\n]", password))
    except UnicodeEncodeError:
        valid = False
    if not valid:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "请输入有效的设备 SSH 登录密码。")
    return _parse_submission(data, REMOTE_ISSUE_PATH), password, data.get("source")


def read_field(value: object, limit: int, *, required: bool = False) -> str:
    if isinstance(value, str):
        value = value.strip()
        try:
            if len(value.encode("utf-16-le")) <= limit * 2 and (value or not required):
                return value
        except UnicodeEncodeError:
            pass
    raise FeedbackError(HTTPStatus.BAD_REQUEST, "请检查必填内容和字数限制。")


def _receiver_url() -> SplitResult:
    base_url = os.environ.get("ORBBEC_FEEDBACK_URL") or DEFAULT_FEEDBACK_URL
    try:
        url = urlsplit(base_url.strip())
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username is not None
                or url.port == 0 or url.path not in {"", "/"} or url.query or url.fragment):
            raise ValueError
        return url
    except ValueError as exc:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "反馈服务器地址配置无效。") from exc


def is_lan_feedback_address(host: str) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return False
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback or any(address in network for network in LAN_FEEDBACK_NETWORKS)


def remote_feedback_available() -> bool:
    try:
        url = _receiver_url()
        if url.scheme == "https" or is_lan_feedback_address(url.hostname):
            return True
        addresses = socket.getaddrinfo(url.hostname, url.port, type=socket.SOCK_STREAM)
        return bool(addresses) and all(is_lan_feedback_address(endpoint[4][0]) for endpoint in addresses)
    except (FeedbackError, OSError):
        return False


def forward_submission(
    submission: FeedbackSubmission, tracking_key: str = "", *, source: dict | None = None, ssh_password: str = "",
) -> dict:
    url = _receiver_url()
    connection_type = HTTPSConnection if url.scheme == "https" else HTTPConnection
    connection = connection_type(url.hostname, url.port,
                                 timeout=REMOTE_SUBMISSION_TIMEOUT if source is not None else IO_TIMEOUT)

    try:
        if source is not None and url.scheme == "http":
            connection.connect()
            if not is_lan_feedback_address(connection.sock.getpeername()[0]):
                raise FeedbackError(HTTPStatus.UPGRADE_REQUIRED, "公网反馈地址需要使用 HTTPS 自动取日志。")
        payload = submission._asdict()
        # An older receiver must reject the request before storing feedback without the attachment.
        path = ATTACHED_ISSUE_PATH if submission.diagnostics is not None else (
            TEST_ISSUE_PATH if submission.category == TEST_ISSUE_CATEGORY else SUBMIT_PATH
        )
        if submission.diagnostics and "log" in submission.diagnostics:
            path = LOG_ISSUE_PATH
        if source is not None:
            path = REMOTE_ISSUE_PATH
            payload.update(source=source, ssh_password=ssh_password)
        headers = {"Content-Type": "application/json"}
        if tracking_key:
            headers["X-Feedback-Tracking"] = tracking_key
        connection.request("POST", path, json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers)
        response = connection.getresponse()
        if response.status == HTTPStatus.CONFLICT:
            raise FeedbackError(HTTPStatus.CONFLICT, "这条反馈的提交编号已被使用，请重新打开页面后再提交。")
        if response.status == HTTPStatus.CREATED:
            result = json.loads(response.read(1024))
            if isinstance(result, dict) and type(result.get("id")) is int and result["id"] > 0:
                if result.get("category", DEFAULT_CATEGORY) != submission.category:
                    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "暂时无法确认反馈类型，请联系反馈服务器管理员。")
                has_diagnostics = submission.diagnostics is not None or source is not None
                if has_diagnostics and result.get("has_diagnostics") is not True:
                    raise FeedbackError(HTTPStatus.BAD_GATEWAY, "接收端未确认保存诊断资料，请联系反馈服务器管理员。")
                entry = {"id": result["id"], "category": submission.category}
                if has_diagnostics:
                    entry["has_diagnostics"] = True
                if source is not None and type(result.get("remote_log_queued")) is bool:
                    entry["remote_log_queued"] = result["remote_log_queued"]
                if source is not None and type(result.get("remote_log_collected")) is bool:
                    entry["remote_log_collected"] = result["remote_log_collected"]
                if tracking_key and result.get("progress_url") == "/feedback/progress":
                    entry["progress_url"] = f"{url.scheme}://{url.netloc}/feedback/progress"
                return entry
        if source is not None:
            messages = {
                HTTPStatus.BAD_REQUEST: "反馈服务器未能识别设备或测试任务信息。",
                HTTPStatus.UNAUTHORIZED: "SSH 登录失败，请检查设备登录密码或 SSH 登录设置。",
                HTTPStatus.FORBIDDEN: "反馈服务器拒绝了远程日志请求，请联系管理员。",
                HTTPStatus.NOT_FOUND: "反馈服务器尚未启用自动取日志，请联系管理员。",
                HTTPStatus.UPGRADE_REQUIRED: "公网反馈地址需要使用 HTTPS 自动取日志。",
                HTTPStatus.BAD_GATEWAY: "已连接设备，但无法读取测试日志，请检查测试目录和权限。",
                HTTPStatus.SERVICE_UNAVAILABLE: "反馈服务暂时无法保存设备登录信息，请联系管理员。",
            }
            if response.status in messages:
                raise FeedbackError(HTTPStatus(response.status), messages[response.status])
    except FeedbackError:
        raise
    except ssl.SSLCertVerificationError:
        raise FeedbackError(HTTPStatus.SERVICE_UNAVAILABLE, "无法验证反馈服务器的 HTTPS 证书，请联系管理员。") from None
    except (OSError, ValueError, HTTPException):
        pass
    finally:
        connection.close()
    raise FeedbackError(
        HTTPStatus.SERVICE_UNAVAILABLE,
        f"反馈服务器 {url.netloc} 暂时不可用，请确认内网或 VPN 可访问该地址后重试。",
    )
