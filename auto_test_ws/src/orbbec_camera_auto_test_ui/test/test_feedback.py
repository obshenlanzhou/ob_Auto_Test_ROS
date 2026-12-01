from contextlib import closing, contextmanager
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import sqlite3
import threading

from orbbec_camera_auto_test_ui import feedback
from orbbec_camera_auto_test_ui import feedback_diagnostics, server
from orbbec_camera_auto_test_ui.feedback import (
    ATTACHED_ISSUE_PATH, CAPTURE_PATH, DEFAULT_CATEGORY, INBOX_PAGE_SIZE, INBOX_PATH, MAX_BYTES,
    SSH_INFO_PATH, SUBMIT_PATH, SUMMARY_MAX_BYTES, TASK_SUMMARY_PATH, TEST_ISSUE_PATH, list_feedback,
)
from orbbec_camera_auto_test_ui.feedback_server import FeedbackHandler, init_database
from orbbec_camera_auto_test_ui.server import UiHandler


@contextmanager
def serve(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, method, path, *, body=None, headers=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request(method, path, body, headers or {})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def test_database_path_prefers_checkout_and_preserves_legacy_data(tmp_path, monkeypatch):
    checkout = tmp_path / "checkout"
    state_dir = tmp_path / "state"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(feedback, "CHECKOUT_ROOT", checkout)
    monkeypatch.setenv("XDG_STATE_HOME", str(state_dir))
    monkeypatch.delenv("ORBBEC_FEEDBACK_DATABASE", raising=False)

    target = checkout / "feedback.sqlite3"
    assert feedback.default_database() == target

    legacy = state_dir / "orbbec-auto-test" / "feedback.sqlite3"
    init_database(legacy)
    assert feedback.default_database() == legacy

    init_database(target)
    assert feedback.default_database() == target

    configured = tmp_path / "custom.sqlite3"
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(configured))
    assert feedback.default_database() == configured


def test_ui_submits_to_separate_receiver_and_retries_without_duplicate(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    content = {"request_id": "a" * 32, "title": " ", "suggestion": "增加保存选项\n保留原设置"}
    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", f"http://127.0.0.1:{receiver}")
        assert b'href="/feedback"' in request(ui, "GET", "/")[1]
        assert request(ui, "GET", "/feedback")[1] == request(receiver, "GET", "/feedback")[1]
        status, stylesheet = request(receiver, "GET", "/static/feedback.css")
        assert status == 200 and stylesheet
        assert request(ui, "GET", "/static/feedback.css") == (200, stylesheet)
        assert request(receiver, "GET", "/api/runs")[0] == 404
        assert request(receiver, "GET", SUBMIT_PATH)[0] == 404

        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{ui}"}
        for _ in range(2):
            status, response = request(ui, "POST", SUBMIT_PATH, body=json.dumps(content), headers=headers)
            assert status == 201
            assert json.loads(response) == {"id": 1, "category": DEFAULT_CATEGORY}

        issue = {**content, "category": "test_issue", "title": "工具优化"}
        assert request(ui, "POST", TEST_ISSUE_PATH, body=json.dumps(issue), headers=headers)[0] == 409
        issue.update(request_id="c" * 32, title="", suggestion="测试启动时无图像")
        status, response = request(ui, "POST", TEST_ISSUE_PATH, body=json.dumps(issue), headers=headers)
        assert status == 201
        assert json.loads(response) == {"id": 2, "category": "test_issue"}

    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT title, suggestion, category FROM feedback ORDER BY id").fetchall() == [
            ("工具优化", "增加保存选项\n保留原设置", DEFAULT_CATEGORY),
            ("测试问题", "测试启动时无图像", "test_issue"),
        ]


def test_submission_validation_and_unavailable_receiver(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    data = json.dumps({"request_id": "b" * 32, "suggestion": "建议内容"})
    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        headers = {"Content-Type": "application/json"}
        assert request(ui, "POST", SUBMIT_PATH, body=data, headers=headers)[0] == 403
        headers["Origin"] = "http://unrelated.example"
        assert request(receiver, "POST", SUBMIT_PATH, body=data, headers=headers)[0] == 403
        headers["Origin"] = f"http://127.0.0.1:{receiver}"
        assert request(receiver, "POST", SUBMIT_PATH, body=b"x" * (MAX_BYTES + 1), headers=headers)[0] == 413
        for invalid in ("{", json.dumps({"request_id": "b" * 32, "suggestion": " "}),
                        json.dumps({"request_id": "b" * 32, "suggestion": "\ud800"}),
                        json.dumps({"request_id": "b" * 32, "suggestion": "建议内容", "category": []})):
            assert request(receiver, "POST", SUBMIT_PATH, body=invalid, headers=headers)[0] == 400

        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", f"http://127.0.0.1:{receiver}/run")
        headers["Origin"] = f"http://127.0.0.1:{ui}"
        assert request(ui, "POST", SUBMIT_PATH, body=data, headers=headers)[0] == 503


def test_inbox_reads_local_database_in_pages_and_keeps_receiver_submit_only(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(database))
    with serve(UiHandler) as ui:
        assert json.loads(request(ui, "GET", "/api/config")[1])["feedback_inbox_available"] is False
        assert request(ui, "GET", INBOX_PATH)[0] == 404

        init_database(database)
        assert json.loads(request(ui, "GET", "/api/config")[1])["feedback_inbox_available"] is True
        assert json.loads(request(ui, "GET", INBOX_PATH)[1]) == {"entries": [], "next_before": None}

        total = INBOX_PAGE_SIZE + 2
        with closing(sqlite3.connect(database)) as connection, connection:
            connection.executemany(
                "INSERT INTO feedback (request_id, title, suggestion) VALUES (?, ?, ?)",
                ((f"{index:032x}", "优化建议", "建议正文\n保留换行") for index in range(total)),
            )

        status, payload = request(ui, "GET", INBOX_PATH, headers={"Sec-Fetch-Site": "same-origin"})
        assert status == 200
        page = json.loads(payload)
        assert [entry["id"] for entry in page["entries"]] == list(range(total, 2, -1))
        assert page["entries"][0]["suggestion"] == "建议正文\n保留换行"
        assert "request_id" not in page["entries"][0]
        next_page = json.loads(request(ui, "GET", f"{INBOX_PATH}?before={page['next_before']}")[1])
        assert [entry["id"] for entry in next_page["entries"]] == [2, 1]
        assert next_page["next_before"] is None
        assert request(ui, "GET", f"{INBOX_PATH}?before={2**63}")[0] == 400

        assert request(ui, "GET", INBOX_PATH, headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
        assert request(ui, "GET", INBOX_PATH, headers={"Host": "feedback.example"})[0] == 403
        with serve(partial(FeedbackHandler, database=database)) as receiver:
            assert request(receiver, "GET", INBOX_PATH)[0] == 404


def test_existing_database_keeps_feedback_and_adds_default_category(tmp_path):
    database = tmp_path / "feedback.sqlite3"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("""
            CREATE TABLE feedback (
                id INTEGER PRIMARY KEY,
                request_id TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                suggestion TEXT NOT NULL,
                received_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            )
        """)
        connection.execute("INSERT INTO feedback (id, request_id, title, suggestion) VALUES (?, ?, ?, ?)",
                           (12, "a" * 32, "原有标题", "原有反馈"))

    entries = list(list_feedback(database))
    assert entries[0]["category"] == DEFAULT_CATEGORY
    init_database(database)
    init_database(database)
    assert list(list_feedback(database)) == entries
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT id, category FROM feedback").fetchall() == [(12, DEFAULT_CATEGORY)]


def test_capture_and_attach_historical_diagnostics_with_private_download(tmp_path, monkeypatch):
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(database))
    run_id = "20261201_103000_functional"
    directory = tmp_path / "runs" / run_id
    directory.mkdir(parents=True)
    monkeypatch.setattr(server, "UI_RESULTS_ROOT", directory.parent)
    outdated_setup = str(tmp_path / "old" / "setup.bash")
    for file, contents in {
        "ui_request.json": {"mode": "functional", "request": {
            "ros_version": "2", "launch_file": "gemini.launch.py", "stream_options": {"depth": "true"},
            "camera_setup": outdated_setup,
            "launch_args": "depth_fps:=30\napi_token:=dummy-launch-secret",
        }},
        "ui_status.json": {"status": "failed", "exit_code": 1},
        "result.json": {"status": "failed", "environment": {"camera": {
            "camera_model": "Gemini", "firmware_version": "1.2.3", "serial_number": "HISTORICAL",
        }}},
    }.items():
        (directory / file).write_text(json.dumps(contents), encoding="utf-8")
    (directory / "summary.md").write_text("Camera did not stream", encoding="utf-8")
    (directory / "ui_stdout.log").write_text("Authorization: Bearer dummy-log-secret\nstream timeout", encoding="utf-8")

    sysfs = tmp_path / "usb"
    camera = sysfs / "1-2"
    camera.mkdir(parents=True)
    for file, value in {"idVendor": "2bc5", "idProduct": "066b", "serial": "USB-SERIAL", "speed": "5000"}.items():
        (camera / file).write_text(value, encoding="utf-8")
    monkeypatch.setattr(feedback_diagnostics, "USB_DEVICES", sysfs)
    driver_setup = tmp_path / "setup.bash"
    driver_setup.touch()
    monkeypatch.setattr(feedback_diagnostics, "setup_defaults", lambda: {
        "2": {"ros_setup": "", "driver_setup": str(driver_setup)},
    })
    monkeypatch.setattr(server, "_diagnostic_camera_query", lambda payload: {
        "devices": [{"serial": "LIVE", "firmware_version": "2.0", "ignored": "unneeded"}],
        "output": "raw driver output should not transfer",
    })

    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        monkeypatch.setenv("ORBBEC_FEEDBACK_URL", f"http://127.0.0.1:{receiver}")
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        assert request(receiver, "GET", CAPTURE_PATH)[0] == 404
        assert request(ui, "GET", CAPTURE_PATH, headers={"Host": "test.example"})[0] == 403
        assert request(ui, "POST", CAPTURE_PATH, body="{}")[0] == 403
        assert json.loads(request(ui, "GET", CAPTURE_PATH)[1])["runs"][0]["run_id"] == run_id
        invalid = json.dumps({"run_id": "../outside"})
        assert request(ui, "POST", CAPTURE_PATH, body=invalid, headers=headers)[0] == 400

        source = {"run_id": run_id}
        status, response = request(ui, "POST", CAPTURE_PATH, body=json.dumps(source), headers=headers)
        assert status == 200
        assert "log_tail" not in json.loads(response)["evidence"]
        source["include_log"] = True
        status, response = request(ui, "POST", CAPTURE_PATH, body=json.dumps(source), headers=headers)
        assert status == 200
        diagnostics = json.loads(response)
        assert diagnostics["scenario"]["parameters"]["launch_file"] == "gemini.launch.py"
        assert diagnostics["scenario"]["parameters"]["camera_setup"] == outdated_setup
        assert diagnostics["devices"]["ros2_probe"]["camera_setup"] == str(driver_setup)
        assert diagnostics["scenario"]["exit_code"] == 1
        assert diagnostics["devices"]["usb"][0]["speed_mbps"] == "5000"
        assert diagnostics["devices"]["ros2"][0] == {"serial": "LIVE", "firmware_version": "2.0"}
        assert diagnostics["evidence"]["recorded_cameras"][0]["serial_number"] == "HISTORICAL"
        assert b"stream timeout" in response and b"dummy-" not in response
        assert b"raw driver output should not transfer" not in response

        entry = {"request_id": "c" * 32, "category": "test_issue", "suggestion": "图像流超时",
                 "diagnostics": diagnostics}
        for _ in range(2):
            status, response = request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(entry), headers=headers)
            assert status == 201
            assert json.loads(response) == {"id": 1, "category": "test_issue", "has_diagnostics": True}
        entry["diagnostics"] = {**diagnostics, "new_value": "changed"}
        assert request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(entry), headers=headers)[0] == 409
        assert request(ui, "POST", SUBMIT_PATH, body=json.dumps(entry), headers=headers)[0] == 400

        records = json.loads(request(ui, "GET", INBOX_PATH)[1])["entries"]
        assert len(records) == 1 and records[0]["has_diagnostics"] and "diagnostics" not in records[0]
        export = f"{INBOX_PATH}/1/diagnostics"
        assert request(receiver, "GET", export)[0] == 404
        assert request(ui, "GET", export, headers={"Host": "test.example"})[0] == 403
        assert json.loads(request(ui, "GET", export)[1])["diagnostics"] == diagnostics


def test_test_issue_preserves_summary_and_only_saves_ssh_connection_fields(tmp_path, monkeypatch):
    from urllib.parse import urlencode

    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(database))
    run_id = "20261201_103000_functional"
    run = tmp_path / "runs" / run_id
    run.mkdir(parents=True)
    monkeypatch.setattr(server, "UI_RESULTS_ROOT", run.parent)
    (run / "ui_request.json").write_text('{"mode":"functional"}', encoding="utf-8")
    (run / "ui_status.json").write_text('{"status":"failed"}', encoding="utf-8")
    markdown = "\ufeff# 测试报告\r\n\r\n" + "a" * 70_000
    (run / "summary.md").write_bytes(markdown.encode("utf-8"))
    (run / "iteration_01").mkdir()
    (run / "iteration_01" / "summary.md").write_text("# 本轮报告", encoding="utf-8")
    (run / "iteration_02").mkdir()
    (run / "iteration_02" / "summary.md").symlink_to(run / "ui_request.json")
    # Only summary.md files inside the selected run can be fetched.
    (tmp_path / "summary.md").write_text("hidden", encoding="utf-8")
    (run / "outside").mkdir()
    (run / "outside" / "summary.md").symlink_to(tmp_path / "summary.md")
    monkeypatch.setattr(server, "local_ssh_info", lambda: {"host": "test-machine", "username": "tester", "port": 2222})

    with serve(partial(FeedbackHandler, database=database)) as receiver, serve(UiHandler) as ui:
        monkeypatch.delenv("ORBBEC_FEEDBACK_URL", raising=False)
        monkeypatch.setattr(feedback, "DEFAULT_FEEDBACK_URL", f"http://127.0.0.1:{receiver}")
        headers = {"Origin": f"http://127.0.0.1:{ui}", "Content-Type": "application/json"}
        assert request(receiver, "GET", SSH_INFO_PATH)[0] == 404
        assert request(ui, "GET", SSH_INFO_PATH, headers={"Host": "example.test"})[0] == 403
        ssh = json.loads(request(ui, "GET", SSH_INFO_PATH)[1])
        assert ssh["port"] == 2222

        path = f"{TASK_SUMMARY_PATH}?{urlencode({'run_id': run_id})}"
        info = json.loads(request(ui, "GET", path)[1])
        assert info["task"]["mode"] == "functional"
        assert info["reports"] == ["summary.md", "iteration_01/summary.md"]
        assert request(ui, "GET", f"{path}&name=../summary.md")[0] == 400
        assert request(ui, "GET", f"{path}&name=iteration_02/summary.md")[0] == 404
        status, body = request(ui, "GET", f"{path}&name=summary.md")
        assert status == 200
        report = json.loads(body)
        assert report["content"] == markdown

        details = {"schema_version": 2, "ssh": {**ssh, "password": "dummy-password"},
                   "summary": report, "task": info["task"]}
        payload = {"request_id": "d" * 32, "category": "test_issue", "suggestion": "测试失败",
                   "diagnostics": details}
        status, body = request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(payload), headers=headers)
        assert status == 201 and json.loads(body)["has_diagnostics"]
        exported = f"{INBOX_PATH}/1"
        status, body = request(ui, "GET", f"{exported}/diagnostics")
        assert status == 200
        assert json.loads(body)["diagnostics"]["ssh"] == ssh
        assert request(ui, "GET", f"{exported}/summary.md") == (200, markdown.encode("utf-8"))
        assert request(receiver, "GET", f"{exported}/summary.md")[0] == 404

        details["summary"]["content"] = "a" * (SUMMARY_MAX_BYTES + 1)
        assert request(ui, "POST", ATTACHED_ISSUE_PATH, body=json.dumps(payload), headers=headers)[0] == 413
