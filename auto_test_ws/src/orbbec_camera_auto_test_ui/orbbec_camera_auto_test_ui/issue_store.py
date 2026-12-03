"""Persistent issue queue, execution history and review actions in the feedback database."""

from __future__ import annotations

import json
import secrets
import sqlite3
from contextlib import closing, contextmanager
from http import HTTPStatus
from pathlib import Path

from .feedback import DEFAULT_CATEGORY, INBOX_PAGE_SIZE, FeedbackError, feedback_columns, read_field


STATUSES = ("pending", "processing", "review", "completed", "waiting", "failed")
STEPS = {
    "intake": "解析反馈", "classify": "判断问题类型", "retrieve": "检索知识库",
    "logs": "检查日志与附件", "analyze": "生成分析报告", "draft": "起草回复",
}
NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
TOOL_EVENTS = {
    "tool_started": "开始调用", "tool_finished": "调用结束", "tool_failed": "调用失败", "tool_result": "已记录调用结果",
}


def _table_exists(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def init_issue_schema(db: sqlite3.Connection) -> None:
    """Called inside an immediate transaction. Backfill history before enabling automatic intake."""
    db.execute("""
        CREATE TABLE IF NOT EXISTS issue_ssh_credentials (
            feedback_id INTEGER PRIMARY KEY REFERENCES feedback(id),
            results_root TEXT NOT NULL,
            password_ciphertext BLOB NOT NULL
        )
    """)
    if _table_exists(db, "issue_cases"):
        return
    db.execute("""
        CREATE TABLE issue_cases (
            feedback_id INTEGER PRIMARY KEY REFERENCES feedback(id), status TEXT NOT NULL,
            queued INTEGER NOT NULL DEFAULT 0, attempt INTEGER NOT NULL DEFAULT 0,
            revision INTEGER NOT NULL DEFAULT -1, updated_at TEXT NOT NULL
        )
    """)
    db.execute("CREATE INDEX issue_queue ON issue_cases(queued, updated_at, feedback_id)")
    db.execute("""
        CREATE TABLE issue_runs (
            feedback_id INTEGER NOT NULL REFERENCES issue_cases(feedback_id), attempt INTEGER NOT NULL,
            token TEXT NOT NULL, status TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
            error TEXT NOT NULL DEFAULT '', result TEXT, PRIMARY KEY(feedback_id, attempt)
        )
    """)
    db.execute("""
        CREATE TABLE issue_steps (
            feedback_id INTEGER NOT NULL, attempt INTEGER NOT NULL, key TEXT NOT NULL, status TEXT NOT NULL,
            inputs TEXT, output TEXT, tool_calls TEXT NOT NULL DEFAULT '[]', sources TEXT NOT NULL DEFAULT '[]',
            conclusion TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', started_at TEXT, finished_at TEXT,
            PRIMARY KEY(feedback_id, attempt, key), FOREIGN KEY (feedback_id, attempt) REFERENCES issue_runs
        )
    """)
    db.execute(f"""
        CREATE TABLE issue_events (
            id INTEGER PRIMARY KEY, feedback_id INTEGER NOT NULL REFERENCES issue_cases(feedback_id),
            attempt INTEGER NOT NULL DEFAULT 0, kind TEXT NOT NULL, step TEXT, status TEXT NOT NULL,
            message TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT ({NOW})
        )
    """)
    db.execute("CREATE INDEX issue_event_cursor ON issue_events(feedback_id, id)")
    db.execute("""
        CREATE TRIGGER issue_event_revision AFTER INSERT ON issue_events BEGIN
            UPDATE issue_cases SET revision = revision + 1, updated_at = NEW.created_at
            WHERE feedback_id = NEW.feedback_id;
        END
    """)
    db.execute("""
        INSERT INTO issue_cases (feedback_id, status, updated_at)
        SELECT id, 'pending', received_at FROM feedback
    """)
    db.execute("""
        INSERT INTO issue_events (feedback_id, kind, status, message, created_at)
        SELECT id, 'received', 'pending', '已收到反馈', received_at FROM feedback ORDER BY id
    """)
    if _table_exists(db, "feedback_workflow_events"):
        db.execute("""
            INSERT INTO issue_events (feedback_id, kind, status, message, created_at)
            SELECT feedback_id, 'legacy',
                CASE status WHEN 'in_progress' THEN 'processing' WHEN 'blocked' THEN 'waiting'
                            WHEN 'resolved' THEN 'completed' ELSE 'pending' END, note, created_at
            FROM feedback_workflow_events ORDER BY feedback_id, revision
        """)
        db.execute("""
            UPDATE issue_cases SET status = (
                SELECT e.status FROM issue_events AS e WHERE e.feedback_id = issue_cases.feedback_id
                ORDER BY e.id DESC LIMIT 1
            )
        """)
    # The trigger is part of the same transaction as feedback insertion, including submissions
    # from older receiver processes. Idempotent request replays do not fire it a second time.
    db.execute("""
        CREATE TRIGGER issue_receive AFTER INSERT ON feedback BEGIN
            INSERT INTO issue_cases (feedback_id, status, queued, updated_at)
            VALUES (NEW.id, 'pending', 1, NEW.received_at);
            INSERT INTO issue_events (feedback_id, kind, status, message, created_at)
            VALUES (NEW.id, 'received', 'pending', '已收到反馈，等待分析', NEW.received_at);
        END
    """)


@contextmanager
def _database(path: Path, *, write: bool = False):
    if not path.is_file():
        raise FeedbackError(HTTPStatus.NOT_FOUND, "本机尚未创建反馈数据库。")
    uri = path.resolve().as_uri()
    with closing(sqlite3.connect(f"{uri}?mode={'rw' if write else 'ro'}", uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        if not write and not _table_exists(db, "issue_cases"):
            with closing(sqlite3.connect(f"{uri}?mode=rw", uri=True)) as migration, migration:
                migration.execute("BEGIN IMMEDIATE")
                init_issue_schema(migration)
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if write:
            init_issue_schema(db)
        yield db


def _actions(issue):
    status = issue["status"]
    if issue["queued"]:
        return []
    if issue["attempt"] == 0:
        return ["start", "supplement"] if status == "waiting" else ["start"]
    if status == "review":
        return ["approve", "retry"]
    if status == "waiting":
        result = json.loads(issue["waiting_result"]) if issue["waiting_result"] else {}
        if all(isinstance(result.get(key), str) and result[key].strip() for key in ("report", "reply_draft")):
            return ["submit_review", "supplement", "retry"]
        return ["supplement", "retry"]
    if status in {"completed", "failed"}:
        return ["retry"]
    return []


def _selected_fields(db, *, full=False):
    columns = feedback_columns(db)
    category = "f.category" if "category" in columns else f"'{DEFAULT_CATEGORY}'"
    diagnostics = "f.diagnostics" if "diagnostics" in columns else "NULL"
    fields = f"""
        SELECT f.id, f.received_at, f.title, f.suggestion, {category} AS category,
               {diagnostics} IS NOT NULL AS has_diagnostics, c.status, c.queued, c.attempt, c.revision, c.updated_at,
               CASE WHEN c.status='waiting' THEN (
                   SELECT result FROM issue_runs r WHERE r.feedback_id=f.id AND r.attempt=c.attempt
               ) END AS waiting_result,
               (SELECT key FROM issue_steps s WHERE s.feedback_id=f.id AND s.attempt=c.attempt
                    AND s.status='running') AS current_step,
               (SELECT COUNT(*) FROM issue_steps s WHERE s.feedback_id=f.id AND s.attempt=c.attempt
                    AND s.status IN ('completed','skipped')) AS completed_steps
    """
    if full:
        fields += f", {diagnostics} AS diagnostics"
    return fields + " FROM issue_cases c JOIN feedback f ON f.id=c.feedback_id"


def _summary(row):
    item = dict(row)
    item["issue_id"] = f"ISSUE-{item['id']:06d}"
    item["has_diagnostics"] = bool(item["has_diagnostics"])
    item["queued"] = bool(item["queued"])
    item["actions"] = _actions(item)
    del item["waiting_result"]
    return item


def issue_list(path: Path, *, before=None, status=None):
    if status is not None and status not in STATUSES:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "问题状态无效。")
    if before is not None and (type(before) is not int or not 0 < before < 2**63):
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "分页编号无效。")
    with _database(path) as db:
        predicates, args = [], []
        if status is not None:
            predicates.append("c.status=?")
            args.append(status)
        if before is not None:
            predicates.append("f.id<?")
            args.append(before)
        where = " WHERE " + " AND ".join(predicates) if predicates else ""
        rows = db.execute(_selected_fields(db) + where + " ORDER BY f.id DESC LIMIT ?",
                          (*args, INBOX_PAGE_SIZE + 1)).fetchall()
        entries = [_summary(row) for row in rows[:INBOX_PAGE_SIZE]]
        counts = dict.fromkeys(STATUSES, 0)
        counts.update(db.execute("SELECT status, COUNT(*) FROM issue_cases GROUP BY status"))
        return {"entries": entries, "counts": counts,
                "next_before": entries[-1]["id"] if len(rows) > INBOX_PAGE_SIZE else None}


def _call_id(receipt, attempt, step):
    return f"issue-{receipt}-run-{attempt}-{step}"


def _events(db, receipt, after=0):
    events = [dict(row) for row in db.execute("""
        SELECT id, attempt, kind, step, status, message, created_at FROM issue_events
        WHERE feedback_id=? AND id>? ORDER BY id
    """, (receipt, after))]
    for event in events:
        if event["kind"] in TOOL_EVENTS:
            name = event["message"]
            event.update(tool_name=name, tool_call_id=_call_id(receipt, event["attempt"], event["step"]),
                         message=f"{TOOL_EVENTS[event['kind']]} · {name}")
    return events


def issue_events(path: Path, receipt: int, after: int = 0):
    if type(after) is not int or not 0 <= after < 2**63:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "事件游标无效。")
    with _database(path) as db:
        if db.execute("SELECT 1 FROM issue_cases WHERE feedback_id=?", (receipt,)).fetchone() is None:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到这条反馈。")
        events = _events(db, receipt, after)
        return {"events": events, "last_event_id": events[-1]["id"] if events else after}


def _detail(db, receipt, *, include_ssh_password=False):
    row = db.execute(_selected_fields(db, full=True) + " WHERE f.id=?", (receipt,)).fetchone()
    if not row:
        raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到这条反馈。")
    issue = _summary(row)
    issue["diagnostics"] = json.loads(issue["diagnostics"]) if issue["diagnostics"] else None
    if include_ssh_password:
        issue["ssh_password_available"] = _table_exists(db, "issue_ssh_credentials") and (
            db.execute("SELECT 1 FROM issue_ssh_credentials WHERE feedback_id=?", (receipt,)).fetchone() is not None
        )
    runs = [dict(run) for run in db.execute("""
        SELECT attempt, status, started_at, finished_at, error, result FROM issue_runs
        WHERE feedback_id=? ORDER BY attempt
    """, (receipt,))]
    for run in runs:
        run["result"] = json.loads(run["result"]) if run["result"] else None
        run["steps"] = []
    steps = db.execute("""
        SELECT attempt, key, status, inputs, output, tool_calls, sources, conclusion, error, started_at, finished_at,
               CAST(ROUND((julianday(finished_at) - julianday(started_at)) * 86400000) AS INTEGER) AS elapsed_ms
        FROM issue_steps WHERE feedback_id=? ORDER BY attempt, rowid
    """, (receipt,))
    for row in steps:
        step = dict(row)
        for field in ("inputs", "output", "tool_calls", "sources"):
            step[field] = json.loads(step[field]) if step[field] is not None else None
        runs[step.pop("attempt") - 1]["steps"].append(step)
    issue["attempts"] = runs
    issue["events"] = _events(db, receipt)
    issue["supplements"] = [{"note": e["message"], "created_at": e["created_at"]}
                            for e in issue["events"] if e["kind"] == "supplement"]
    return issue


def issue_detail(path: Path, receipt: int, *, include_ssh_password=False):
    with _database(path) as db:
        return _detail(db, receipt, include_ssh_password=include_ssh_password)


def saved_ssh_password_ciphertext(path: Path, receipt: int) -> bytes | None:
    with _database(path) as db:
        if not _table_exists(db, "issue_ssh_credentials"):
            return None
        row = db.execute(
            "SELECT password_ciphertext FROM issue_ssh_credentials WHERE feedback_id=?", (receipt,),
        ).fetchone()
        return row["password_ciphertext"] if row else None


def _event(db, receipt, attempt, kind, status, message, step=None):
    db.execute("""INSERT INTO issue_events (feedback_id, attempt, kind, step, status, message)
                  VALUES (?,?,?,?,?,?)""", (receipt, attempt, kind, step, status, message))


def issue_action(path: Path, receipt: int, action: str, note: str, expected_revision: int, *,
                 include_ssh_password=False):
    if not isinstance(action, str) or action not in {"start", "retry", "approve", "supplement", "submit_review"}:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "问题处理操作无效。")
    if type(expected_revision) is not int or not 0 <= expected_revision < 2**63:
        raise FeedbackError(HTTPStatus.BAD_REQUEST, "问题处理版本无效。")
    note = read_field(note, 4000, required=action == "supplement")
    with _database(path, write=True) as db:
        case = db.execute(_selected_fields(db) + " WHERE c.feedback_id=?", (receipt,)).fetchone()
        if case is None:
            raise FeedbackError(HTTPStatus.NOT_FOUND, "未找到这条反馈。")
        if case["revision"] != expected_revision:
            raise FeedbackError(HTTPStatus.CONFLICT, "进度已更新，请刷新后重试。")
        if action not in _actions(case):
            raise FeedbackError(HTTPStatus.CONFLICT, "当前状态不支持此操作。")
        status = {"approve": "completed", "submit_review": "review"}.get(action, "pending")
        db.execute("UPDATE issue_cases SET status=?, queued=? WHERE feedback_id=?",
                   (status, int(status == "pending"), receipt))
        if action == "approve":
            db.execute("DELETE FROM issue_ssh_credentials WHERE feedback_id=?", (receipt,))
        messages = {"start": "已加入分析队列", "retry": "已请求重新分析", "approve": "人工审核通过",
                    "submit_review": "已将现有分析报告和回复草稿提交人工审核"}
        _event(db, receipt, case["attempt"], action, status, note or messages[action])
        return _detail(db, receipt, include_ssh_password=include_ssh_password)


def claim_issue(path: Path):
    with _database(path, write=True) as db:
        row = db.execute("""
            SELECT feedback_id, attempt FROM issue_cases WHERE queued=1 AND status='pending'
            ORDER BY updated_at, feedback_id LIMIT 1
        """).fetchone()
        if row is None:
            return None
        receipt, attempt = row["feedback_id"], row["attempt"] + 1
        token = secrets.token_hex(16)
        db.execute("UPDATE issue_cases SET queued=0, status='processing', attempt=? WHERE feedback_id=?",
                   (attempt, receipt))
        db.execute(f"""INSERT INTO issue_runs (feedback_id, attempt, token, status, started_at)
                       VALUES (?, ?, ?, 'processing', {NOW})""", (receipt, attempt, token))
        db.executemany("INSERT INTO issue_steps (feedback_id, attempt, key, status) VALUES (?,?,?,'pending')",
                       [(receipt, attempt, key) for key in STEPS])
        _event(db, receipt, attempt, "claimed", "processing", "开始自动分析")
        supplements = [row["message"] for row in db.execute("""
            SELECT message FROM issue_events WHERE feedback_id=? AND kind='supplement' ORDER BY id
        """, (receipt,))]
        return {"id": receipt, "attempt": attempt, "token": token, "supplements": supplements}


def _active(db, job):
    if not db.execute("""SELECT 1 FROM issue_runs WHERE feedback_id=? AND attempt=? AND token=?
                         AND status='processing'""", (job["id"], job["attempt"], job["token"])).fetchone():
        raise FeedbackError(HTTPStatus.CONFLICT, "此轮处理已结束。")
    return job["id"], job["attempt"]


def remote_log_authorization(path: Path, job: dict) -> tuple[str, bytes] | None:
    with _database(path) as db:
        receipt, _ = _active(db, job)
        row = db.execute("""
            SELECT results_root, password_ciphertext FROM issue_ssh_credentials WHERE feedback_id=?
        """, (receipt,)).fetchone()
        return (row["results_root"], row["password_ciphertext"]) if row else None


def save_remote_log_result(path: Path, job: dict, evidence: dict, status: str, message: str) -> dict:
    with _database(path, write=True) as db:
        receipt, attempt = _active(db, job)
        raw = db.execute("SELECT diagnostics FROM feedback WHERE id=?", (receipt,)).fetchone()[0]
        diagnostics = json.loads(raw)
        if evidence:
            diagnostics["evidence"] = {**diagnostics.get("evidence", {}), **evidence}
        diagnostics["remote_log"] = {"status": status, "message": message}
        db.execute("UPDATE feedback SET diagnostics=? WHERE id=?", (_json(diagnostics), receipt))
        _event(db, receipt, attempt, "remote_log_collection", "processing", message)
        return diagnostics


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def start_step(path: Path, job: dict, step: str, inputs=None, *, tool_name: str | None = None):
    with _database(path, write=True) as db:
        receipt, attempt = _active(db, job)
        if step not in STEPS:
            raise ValueError("未知执行步骤")
        next_step = db.execute("""
            SELECT key, status FROM issue_steps WHERE feedback_id=? AND attempt=? AND status IN ('pending','running')
            ORDER BY rowid LIMIT 1
        """, (receipt, attempt)).fetchone()
        if next_step is None or tuple(next_step) != (step, "pending"):
            raise FeedbackError(HTTPStatus.CONFLICT, "执行步骤顺序已变更。")
        calls = [{"id": _call_id(receipt, attempt, step), "name": tool_name,
                  "input": inputs, "status": "running"}] if tool_name else []
        db.execute(f"""UPDATE issue_steps SET status='running', started_at={NOW}, inputs=?, tool_calls=?
                       WHERE feedback_id=? AND attempt=? AND key=?""",
                   (_json(inputs), _json(calls), receipt, attempt, step))
        _event(db, receipt, attempt, "step_started", "running", STEPS[step], step)
        if tool_name:
            _event(db, receipt, attempt, "tool_started", "running", tool_name, step)


def _close_call(db, receipt, attempt, step, running, reported, status, *, error=None):
    calls = list(reported or [])
    if not running:
        return calls
    # Each execution step invokes one operation; preserve its identity across
    # completion, exceptions and process recovery even when no result came back.
    active = running[0]
    returned = next((call for call in calls if isinstance(call, dict) and call.get("name") == active["name"]), None)
    call = {**active, **(returned or {}), "id": active["id"], "status": status}
    if error:
        call.setdefault("error", error)
    kind = "tool_failed" if status == "failed" else "tool_finished"
    _event(db, receipt, attempt, kind, status, active["name"], step)
    if returned is not None and ("output" in returned or "error" in returned):
        _event(db, receipt, attempt, "tool_result", status, active["name"], step)
    return [call, *(other for other in calls if other is not returned)]


def finish_step(path: Path, job: dict, step: str, output, *, tool_calls=None, sources=None, conclusion="",
                status="completed"):
    if status not in {"completed", "skipped"} or step not in STEPS:
        raise ValueError("执行步骤结果无效")
    with _database(path, write=True) as db:
        receipt, attempt = _active(db, job)
        current = db.execute("""SELECT tool_calls FROM issue_steps WHERE feedback_id=? AND attempt=? AND key=?
                                AND status='running'""", (receipt, attempt, step)).fetchone()
        if current is None:
            raise FeedbackError(HTTPStatus.CONFLICT, "执行步骤已结束或尚未开始。")
        calls = _close_call(db, receipt, attempt, step, json.loads(current["tool_calls"]), tool_calls, status)
        db.execute(f"""
            UPDATE issue_steps SET status=?, output=?, tool_calls=?, sources=?, conclusion=?, finished_at={NOW}
            WHERE feedback_id=? AND attempt=? AND key=?
        """, (status, _json(output), _json(calls), _json(sources or []), conclusion, receipt, attempt, step))
        _event(db, receipt, attempt, "step_finished", status, conclusion or STEPS[step], step)


def finish_run(path: Path, job: dict, status: str, result: dict):
    if status not in {"review", "waiting"}:
        raise ValueError("分析结果状态无效")
    with _database(path, write=True) as db:
        receipt, attempt = _active(db, job)
        if db.execute("SELECT 1 FROM issue_steps WHERE feedback_id=? AND attempt=? AND status='running'",
                      (receipt, attempt)).fetchone():
            raise FeedbackError(HTTPStatus.CONFLICT, "仍有步骤正在执行。")
        if status == "review" and db.execute("""
                SELECT 1 FROM issue_steps WHERE feedback_id=? AND attempt=? AND status='pending'
        """, (receipt, attempt)).fetchone():
            raise FeedbackError(HTTPStatus.CONFLICT, "分析步骤尚未完成。")
        db.execute(f"UPDATE issue_runs SET status=?, result=?, finished_at={NOW} WHERE feedback_id=? AND attempt=?",
                   (status, _json(result), receipt, attempt))
        db.execute("UPDATE issue_cases SET status=? WHERE feedback_id=?", (status, receipt))
        message = "分析结果已提交审核" if status == "review" else "需要补充资料"
        _event(db, receipt, attempt, "run_finished", status, message)


def _fail(db, receipt, attempt, message, tool_calls=None):
    step = db.execute("SELECT key, tool_calls FROM issue_steps WHERE feedback_id=? AND attempt=? AND status='running'",
                      (receipt, attempt)).fetchone()
    if step:
        calls = _close_call(db, receipt, attempt, step["key"], json.loads(step["tool_calls"]), tool_calls,
                            "failed", error=message)
        db.execute(f"""UPDATE issue_steps SET status='failed', error=?, tool_calls=?, finished_at={NOW}
                       WHERE feedback_id=? AND attempt=? AND key=?""",
                   (message, _json(calls), receipt, attempt, step["key"]))
        _event(db, receipt, attempt, "step_failed", "failed", message, step["key"])
    db.execute(f"""UPDATE issue_runs SET status='failed', error=?, finished_at={NOW}
                   WHERE feedback_id=? AND attempt=?""", (message, receipt, attempt))
    db.execute("UPDATE issue_cases SET status='failed' WHERE feedback_id=?", (receipt,))
    _event(db, receipt, attempt, "run_failed", "failed", message)


def fail_run(path: Path, job: dict, message: str, *, tool_calls=None):
    with _database(path, write=True) as db:
        receipt, attempt = _active(db, job)
        _fail(db, receipt, attempt, message, tool_calls)


def recover_interrupted(path: Path):
    """Recover former workers' runs once the caller owns the exclusive worker lock."""
    with _database(path, write=True) as db:
        runs = db.execute("SELECT feedback_id, attempt FROM issue_runs WHERE status='processing'").fetchall()
        for row in runs:
            _fail(db, row["feedback_id"], row["attempt"], "后台分析中断，可重新分析。")
        return len(runs)
