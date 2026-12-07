import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from orbbec_camera_auto_test_ui import issue_store as store
from orbbec_camera_auto_test_ui.feedback import FeedbackError, FeedbackSubmission, INBOX_PAGE_SIZE
from orbbec_camera_auto_test_ui.feedback_server import init_database, save_submission


def submit(path, n=1):
    return save_submission(path, FeedbackSubmission(f"{n:032x}", f"标题{n}", "超时", "test_issue"))


def assert_conflict(call, *args, **kwargs):
    with pytest.raises(FeedbackError) as error:
        call(*args, **kwargs)
    assert error.value.status == 409


def test_existing_feedback_keeps_identifiers_and_manual_history_without_dispatch(tmp_path):
    path = tmp_path / "legacy.db"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE feedback (id INTEGER PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
                      received_at TEXT DEFAULT '2020-01-01T00:00:00Z', title TEXT, suggestion TEXT)""")
        db.execute("INSERT INTO feedback (id, request_id, title, suggestion) VALUES (54, 'old', '旧反馈', '旧描述')")
        db.execute("""CREATE TABLE feedback_workflow_events (feedback_id INTEGER, revision INTEGER,
                      status TEXT, note TEXT, created_at TEXT)""")
        db.executemany("INSERT INTO feedback_workflow_events VALUES (54, ?, ?, ?, '2020-01-02T00:00:00Z')",
                       [(1, "in_progress", "开始排查"), (2, "blocked", "等待测试机")])
    detail = store.issue_detail(path, 54)
    assert (detail["issue_id"], detail["category"], detail["status"]) == ("ISSUE-000054", "tool_suggestion", "waiting")
    assert detail["attempts"] == [] and detail["actions"] == ["start", "supplement"]
    assert_conflict(store.issue_action, path, 54, "submit_review", "", detail["revision"])
    assert [e["message"] for e in detail["events"] if e["kind"] == "legacy"] == ["开始排查", "等待测试机"]
    assert store.claim_issue(path) is None
    init_database(path)
    init_database(path)
    assert store.issue_detail(path, 54) == detail
    action = store.issue_action(path, 54, "start", "", detail["revision"])
    assert action["status"] == "pending" and action["queued"] and not action["actions"]
    assert_conflict(store.issue_action, path, 54, "start", "", detail["revision"])
    assert store.claim_issue(path)["id"] == 54


def test_queue_claim_is_atomic_and_persists_steps_reports_and_review(tmp_path):
    path = tmp_path / "feedback.db"
    init_database(path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(lambda _: submit(path), range(4))) == [1, 1, 1, 1]
        claims = [job for job in pool.map(lambda _: store.claim_issue(path), range(4)) if job]
    assert len(claims) == 1
    job = claims[0]
    assert_conflict(store.start_step, path, job, "analyze")
    events = store.issue_events(path, 1)
    assert [e["kind"] for e in events["events"]] == ["received", "claimed"]
    detail = store.issue_detail(path, 1)
    assert list(store.STEPS) == [s["key"] for s in detail["attempts"][0]["steps"]]
    assert not detail["actions"]
    for key in store.STEPS:
        store.start_step(path, job, key, {"query": "丢帧"})
        call = {"name": "inspect", "input": "a", "output": "b", "elapsed_ms": 4}
        store.finish_step(path, job, key, "找到报告" if key != "logs" else "无日志", tool_calls=[call],
                          sources=["summary.md"], conclusion="已读取反馈", status="skipped" if key == "logs" else "completed")
    result = {"report": "报告", "reply_draft": "建议", "missing_info": [], "evidence": ["summary.md"]}
    store.finish_run(path, job, "review", result)
    detail = store.issue_detail(path, 1)
    assert detail["status"] == "review" and detail["completed_steps"] == 6 and detail["current_step"] is None
    run = detail["attempts"][0]
    assert run["status"] == "review" and run["result"] == result and run["finished_at"]
    assert "token" not in run
    assert run["steps"][3]["status"] == "skipped"
    for step in run["steps"]:
        assert step["inputs"] == {"query": "丢帧"} and step["sources"] == ["summary.md"]
        assert step["tool_calls"] == [call] and step["elapsed_ms"] >= 0
    tail = store.issue_events(path, 1, events["last_event_id"])
    ids = [e["id"] for e in tail["events"]]
    assert sorted(set(ids)) == ids and ids[0] > events["last_event_id"]
    assert store.issue_events(path, 1, ids[-1]) == {"events": [], "last_event_id": ids[-1]}
    assert_conflict(store.fail_run, path, job, "迟到的写入")
    approved = store.issue_action(path, 1, "approve", "验证通过", detail["revision"])
    assert approved["status"] == "completed" and approved["events"][-1]["message"] == "验证通过"
    assert_conflict(store.issue_action, path, 1, "approve", "", detail["revision"])
    assert submit(path) == 1 and store.claim_issue(path) is None


def test_interrupt_retry_waiting_and_supplement_preserve_each_attempt(tmp_path):
    path = tmp_path / "feedback.db"
    init_database(path)
    submit(path)
    first = store.claim_issue(path)
    store.start_step(path, first, "intake", "测试描述")
    assert store.recover_interrupted(path) == 1
    assert store.recover_interrupted(path) == 0
    failed = store.issue_detail(path, 1)
    assert failed["status"] == "failed" and failed["attempts"][0]["steps"][0]["status"] == "failed"
    assert failed["attempts"][0]["steps"][1]["status"] == "pending"
    store.issue_action(path, 1, "retry", "", failed["revision"])
    second = store.claim_issue(path)
    assert second["attempt"] == 2
    assert_conflict(store.finish_step, path, first, "intake", "旧执行")
    store.finish_run(path, second, "waiting", {"missing_info": ["日志"]})
    waiting = store.issue_detail(path, 1)
    assert "submit_review" not in waiting["actions"]
    assert_conflict(store.issue_action, path, 1, "submit_review", "", waiting["revision"])
    with pytest.raises(FeedbackError):
        store.issue_action(path, 1, "supplement", " ", waiting["revision"])
    queued = store.issue_action(path, 1, "supplement", "已复现", waiting["revision"])
    assert queued["supplements"] == [{"note": "已复现", "created_at": queued["updated_at"]}]
    third = store.claim_issue(path)
    store.start_step(path, third, "intake")
    tool_error = {"name": "读取报告", "input": "summary.md", "error": "无附件", "elapsed_ms": 1}
    store.fail_run(path, third, "工具调用失败", tool_calls=[tool_error])
    runs = store.issue_detail(path, 1)["attempts"]
    assert [r["status"] for r in runs] == ["failed", "waiting", "failed"]
    assert runs[2]["steps"][0]["tool_calls"] == [tool_error]


def test_submit_existing_report_for_review_without_starting_another_attempt(tmp_path):
    path = tmp_path / "feedback.db"
    init_database(path)
    receipt = submit(path)
    job = store.claim_issue(path)
    result = {"report": "对照试验定位原因", "reply_draft": "根据现有证据建议复核配置", "missing_info": ["更多样本"]}
    store.finish_run(path, job, "waiting", result)
    waiting = store.issue_detail(path, receipt)
    listed = store.issue_list(path, status="waiting")["entries"][0]
    assert listed["actions"] == waiting["actions"]
    assert "submit_review" in listed["actions"]
    review = store.issue_action(path, receipt, "submit_review", "", waiting["revision"])
    assert review["status"] == "review" and not review["queued"] and "approve" in review["actions"]
    assert store.claim_issue(path) is None
    assert review["attempts"] == waiting["attempts"] and review["events"][:-1] == waiting["events"]
    assert review["events"][-1]["kind"] == "submit_review"
    assert_conflict(store.issue_action, path, receipt, "submit_review", "", waiting["revision"])
    approved = store.issue_action(path, receipt, "approve", "", review["revision"])
    assert approved["status"] == "completed" and approved["attempts"][0]["result"] == result


def test_list_cursor_and_global_counts(tmp_path):
    path = tmp_path / "feedback.db"
    init_database(path)
    for n in range(INBOX_PAGE_SIZE + 2):
        submit(path, n)
    job = store.claim_issue(path)
    rows = store.issue_list(path, status="pending")
    assert len(rows["entries"]) == INBOX_PAGE_SIZE and rows["next_before"]
    assert rows["counts"]["pending"] == INBOX_PAGE_SIZE + 1 and rows["counts"]["processing"] == 1
    older = store.issue_list(path, status="pending", before=rows["next_before"])
    assert len(older["entries"]) == 1 and older["counts"] == rows["counts"] and older["next_before"] is None
    assert store.issue_list(path, status="processing")["entries"][0]["id"] == job["id"]


@pytest.mark.parametrize("outcome", ["completed", "failed", "interrupted"])
def test_observed_tool_call_has_stable_identity_through_result_or_interruption(tmp_path, outcome):
    path = tmp_path / "trace.sqlite3"
    init_database(path)
    submit(path)
    job = store.claim_issue(path)
    inputs = {"query": "unique-input-text"}
    store.start_step(path, job, "intake", inputs, tool_name="test-reader")
    live = store.issue_detail(path, 1)
    call, = live["attempts"][0]["steps"][0]["tool_calls"]
    assert call == {"id": "issue-1-run-1-intake", "input": inputs, "name": "test-reader", "status": "running"}
    start = live["events"][-1]
    assert start["tool_call_id"] == call["id"] and start["tool_name"] == call["name"]
    assert start["kind"] == "tool_started" and "unique-input-text" not in str(start)
    result = {"name": call["name"], "input": inputs, "elapsed_ms": 468}
    if outcome == "completed":
        result["output"] = "unique-output-text"
        store.finish_step(path, job, "intake", result["output"], tool_calls=[result])
    elif outcome == "failed":
        result["error"] = "unique-error-text"
        store.fail_run(path, job, "调用异常", tool_calls=[result])
    else:
        store.recover_interrupted(path)
    final = store.issue_detail(path, 1)
    call, = final["attempts"][0]["steps"][0]["tool_calls"]
    assert call["id"] == start["tool_call_id"] and call["status"] != "running"
    events = [e for e in final["events"] if e["kind"].startswith("tool_")]
    if outcome == "completed":
        assert call["output"] == result["output"] and call["elapsed_ms"] == 468
        assert [e["kind"] for e in events] == ["tool_started", "tool_finished", "tool_result"]
    elif outcome == "failed":
        assert call["error"] == result["error"] and call["elapsed_ms"] == 468
        assert [e["kind"] for e in events] == ["tool_started", "tool_failed", "tool_result"]
    else:
        assert call["status"] == "failed" and call["error"] and "elapsed_ms" not in call
        assert [e["kind"] for e in events] == ["tool_started", "tool_failed"]
    assert all(e["tool_call_id"] == call["id"] for e in events)
    assert "unique-" not in str(events)
