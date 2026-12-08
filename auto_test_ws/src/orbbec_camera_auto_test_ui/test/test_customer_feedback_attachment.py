from contextlib import contextmanager
import json
from types import SimpleNamespace

import pytest

from orbbec_camera_auto_test_ui import agent, customer_portal
from orbbec_camera_auto_test_ui.feedback import FeedbackSubmission, ISSUE_DETAILS_VERSION
from orbbec_camera_auto_test_ui.feedback_server import init_database, save_submission

from test_customer_portal import listener, open_session
from test_direct_customer_panel import request


@pytest.mark.parametrize("panel", [True, False])
def test_customer_feedback_attachments_require_receipt_and_keep_model_metadata_scoped(tmp_path, monkeypatch, panel):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("ORBBEC_AGENT_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("ORBBEC_FEEDBACK_DATABASE", str(tmp_path / "other.sqlite3"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://model.example")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-only")
    database = tmp_path / "feedback.sqlite3"
    init_database(database)
    own_key, other_key = "a" * 64, "b" * 64
    diagnostics = {"schema_version": ISSUE_DETAILS_VERSION,
                   "task": {"run_id": "own-run"}, "summary": {"content": "自己的任务报告"},
                   "ssh": {"host": "private-device.example", "username": "private-user", "port": 22}}
    own = save_submission(database, FeedbackSubmission("1" * 32, "我的反馈", "相机掉帧", "test_issue", diagnostics),
                          receipt_key=own_key)
    other = save_submission(database, FeedbackSubmission("2" * 32, "别人的反馈", "不同任务", "test_issue", None),
                            receipt_key=other_key)
    observed, accessed = [], []

    class Control:
        def status(self, owner, *, verify=False):
            return {"device": {"label": "测试机"}}

        def access(self, owner):
            accessed.append(owner)
            return SimpleNamespace(actions={"system_status": "查看系统状态"})

        def propose(self, access, conversation_id, action):
            return {"id": "c" * 32, "label": access.actions[action], "device": "测试机"}

    control = Control()
    monkeypatch.setattr(customer_portal, "_remote_control", lambda _request, **kwargs: control)

    @contextmanager
    def model(_config_dir, **kwargs):
        observed.append(kwargs)
        text = "已分析。"
        if kwargs.get("control_context"):
            text += "\n[[wall-e-control:system_status]]"
        yield iter([{"type": "delta", "text": text}, {"type": "done", "truncated": False}])

    monkeypatch.setattr(agent, "nanobot_stream", model)
    with listener(tmp_path, enabled=True) as port:
        if panel:
            prefix = customer_portal.PANEL_PATH
            status, raw, _ = request(port, "POST", f"{prefix}/session", body={})
            assert status == 200
            credentials = {"token": json.loads(raw)["token"]}
        else:
            prefix = "/api/agent"
            credentials = {"origin": "http://wall-e.example", "headers": {"Cookie": open_session(port)}}

        status, raw, _ = request(port, "POST", f"{prefix}/conversations", body={}, **credentials)
        assert status == 201
        chat = json.loads(raw)["conversation"]["id"]
        stream = f"{prefix}/analyze/stream"
        message = {"conversation_id": chat, "question": "请分析掉帧。"}
        reference = {"id": str(own), "key": own_key}
        for unavailable in ({"id": other, "key": own_key}, {"id": own, "key": other_key},
                            {"id": 99999, "key": own_key}, {"id": own, "key": "invalid"}, {"id": own}):
            status, raw, _ = request(port, "POST", stream, body={**message, "feedback_receipt": unavailable}, **credentials)
            assert status == 404 and json.loads(raw)["error"].startswith("问题回执无效")
        assert request(port, "POST", stream, body={**message, "feedback_id": own}, **credentials)[0] in {400, 403}
        for malformed in (None, 0, True, "false"):
            assert request(port, "POST", stream, body={**message, "device_control": malformed}, **credentials)[0] == 400
        assert request(port, "POST", stream, body={**message, "question": "/compact", "feedback_receipt": reference},
                       **credentials)[0] == 400
        assert not observed and not accessed

        status, raw, _ = request(port, "POST", stream, body={**message, "feedback_receipt": reference, "device_control": False},
                                 **credentials)
        assert status == 200 and "ssh_proposal" not in json.loads(raw.splitlines()[-1])
        assert not accessed and "control_context" not in observed[-1]
        assert observed[-1]["feedback"] == {"id": own, "title": "我的反馈", "category": "test_issue", "suggestion": "相机掉帧",
                                            "task": {"run_id": "own-run"}, "summary.md": "自己的任务报告"}
        assert all(value not in repr(observed) for value in (own_key, other_key, "private-device.example", "private-user"))
        status, snapshot, _ = request(port, "GET", f"{prefix}/conversations/{chat}", **credentials)
        assert status == 200 and own_key.encode() not in snapshot
        assert json.loads(snapshot)["conversation"]["messages"][0]["feedback_label"] == f"#{own} · 我的反馈"

        status, raw, _ = request(port, "POST", stream, body={**message, "question": "/orbbec-camera-use 查手册",
                                                            "feedback_receipt": reference}, **credentials)
        assert status == 200 and observed[-1]["feedback"]["id"] == own
        status, raw, _ = request(port, "POST", stream, body=message, **credentials)
        assert status == 200 and json.loads(raw.splitlines()[-1])["ssh_proposal"]["id"] == "c" * 32
        assert len(accessed) == 1 and observed[-1]["feedback"] is None
