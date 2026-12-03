from contextlib import closing
from functools import partial
from http.client import HTTPConnection
import json

from orbbec_camera_auto_test_ui import issue_store
from orbbec_camera_auto_test_ui.feedback import LOG_ISSUE_PATH
from orbbec_camera_auto_test_ui.feedback_server import FeedbackHandler, init_database
from orbbec_camera_auto_test_ui.issue_worker import process_one
from orbbec_camera_auto_test_ui.server import UiHandler
from test_feedback import request, serve


def headers(port):
    return {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}


def test_tracked_log_submission_and_scoped_progress(tmp_path, monkeypatch):
    db = tmp_path / "issues.sqlite3"
    init_database(db)
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(db))
    key = "35" * 32
    with serve(partial(FeedbackHandler, database=db)) as receiver, serve(UiHandler) as ui:
        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", f"http://127.0.0.1:{receiver}")
        log = {"filename": "测量.log", "content": "设备报告 30fps\nWARN missed frame"}
        payload = {"category": "test_issue", "request_id": "a" * 32, "title": "掉帧",
                   "suggestion": "接收帧数异常", "diagnostics": {"schema_version": 2, "log": log}}
        tracked = {**headers(ui), "X-Feedback-Tracking": key}
        for _ in range(2):
            status, body = request(ui, "POST", LOG_ISSUE_PATH, body=json.dumps(payload), headers=tracked)
            assert status == 201
            assert json.loads(body)["progress_url"] == f"http://127.0.0.1:{receiver}/feedback/progress"
        assert request(ui, "POST", LOG_ISSUE_PATH, body=json.dumps(payload),
                       headers={**tracked, "X-Feedback-Tracking": "ba" * 32})[0] == 409
        progress = "/api/feedback/progress/1"
        assert request(receiver, "GET", progress)[0] == 404
        assert request(receiver, "GET", "/api/issues")[0] == 404
        assert request(ui, "GET", "/issues")[0] == 200
        assert request(ui, "GET", "/issues", headers={"Host": "other.test"})[0] == 404
        assert request(ui, "GET", "/api/issues", headers={"Host": "other.test"})[0] == 403
        exchange = json.dumps({"key": key})
        assert request(receiver, "POST", progress + "/session", body=exchange,
                       headers={**headers(receiver), "Origin": "http://another.test"})[0] == 403
        with closing(HTTPConnection("127.0.0.1", receiver, timeout=3)) as conn:
            conn.request("POST", progress + "/session", exchange, headers(receiver))
            response = conn.getresponse()
            assert response.status == 200 and response.read()
            cookie_header = response.getheader("Set-Cookie")
            assert "HttpOnly" in cookie_header and "SameSite=Strict" in cookie_header
        cookie = {"Cookie": cookie_header.split(";", 1)[0]}
        assert request(receiver, "GET", "/api/feedback/progress/2", headers=cookie)[0] == 404
        detail = json.loads(request(receiver, "GET", progress, headers=cookie)[1])
        assert detail["diagnostics"]["log"] == log and detail["queued"] and detail["attempt"] == 0

        def analyzer(record, started, finished, **kwargs):
            assert record["diagnostics"]["log"] == log
            for step in issue_store.STEPS:
                started(step, {"source": "test"})
                finished(step, {"read": True}, tool_calls=[], sources=["test.log"], conclusion="OK")
            return {"report": "核对频率", "reply_draft": "请补充固件版本", "missing_info": ["固件"]}

        assert process_one(db, analyze=analyzer)
        assert not process_one(db, analyze=analyzer)
        detail = json.loads(request(receiver, "GET", progress, headers=cookie)[1])
        assert detail["status"] == "waiting" and len(detail["attempts"][0]["steps"]) == 6
        assert detail["actions"] == ["supplement"]
        assert "submit_review" in json.loads(request(ui, "GET", "/api/issues/1")[1])["actions"]
        action = {"action": "approve", "expected_revision": detail["revision"]}
        assert request(receiver, "POST", progress + "/actions", body=json.dumps(action),
                       headers={**headers(receiver), **cookie})[0] == 403
        assert request(receiver, "POST", progress + "/actions", body=json.dumps({**action, "action": "submit_review"}),
                       headers={**headers(receiver), **cookie})[0] == 403
        cursor = detail["events"][-2]["id"]
        with closing(HTTPConnection("127.0.0.1", receiver, timeout=3)) as conn:
            conn.request("GET", progress + "/events?after=0", headers={**cookie, "Last-Event-ID": str(cursor)})
            with conn.getresponse() as response:
                assert response.getheader("Content-Type").startswith("text/event-stream")
                lines = [response.readline() for _ in range(6)]
                assert lines[3] == f"id: {detail['events'][-1]['id']}\n".encode()
                assert json.loads(lines[4].removeprefix(b"data: "))["kind"] == "run_finished"
        action.update(action="supplement", note="测试固件 v1")
        status, body = request(receiver, "POST", progress + "/actions", body=json.dumps(action),
                               headers={**headers(receiver), **cookie})
        assert status == 200 and json.loads(body)["queued"]
        assert issue_store.claim_issue(db)["supplements"] == ["测试固件 v1"]
        assert request(receiver, "GET", "/feedback/progress")[0] == 200
        assert request(receiver, "GET", "/static/issue-workspace.js")[0] == 200
        # A retry with an invalid attachment never overwrites the original evidence.
        log["filename"] = "../report.log"
        assert request(ui, "POST", LOG_ISSUE_PATH, body=json.dumps(payload), headers=tracked)[0] == 400


def test_sse_exposes_tool_lifecycle_before_operation_finishes(tmp_path, monkeypatch):
    from orbbec_camera_auto_test_ui.feedback import FeedbackSubmission
    from orbbec_camera_auto_test_ui.feedback_server import save_submission

    path = tmp_path / "issues.sqlite3"
    init_database(path)
    receipt = save_submission(path, FeedbackSubmission("a" * 32, "反馈", "描述", "test_issue"))
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(path))
    job = issue_store.claim_issue(path)
    with serve(UiHandler) as ui, closing(HTTPConnection("127.0.0.1", ui, timeout=3)) as conn:
        conn.request("GET", f"/api/issues/{receipt}/events")
        with conn.getresponse() as response:
            def next_frame():
                while line := response.readline():
                    if line.startswith(b"data: "):
                        return json.loads(line[6:])
                raise AssertionError("SSE closed")

            assert next_frame()["type"] == "CUSTOM"
            assert next_frame()["type"] == "RUN_STARTED"
            issue_store.start_step(path, job, "intake", "private-input", tool_name="read_issue_fields")
            assert next_frame()["type"] == "STEP_STARTED"
            start = next_frame()
            assert start["type"] == "TOOL_CALL_START" and start["status"] == "running"
            assert (start["threadId"], start["runId"], start["stepName"]) == ("issue-1", "issue-1-run-1", "intake")
            assert start["toolCallName"] == "read_issue_fields"
            assert "private-input" not in str(start)
            issue_store.fail_run(path, job, "工具不可用", tool_calls=[{"name": "read_issue_fields", "error": "read failed"}])
            end, result, failed_step, failed_run = [next_frame() for _ in range(4)]
            assert end["type"] == "TOOL_CALL_END" and end["status"] == "failed"
            assert result["type"] == "TOOL_CALL_RESULT" and result["status"] == "failed"
            assert result["toolCallId"] == end["toolCallId"] == start["toolCallId"]
            assert failed_step["type"] == "CUSTOM" and failed_step["name"] == "step_failed"
            assert failed_run["type"] == "RUN_ERROR"
