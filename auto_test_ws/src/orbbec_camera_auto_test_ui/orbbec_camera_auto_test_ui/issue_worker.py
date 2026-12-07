"""Run one durable read-only analysis at a time on the feedback receiver."""

from __future__ import annotations

import fcntl
import logging
import os
import sqlite3
import threading
from pathlib import Path

from . import issue_store
from .feedback import FeedbackError, get_feedback_record
from .feedback_credentials import open_ssh_password
from .feedback_remote_logs import fetch_remote_log
from .issue_analysis import AnalysisError, run_analysis

LOG = logging.getLogger(__name__)


def _collect_remote_logs(database: Path, job: dict, record: dict) -> None:
    diagnostics = record.get("diagnostics") or {}
    if "remote_log" not in diagnostics:
        return
    authorization = issue_store.remote_log_authorization(database, job)
    if authorization is None:
        return
    root, encrypted_password = authorization
    ssh = diagnostics["ssh"]
    try:
        evidence = fetch_remote_log(
            ssh["host"], ssh["username"], ssh["port"], open_ssh_password(encrypted_password), root,
            diagnostics["remote_log_run_id"],
        )
    except FeedbackError as error:
        evidence, status, message = {}, "failed", str(error)
    else:
        status, message = ("collected", "已读取远程设备日志。") if evidence else (
            "empty", "已连接远程设备，所选任务暂无可用日志。",
        )
    record["diagnostics"] = issue_store.save_remote_log_result(database, job, evidence, status, message)


def process_one(database: Path, analyze=None) -> bool:
    job = issue_store.claim_issue(database)
    if not job:
        return False
    failed_calls = []
    try:
        record = get_feedback_record(database, job["id"])
        if record is None:
            raise ValueError("反馈原文已不存在。")
        record["supplements"] = job["supplements"]
        _collect_remote_logs(database, job, record)

        def start(step, inputs, *, tool_name=None):
            issue_store.start_step(database, job, step, inputs, tool_name=tool_name)

        def finish(step, output, **details):
            issue_store.finish_step(database, job, step, output, **details)

        def record_error(step, tool_call):
            failed_calls.append(tool_call)

        result = (analyze or run_analysis)(record, start, finish, on_error=record_error)
        issue_store.finish_run(database, job, "waiting" if result.get("missing_info") else "review", result)
    except Exception as exc:
        # The runner supplies user-facing errors; never expose credentials or provider bodies.
        message = str(exc) if isinstance(exc, AnalysisError) else "分析中断，请检查接收服务并重新分析。"
        LOG.warning("Issue #%s analysis stopped (%s)", job["id"], type(exc).__name__)
        issue_store.fail_run(database, job, message, tool_calls=failed_calls)
    return True


def run_worker(database: Path, stopping: threading.Event) -> None:
    # All listeners using this SQLite database elect a single worker; flock is
    # released by the OS on a crash. Only its successor recovers interrupted jobs.
    database = database.resolve()
    lock_path = database.with_name(database.name + "-worker.lock")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        while not stopping.is_set():
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                stopping.wait(1)
        else:
            return
        recover = True
        while not stopping.is_set():
            try:
                if recover:
                    issue_store.recover_interrupted(database)
                    recover = False
                if process_one(database):
                    continue
            except sqlite3.Error:
                recover = True
                LOG.exception("Issue queue temporarily unavailable")
            stopping.wait(1)
    finally:
        os.close(fd)
