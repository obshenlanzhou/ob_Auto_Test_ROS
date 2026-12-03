from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .customer_portal import serve_customer_request
from .feedback import (
    DEFAULT_CATEGORY, DEFAULT_PORT, IO_TIMEOUT, SUBMISSION_PATHS, FeedbackError, FeedbackSubmission,
    default_database, encode_diagnostics, feedback_columns, list_feedback, read_submission,
)


PACKAGE_DIR = Path(__file__).resolve().parent
PUBLIC_FILES = {
    "/feedback": ("templates/feedback.html", "text/html; charset=utf-8"),
    "/static/feedback.css": ("static/feedback.css", "text/css; charset=utf-8"),
    "/static/feedback.js": ("static/feedback.js", "text/javascript; charset=utf-8"),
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
                received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            )
        """)
        columns = feedback_columns(database)
        if "category" not in columns:
            database.execute(f"ALTER TABLE feedback ADD COLUMN category TEXT NOT NULL DEFAULT '{DEFAULT_CATEGORY}'")
        if "diagnostics" not in columns:
            database.execute("ALTER TABLE feedback ADD COLUMN diagnostics TEXT")


def save_submission(path: Path, submission: FeedbackSubmission) -> int:
    diagnostics = encode_diagnostics(submission.diagnostics) if submission.diagnostics is not None else None
    fields = (*submission[:4], diagnostics)
    with closing(sqlite3.connect(path)) as database, database:
        database.execute("""
            INSERT INTO feedback (request_id, title, suggestion, category, diagnostics) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(request_id) DO NOTHING
        """, fields)
        row = database.execute(
            "SELECT id, title, suggestion, category, diagnostics FROM feedback WHERE request_id = ?",
            (submission.request_id,),
        ).fetchone()
        if row[1:] != fields[1:]:
            raise FeedbackError(HTTPStatus.CONFLICT, "这条反馈的提交编号已被使用，请刷新页面后再提交。")
    return row[0]


class FeedbackHandler(BaseHTTPRequestHandler):
    timeout = IO_TIMEOUT

    def __init__(self, *args, database: Path, wall_e: bool = False):
        self.database = database
        self.wall_e = wall_e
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
        if self._served_customer_route(path):
            return
        if path == "/health":
            self.send_json(HTTPStatus.OK, {"ready": True})
        elif path in PUBLIC_FILES:
            relative_path, content_type = PUBLIC_FILES[path]
            self.send_body(HTTPStatus.OK, (PACKAGE_DIR / relative_path).read_bytes(), content_type)
        else:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "未找到此页面。"})

    def do_POST(self) -> None:
        if self._served_customer_route(urlsplit(self.path).path):
            return
        if self.path not in SUBMISSION_PATHS:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "未找到此接口。"})
            return
        try:
            submission = read_submission(self, require_origin=False)
            receipt = save_submission(self.database, submission)
        except FeedbackError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except sqlite3.Error as exc:
            self.log_error("Could not save feedback: %s", exc)
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "反馈暂时无法保存，请稍后重试。"})
        else:
            entry = {"id": receipt, "category": submission.category}
            if submission.diagnostics is not None:
                entry["has_diagnostics"] = True
            self.send_json(HTTPStatus.CREATED, entry)


def main() -> None:
    parser = argparse.ArgumentParser(description="Receive and store Orbbec tool feedback")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--database", type=Path, default=default_database())
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="Print the saved feedback as JSON Lines")
    mode.add_argument("--wall-e", action="store_true", help="Also serve browser chat at /wall-e")
    args = parser.parse_args()
    path = args.database.expanduser()
    if args.list:
        if not path.exists():
            return
        for row in list_feedback(path):
            print(json.dumps(row, ensure_ascii=False))
        return

    init_database(path)
    handler = partial(FeedbackHandler, database=path, wall_e=args.wall_e)
    with ThreadingHTTPServer((args.host, args.port), handler) as server:
        print(f"Orbbec feedback: http://{args.host}:{server.server_port}/feedback\nDatabase: {path}", flush=True)
        if args.wall_e:
            print(f"WALL-E: http://{args.host}:{server.server_port}/wall-e", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
