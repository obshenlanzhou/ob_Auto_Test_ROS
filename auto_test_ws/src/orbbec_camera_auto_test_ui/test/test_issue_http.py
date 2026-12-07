from contextlib import closing
from functools import partial
from http import HTTPStatus
from http.client import HTTPConnection, HTTPSConnection
import json
import shutil
import sqlite3
import ssl
import subprocess
from unittest.mock import Mock

import pytest

from orbbec_camera_auto_test_ui import feedback, feedback_diagnostics, issue_analysis, issue_store, issue_worker, server
from orbbec_camera_auto_test_ui.feedback import LOG_ISSUE_PATH, REMOTE_ISSUE_PATH, get_feedback_record
from orbbec_camera_auto_test_ui.feedback_server import FeedbackHandler, init_database
from orbbec_camera_auto_test_ui.issue_worker import process_one
from orbbec_camera_auto_test_ui.server import UiHandler
from test_feedback import request, serve


def headers(port):
    return {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}


@pytest.fixture
def feedback_key_state(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))


@pytest.mark.usefixtures("feedback_key_state")
@pytest.mark.parametrize(("scheme", "first_attempt_fails"), [
    pytest.param("http", False, id="lan-http"),
    pytest.param("https", False, id="https"),
    pytest.param("http", True, id="ssh-failure-and-retry"),
])
def test_device_feedback_queues_ssh_for_analysis(tmp_path, monkeypatch, scheme, first_attempt_fails):
    tls = None
    host = "127.0.0.1"
    connection_type = HTTPConnection
    if scheme == "https":
        openssl = shutil.which("openssl")
        if not openssl:
            pytest.skip("openssl is needed for the TLS integration test")
        certificate, private_key = tmp_path / "test.pem", tmp_path / "test.key"
        subprocess.run(
            [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
             "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
             "-keyout", str(private_key), "-out", str(certificate)],
            check=True, capture_output=True,
        )
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(certificate, private_key)
        monkeypatch.setenv("SSL_CERT_FILE", str(certificate))
        host = "localhost"
        connection_type = HTTPSConnection

    db = tmp_path / "issues.sqlite3"
    init_database(db)
    root = tmp_path / "auto_test_ws" / "results" / "ui_runs"
    run = root / "20261203_160000_functional"
    run.mkdir(parents=True)
    (run / "ui_stdout.log").write_text("WARN frame timing\n", encoding="utf-8")
    monkeypatch.setattr(server, "UI_RESULTS_ROOT", root)
    monkeypatch.setattr(feedback_diagnostics, "local_ssh_info", lambda: {
        "host": "reported-address", "hostname": "camera-test", "username": "tester", "port": 2222,
    })
    monkeypatch.setattr(feedback_diagnostics, "_usb_cameras", lambda: [
        {"name": "Gemini Camera", "pid": "0123", "connection": "USB"},
    ])
    password = " incoming-test-password "
    connections = []
    model_inputs = []
    launch_path = "logs/test_0001/camera.launch.log"

    def fetch(host, username, port, secret, results_root, run_id):
        connections.append((host, username, port, results_root, run_id))
        assert secret == password
        if first_attempt_fails and len(connections) == 1:
            raise feedback.FeedbackError(HTTPStatus.UNAUTHORIZED, "设备登录失败。")
        return {
            "log_tail": "WARN frame timing",
            "launch_log": {"filename": launch_path, "content": "ERROR launch failed"},
        }

    def model(directory, step, evidence, timeout):
        model_inputs.append((step, evidence))
        return {
            "classify": {"category": "测试", "query": "设备日志", "reason": "测试日志"},
            "analyze": {"report": "设备日志分析", "missing_info": []},
            "draft": {"reply_draft": "已检查日志"},
        }[step]

    monkeypatch.setattr(issue_worker, "fetch_remote_log", fetch)
    monkeypatch.setattr(issue_analysis, "_model", model)
    monkeypatch.setattr(issue_analysis, "_invoke", lambda *args, **kwargs: [])
    handler = partial(FeedbackHandler, database=db)
    content = {"request_id": "d" * 32, "category": "test_issue"}
    if first_attempt_fails:
        content["diagnostics"] = {
            "schema_version": 2,
            "log": {"filename": "manual.log", "content": "WARN uploaded evidence"},
        }

    with serve(handler, tls=tls) as receiver, serve(UiHandler) as ui:
        receiver_url = f"{scheme}://{host}:{receiver}"
        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", receiver_url)
        tracked = {**headers(ui), "X-Feedback-Tracking": "35" * 32}
        body = json.dumps({**content, "ssh_password": password, "source": {"host": "override.invalid"}})
        for origin in (receiver_url, "https://other.test"):
            with closing(connection_type(host, receiver, timeout=3)) as connection:
                connection.request("POST", REMOTE_ISSUE_PATH, body, {
                    "Content-Type": "application/json", "Origin": origin,
                })
                with closing(connection.getresponse()) as response:
                    assert response.status == 403
        assert not connections

        assert b"<body data-auto-ssh>" in request(ui, "GET", "/feedback")[1]
        assert b"data-auto-ssh" not in request(ui, "GET", "/feedback", headers={"Host": "network.test"})[1]
        assert request(ui, "POST", REMOTE_ISSUE_PATH, body=json.dumps(content), headers=tracked)[0] == 400
        assert request(ui, "POST", REMOTE_ISSUE_PATH, body=body, headers={
            **tracked, "Host": "network.test", "Origin": "http://network.test",
        })[0] == 403

        status, response = request(ui, "POST", REMOTE_ISSUE_PATH, body=body, headers=tracked)
        assert status == 201
        result = json.loads(response)
        assert result["remote_log_queued"] is True
        assert result["progress_url"] == f"{receiver_url}/feedback/progress"
        assert request(ui, "POST", REMOTE_ISSUE_PATH, body=body, headers=tracked) == (status, response)
        assert request(ui, "POST", REMOTE_ISSUE_PATH, body=body, headers={
            **tracked, "X-Feedback-Tracking": "ab" * 32,
        })[0] == 409

    receipt = result["id"]
    assert not connections
    detail = issue_store.issue_detail(db, receipt)
    assert detail["queued"] and detail["attempt"] == 0
    assert detail["suggestion"] == ""
    assert detail["diagnostics"]["ssh"] == {"host": "127.0.0.1", "username": "tester", "port": 2222}
    assert not detail["diagnostics"].get("evidence")
    with closing(sqlite3.connect(db)) as database:
        ciphertext, = database.execute(
            "SELECT password_ciphertext FROM issue_ssh_credentials WHERE feedback_id=?", (receipt,),
        ).fetchone()
        assert isinstance(ciphertext, bytes) and password.encode() not in ciphertext
    assert password.encode() not in db.read_bytes()
    assert password.encode() not in response
    assert "ssh_password" not in json.dumps(detail)

    assert process_one(db)
    if first_attempt_fails:
        detail = issue_store.issue_detail(db, receipt)
        assert detail["diagnostics"]["remote_log"]["status"] == "failed"
        assert "设备登录失败" in json.dumps(detail, ensure_ascii=False)
        _, evidence = next(call for call in model_inputs if call[0] == "analyze")
        assert list(evidence["attachments"]) == ["manual.log"]
        issue_store.issue_action(db, receipt, "retry", "", detail["revision"])
        assert process_one(db)
    assert connections == [("127.0.0.1", "tester", 2222, str(root), run.name)] * (1 + first_attempt_fails)
    detail = issue_store.issue_detail(db, receipt)
    assert detail["status"] == "review"
    assert detail["diagnostics"]["remote_log"]["status"] == "collected"
    assert detail["diagnostics"]["evidence"]["launch_log"]["filename"] == launch_path
    assert len([event for event in detail["events"] if event["kind"] == "remote_log_collection"]) == (
        1 + first_attempt_fails
    )
    evidence = [data for step, data in model_inputs if step == "analyze"][-1]
    assert evidence["issue"]["devices"] == [{"name": "Gemini Camera", "connection": "USB"}]
    assert evidence["issue"]["task"]["run_id"] == run.name
    assert evidence["attachments"]["远程测试日志"]["matches"] == ["L1 WARN frame timing"]
    assert any(launch_path in name and data["matches"] == ["L1 ERROR launch failed"]
               for name, data in evidence["attachments"].items())
    assert password.strip() not in json.dumps(model_inputs, ensure_ascii=False)
    assert password.strip() not in json.dumps(detail, ensure_ascii=False)
    assert ciphertext.decode("ascii") not in json.dumps(model_inputs, ensure_ascii=False)
    assert ciphertext.decode("ascii") not in json.dumps(detail, ensure_ascii=False)

    issue_store.issue_action(db, receipt, "approve", "", detail["revision"])
    with closing(sqlite3.connect(db)) as database:
        assert database.execute(
            "SELECT count(*) FROM issue_ssh_credentials WHERE feedback_id=?", (receipt,),
        ).fetchone() == (0,)


@pytest.mark.usefixtures("feedback_key_state")
def test_saved_ssh_password_is_available_only_on_request_from_local_issue_workspace(tmp_path, monkeypatch):
    db = tmp_path / "issues.sqlite3"
    init_database(db)
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(db))
    monkeypatch.setattr(issue_worker, "fetch_remote_log", Mock(return_value={}))
    password = " device test password "
    key = "45" * 32
    submission = {
        "request_id": "f" * 32, "category": "test_issue", "ssh_password": password,
        "source": {
            "username": "tester", "port": 2222, "run_id": "test_run",
            "results_root": "/test/auto_test_ws/results/ui_runs",
            "host": {"hostname": "camera-test"}, "usb_cameras": [],
        },
    }
    with serve(partial(FeedbackHandler, database=db)) as receiver, serve(UiHandler) as ui:
        status, response = request(receiver, "POST", REMOTE_ISSUE_PATH, body=json.dumps(submission), headers={
            "Content-Type": "application/json", "X-Feedback-Tracking": key,
        })
        assert status == 201
        receipt = json.loads(response)["id"]
        with closing(sqlite3.connect(db)) as database:
            ciphertext, = database.execute(
                "SELECT password_ciphertext FROM issue_ssh_credentials WHERE feedback_id=?", (receipt,),
            ).fetchone()
        issue_path = f"/api/issues/{receipt}"
        reveal_path = issue_path + "/ssh-password"
        status, body = request(ui, "GET", issue_path)
        assert status == 200 and json.loads(body)["ssh_password_available"] is True
        assert password.strip().encode() not in body and ciphertext not in body
        assert request(ui, "GET", reveal_path)[0] == 404

        invalid_headers = (
            {"Content-Type": "application/json"},
            {**headers(ui), "Origin": "https://other.test"},
            {**headers(ui), "Host": "network.test", "Origin": "http://network.test"},
        )
        for blocked_headers in invalid_headers:
            status, body = request(ui, "POST", reveal_path, body="{}", headers=blocked_headers)
            assert status == 403 and password.strip().encode() not in body

        with closing(HTTPConnection("127.0.0.1", ui, timeout=3)) as connection:
            connection.request("POST", reveal_path, "{}", headers(ui))
            with closing(connection.getresponse()) as response:
                assert response.status == 200
                assert response.getheader("Cache-Control") == "no-store"
                assert json.load(response) == {"password": password}

        progress = f"/api/feedback/progress/{receipt}"
        with closing(HTTPConnection("127.0.0.1", receiver, timeout=3)) as connection:
            connection.request("POST", progress + "/session", json.dumps({"key": key}), headers(receiver))
            with closing(connection.getresponse()) as response:
                assert response.status == 200
                cookie = response.getheader("Set-Cookie").split(";", 1)[0]
                response.read()
        status, body = request(receiver, "GET", progress, headers={"Cookie": cookie})
        assert status == 200 and "ssh_password_available" not in json.loads(body)
        assert password.strip().encode() not in body and ciphertext not in body
        assert request(receiver, "POST", progress + "/ssh-password", body="{}", headers={
            **headers(receiver), "Cookie": cookie,
        })[0] == 404

        def analyze(record, start, finish, **kwargs):
            for step in issue_store.STEPS:
                start(step, {})
                finish(step, {})
            return {"missing_info": []}

        assert process_one(db, analyze=analyze)
        status, body = request(ui, "GET", issue_path)
        assert status == 200 and json.loads(body)["status"] == "review"
        action = {"action": "approve", "expected_revision": json.loads(body)["revision"]}
        assert request(ui, "POST", issue_path + "/actions", body=json.dumps(action), headers=headers(ui))[0] == 200
        status, body = request(ui, "GET", issue_path)
        assert status == 200 and json.loads(body)["ssh_password_available"] is False
        assert request(ui, "POST", reveal_path, body="{}", headers=headers(ui))[0] == 404


@pytest.mark.usefixtures("feedback_key_state")
@pytest.mark.parametrize(("peer_address", "expected_status"), [
    ("10.1.2.3", HTTPStatus.CREATED),
    ("fd00::1", HTTPStatus.CREATED),
    ("8.8.8.8", HTTPStatus.UPGRADE_REQUIRED),
])
def test_remote_log_receiver_uses_socket_peer_for_lan_access(tmp_path, monkeypatch, peer_address, expected_status):
    db = tmp_path / "issues.sqlite3"
    init_database(db)
    fetch = Mock(return_value={})
    monkeypatch.setattr(issue_worker, "fetch_remote_log", fetch)

    def classified_peer_handler(connection, peer, http_server):
        FeedbackHandler(connection, (peer_address, peer[1]), http_server, database=db)

    body = {
        "request_id": "d" * 32, "category": "test_issue", "ssh_password": "test-password",
        "source": {
            "username": "tester", "port": 22, "run_id": "test_run",
            "results_root": "/test/auto_test_ws/results/ui_runs",
            "host": {"hostname": "camera-test"}, "usb_cameras": [],
        },
    }
    with serve(classified_peer_handler) as receiver:
        status, response = request(receiver, "POST", REMOTE_ISSUE_PATH, body=json.dumps(body), headers={
            "Content-Type": "application/json", "X-Forwarded-For": "192.168.1.2", "Forwarded": "for=192.168.1.2",
        })
    assert status == expected_status
    assert b"test-password" not in response
    fetch.assert_not_called()
    record = get_feedback_record(db, 1)
    if expected_status == HTTPStatus.CREATED:
        assert process_one(db, analyze=lambda *args, **kwargs: {"missing_info": ["更多日志"]})
        fetch.assert_called_once_with(peer_address, "tester", 22, "test-password",
                                     "/test/auto_test_ws/results/ui_runs", "test_run")
        assert record["diagnostics"]["ssh"]["host"] == peer_address
    else:
        assert record is None


def test_remote_log_forwarder_never_sends_password_to_public_http_peer(monkeypatch):
    monkeypatch.setenv("ORBBEC_FEEDBACK_URL", "http://10.1.2.3:8765")
    connection = Mock()
    connection.sock.getpeername.return_value = ("8.8.8.8", 8765)
    monkeypatch.setattr(feedback, "HTTPConnection", Mock(return_value=connection))
    submission = feedback.FeedbackSubmission("d" * 32, "", "", feedback.TEST_ISSUE_CATEGORY)
    with pytest.raises(feedback.FeedbackError) as exc:
        feedback.forward_submission(submission, source={"username": "tester"}, ssh_password="test-password")
    assert exc.value.status == HTTPStatus.UPGRADE_REQUIRED
    connection.sock.getpeername.assert_called_once()
    connection.request.assert_not_called()
    connection.send.assert_not_called()
    connection.close.assert_called_once()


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
