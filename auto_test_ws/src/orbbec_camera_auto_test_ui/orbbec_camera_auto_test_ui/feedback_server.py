from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import ssl
import threading
from contextlib import closing
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, urlsplit

from .customer_portal import PANEL_PATH, serve_customer_request
from .issue_http import PROGRESS_PATH, TRACKING_HEADER, bind_receipt, serve_issue_request, tracking_key
from .issue_store import init_issue_schema
from .feedback import (
    DEFAULT_CATEGORY, DEFAULT_PORT, IO_TIMEOUT, ISSUE_DETAILS_VERSION, REMOTE_ISSUE_PATH, RUN_ID_PATTERN,
    SSH_USERNAME_PATTERN, SUBMISSION_PATHS, FeedbackError, FeedbackSubmission, default_database,
    encode_diagnostics, feedback_columns, get_feedback_record, is_lan_feedback_address, list_feedback, read_field,
    read_remote_submission, read_submission,
)
from .feedback_credentials import seal_ssh_password
from .wall_e_control_server import RemoteControl


PACKAGE_DIR = Path(__file__).resolve().parent
PUBLIC_FILES = {
    "/feedback": ("templates/feedback.html", "text/html; charset=utf-8"),
    "/static/feedback.css": ("static/feedback.css", "text/css; charset=utf-8"),
    "/static/feedback.js": ("static/feedback.js", "text/javascript; charset=utf-8"),
    "/static/feedback-receipts.js": ("static/feedback-receipts.js", "text/javascript; charset=utf-8"),
    "/feedback/progress": ("templates/issue_progress.html", "text/html; charset=utf-8"),
    "/static/issue-progress.js": ("static/issue-progress.js", "text/javascript; charset=utf-8"),
    "/static/issue-workspace.js": ("static/issue-workspace.js", "text/javascript; charset=utf-8"),
    "/static/issue-workspace.css": ("static/issue-workspace.css", "text/css; charset=utf-8"),
    "/static/assets/orbbec-github-avatar.png": ("static/assets/orbbec-github-avatar.png", "image/png"),
    "/static/markdown.js": ("static/markdown.js", "text/javascript; charset=utf-8"),
}


def init_database(path: Path) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        path.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        pass
    with closing(sqlite3.connect(path)) as database, database:
        database.execute("BEGIN IMMEDIATE")
        database.execute(f"""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY,
                request_id TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                suggestion TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '{DEFAULT_CATEGORY}',
                diagnostics TEXT,
                remote_request_digest BLOB,
                received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            )
        """)
        columns = feedback_columns(database)
        if "category" not in columns:
            database.execute(f"ALTER TABLE feedback ADD COLUMN category TEXT NOT NULL DEFAULT '{DEFAULT_CATEGORY}'")
        if "diagnostics" not in columns:
            database.execute("ALTER TABLE feedback ADD COLUMN diagnostics TEXT")
        if "remote_request_digest" not in columns:
            database.execute("ALTER TABLE feedback ADD COLUMN remote_request_digest BLOB")
        database.execute("""CREATE TABLE IF NOT EXISTS issue_receipts (
            feedback_id INTEGER PRIMARY KEY REFERENCES feedback(id), digest BLOB NOT NULL
        )""")
        init_issue_schema(database)


def save_submission(
    path: Path, submission: FeedbackSubmission, *, receipt_key: str = "", remote_digest: bytes | None = None,
    remote_authorization: tuple[str, bytes] | None = None,
) -> int:
    diagnostics = encode_diagnostics(submission.diagnostics) if submission.diagnostics is not None else None
    fields = (*submission[:4], diagnostics)
    with closing(sqlite3.connect(path)) as database, database:
        inserted = database.execute("""
            INSERT INTO feedback (request_id, title, suggestion, category, diagnostics, remote_request_digest)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(request_id) DO NOTHING
        """, (*fields, remote_digest)).rowcount == 1
        row = database.execute(
            "SELECT id, title, suggestion, category, diagnostics, remote_request_digest FROM feedback WHERE request_id = ?",
            (submission.request_id,),
        ).fetchone()
        if row[5] != remote_digest or (remote_digest is None and row[1:5] != fields[1:]):
            raise FeedbackError(HTTPStatus.CONFLICT, "这条反馈的提交编号已被使用，请刷新页面后再提交。")
        if inserted and remote_authorization is not None:
            database.execute(
                "INSERT INTO issue_ssh_credentials (feedback_id, results_root, password_ciphertext) VALUES (?, ?, ?)",
                (row[0], *remote_authorization),
            )
        if receipt_key:
            bind_receipt(database, row[0], receipt_key, created=inserted)
    return row[0]


def _existing_remote_receipt(path: Path, request_id: str, digest: bytes, receipt_key: str) -> int | None:
    with closing(sqlite3.connect(path)) as database:
        row = database.execute(
            "SELECT id, remote_request_digest FROM feedback WHERE request_id = ?", (request_id,),
        ).fetchone()
        if row is None:
            return None
        if row[1] != digest:
            raise FeedbackError(HTTPStatus.CONFLICT, "这条反馈的提交编号已被使用，请刷新页面后再提交。")
        if receipt_key:
            bind_receipt(database, row[0], receipt_key, created=False)
        return row[0]


def _source_context(source: object, host: str, task: dict) -> tuple[dict, str, str]:
    invalid = FeedbackError(HTTPStatus.BAD_REQUEST, "无法识别设备或测试任务信息。")
    if not isinstance(source, dict):
        raise invalid
    username, port, root, run_id = (source.get(key) for key in ("username", "port", "results_root", "run_id"))
    if (not isinstance(username, str) or not SSH_USERNAME_PATTERN.fullmatch(username)
            or type(port) is not int or not 1 <= port <= 65535
            or not isinstance(run_id, str) or (run_id and not RUN_ID_PATTERN.fullmatch(run_id))
            or (task and run_id != task["run_id"])
            or not isinstance(root, str) or not 0 < len(root) <= 1024 or re.search(r"[\x00-\x1f]", root)):
        raise invalid
    path = PurePosixPath(root)
    if not path.is_absolute() or ".." in path.parts or path.parts[-3:] != ("auto_test_ws", "results", "ui_runs"):
        raise invalid
    device = source.get("host")
    cameras = source.get("usb_cameras")
    if not isinstance(device, dict) or not isinstance(cameras, list) or not all(
        isinstance(camera, dict) for camera in cameras[:16]
    ):
        raise invalid
    context = {
        "ssh": {"host": host, "username": username, "port": port},
        "host": {key: read_field(device.get(key, ""), 180) for key in ("hostname", "os", "kernel", "architecture")},
        "devices": {"usb": [{key: read_field(camera.get(key, ""), 180) for key in ("name", "pid", "connection")}
                            for camera in cameras[:16]]},
    }
    return context, path.as_posix(), run_id


class FeedbackHandler(BaseHTTPRequestHandler):
    timeout = IO_TIMEOUT

    def __init__(self, *args, database: Path, wall_e: bool = False, remote_control: RemoteControl | None = None):
        self.database = database
        self.wall_e = wall_e
        self.remote_control = remote_control
        self.panel_cors_origin = ""
        super().__init__(*args)

    def log_request(self, code="-", size="-") -> None:
        # Keep customer URLs and session identifiers out of access logs.
        if self.wall_e:
            self.log_message("%s %s %s", self.command, code, size)
        else:
            super().log_request(code, size)

    def send_body(self, status: HTTPStatus, body: bytes, content_type: str, *, cookie: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        if self.wall_e and self.path.split("?", 1)[0] == "/wall-e":
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; "
                             "frame-ancestors 'none'; object-src 'none'; form-action 'self'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def send_json(self, status: HTTPStatus, payload: dict, *, cookie: str = "") -> None:
        self.send_body(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8", cookie=cookie)

    def end_headers(self) -> None:
        if self.panel_cors_origin:
            self.send_header("Access-Control-Allow-Origin", self.panel_cors_origin)
            self.send_header("Vary", "Origin")
            self.panel_cors_origin = ""
        super().end_headers()

    def _served_customer_route(self, path: str) -> bool:
        if not self.wall_e:
            return False
        try:
            return serve_customer_request(self, path)
        except FeedbackError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except (sqlite3.Error, OSError):
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "WALL-E 暂时无法使用，请稍后重试。"})
        return True

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if self._served_progress(path):
            return
        if self._served_customer_route(path):
            return
        if path == "/health":
            self.send_json(HTTPStatus.OK, {"ready": True})
        elif path in PUBLIC_FILES:
            relative_path, content_type = PUBLIC_FILES[path]
            self.send_body(HTTPStatus.OK, (PACKAGE_DIR / relative_path).read_bytes(), content_type)
        else:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "未找到此页面。"})

    def do_OPTIONS(self) -> None:
        path = urlsplit(self.path).path
        if path.startswith(PANEL_PATH + "/") and self._served_customer_route(path):
            return
        self.send_json(HTTPStatus.NOT_FOUND, {"error": "未找到此接口。"})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if self._served_progress(path):
            return
        if self._served_customer_route(path):
            return
        if self.path == REMOTE_ISSUE_PATH:
            self._receive_remote_issue()
            return
        if self.path not in SUBMISSION_PATHS:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "未找到此接口。"})
            return
        try:
            key = self.headers.get(TRACKING_HEADER, "")
            if key:
                tracking_key(key)
            submission = read_submission(self, require_origin=False)
            receipt = save_submission(self.database, submission, receipt_key=key)
        except FeedbackError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except sqlite3.Error as exc:
            self.log_error("Could not save feedback: %s", exc)
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "反馈暂时无法保存，请稍后重试。"})
        else:
            entry = {"id": receipt, "category": submission.category}
            if submission.diagnostics is not None:
                entry["has_diagnostics"] = True
            if key:
                entry["progress_url"] = "/feedback/progress"
            self.send_json(HTTPStatus.CREATED, entry)

    def _receive_remote_issue(self) -> None:
        if self.headers.get("Origin") is not None:
            self.send_json(HTTPStatus.FORBIDDEN, {"error": "请从测试设备的本机 Web UI 提交远程日志反馈。"})
            return
        if not isinstance(self.connection, ssl.SSLSocket) and not is_lan_feedback_address(self.client_address[0]):
            self.send_json(HTTPStatus.UPGRADE_REQUIRED, {"error": "公网反馈地址需要使用 HTTPS 自动取日志。"})
            return
        try:
            key = self.headers.get(TRACKING_HEADER, "")
            if key:
                tracking_key(key)
            submission, password, source = read_remote_submission(self, require_origin=False)
            digest = hashlib.sha256(encode_diagnostics(submission._asdict()).encode("utf-8")).digest()
            receipt = _existing_remote_receipt(self.database, submission.request_id, digest, key)
            queued = receipt is None
            if receipt is None:
                # Use the actual socket peer as the SSH target.
                peer = ip_address(self.client_address[0])
                host = str(getattr(peer, "ipv4_mapped", None) or peer)
                diagnostics = submission.diagnostics or {"schema_version": ISSUE_DETAILS_VERSION}
                context, root, run_id = _source_context(source, host, diagnostics.get("task", {}))
                diagnostics = {**diagnostics, **context, "remote_log_run_id": run_id,
                               "remote_log": {"status": "queued"}}
                receipt = save_submission(self.database, submission._replace(diagnostics=diagnostics),
                                          receipt_key=key, remote_digest=digest,
                                          remote_authorization=(root, seal_ssh_password(password)))
            record = get_feedback_record(self.database, receipt)
            log = record["diagnostics"].get("remote_log", {})
            entry = {"id": receipt, "category": submission.category, "has_diagnostics": True,
                     "remote_log_queued": queued or log.get("status") == "queued"}
            if key:
                entry["progress_url"] = "/feedback/progress"
            self.send_json(HTTPStatus.CREATED, entry)
        except FeedbackError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except (sqlite3.Error, OSError):
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "反馈暂时无法保存，请稍后重试。"})

    def _served_progress(self, path: str) -> bool:
        if not path.startswith(PROGRESS_PATH + "/"):
            return False
        def respond(payload, status=HTTPStatus.OK, *, set_cookie=""):
            self.send_json(status, payload, cookie=set_cookie)
        try:
            serve_issue_request(self, self.database, path, parse_qs(urlsplit(self.path).query), respond, reporter=True)
        except FeedbackError as exc:
            respond({"error": str(exc)}, exc.status)
        except (OSError, sqlite3.Error):
            respond({"error": "暂时无法读取反馈进度。"}, HTTPStatus.SERVICE_UNAVAILABLE)
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Receive and store Orbbec tool feedback")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--database", type=Path, default=default_database())
    parser.add_argument("--tls-cert", type=Path, help="PEM server certificate and chain")
    parser.add_argument("--tls-key", type=Path, help="PEM private key for the server certificate")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="Print the saved feedback as JSON Lines")
    mode.add_argument("--wall-e", action="store_true", help="Also serve browser chat at /wall-e")
    args = parser.parse_args()
    if bool(args.tls_cert) != bool(args.tls_key):
        parser.error("--tls-cert and --tls-key must be provided together")
    path = args.database.expanduser()
    if args.list:
        if not path.exists():
            return
        for row in list_feedback(path):
            print(json.dumps(row, ensure_ascii=False))
        return

    init_database(path)
    remote_control = RemoteControl() if args.wall_e and args.tls_cert else None
    handler = partial(FeedbackHandler, database=path, wall_e=args.wall_e, remote_control=remote_control)
    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        scheme = "http"
        if args.tls_cert:
            tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls.load_cert_chain(args.tls_cert, args.tls_key)
            server.socket = tls.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
            scheme = "https"
        from .issue_worker import run_worker
        stopping = threading.Event()
        worker = threading.Thread(target=run_worker, args=(path, stopping), name="issue-analysis", daemon=True)
        worker.start()
        print(f"Orbbec feedback: {scheme}://{args.host}:{server.server_port}/feedback\nDatabase: {path}", flush=True)
        if args.wall_e:
            print(f"WALL-E: {scheme}://{args.host}:{server.server_port}/wall-e", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stopping.set()
            if remote_control is not None:
                remote_control.close()


if __name__ == "__main__":
    main()
