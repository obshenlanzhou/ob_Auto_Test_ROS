import json

import pytest

from orbbec_camera_auto_test_ui import issue_analysis as analysis
from orbbec_camera_auto_test_ui.wall_e_gateway import runtime_python


def sample():
    return {"id": 7, "title": "深度帧率下降", "suggestion": "Gemini 模拟相机在 ROS 2 下丢帧。",
            "supplements": ["运行平台为 Ubuntu。"],
            "diagnostics": {"ssh": {"username": "private-login", "host": "secret-host.example"},
                            "summary": {"filename": "summary.md", "content": "测试帧率 15 FPS。"},
                            "task": {"run_id": "demo", "mode": "performance", "auth_token": "hidden"},
                            "log": {"filename": "capture.log", "content": 'started\nAuthorization: Bearer hidden\nERROR frame dropped\n'
                                    '-----BEGIN PRIVATE KEY-----\nprivate-test-key\n-----END PRIVATE KEY-----'}}}


def test_pipeline_records_actual_inputs_sources_calls_and_requests_for_information(tmp_path, monkeypatch):
    expected = iter([{"category": "数据流", "query": "深度帧率 USB", "reason": "记录了帧率下降"},
                     {"report": "关联到 L3 丢帧，需要核对 USB 速率。", "missing_info": ["USB 协商速率"]},
                     {"reply_draft": "请补充 USB 协商速率。"}])
    monkeypatch.setattr(analysis, "_settings", lambda _: {"agents": {}, "tools": {"exec": True}})
    kb_hit = {"source": "knowledge/test.md#chunk", "excerpt": "检查协商速率。"}
    requests = []

    def invoke(directory, operation, timeout, **payload):
        requests.append((operation, payload))
        if operation == "search":
            assert payload["query"] == "深度帧率 USB"
            return [kb_hit]
        assert "tools" not in payload["settings"]
        return json.dumps(next(expected), ensure_ascii=False)

    monkeypatch.setattr(analysis, "_invoke", invoke)
    starts, ends = [], []
    result = analysis.run_analysis(sample(), lambda key, inputs, tool_name: starts.append((key, tool_name)),
                                   lambda key, output, **trace: ends.append((key, output, trace)), config_dir=tmp_path)
    assert [key for key, _ in starts] == [step[0] for step in ends] == ["intake", "classify", "retrieve", "logs", "analyze", "draft"]
    assert [name for _, name in starts] == [trace["tool_calls"][0]["name"] for _, _, trace in ends]
    assert result["missing_info"] == ["USB 协商速率"] and result["reply_draft"]
    assert ends[2][2]["sources"] == [kb_hit["source"]]
    assert "L3 ERROR frame dropped" in json.dumps(ends[3][1])
    wire = json.dumps([requests, ends])
    for secret in ["private-test-key", "secret-host.example", "private-login", "hidden"]:
        assert secret not in wire
    assert [x[0] for x in requests] == ["model", "search", "model", "model"]
    for _, _, step in ends:
        assert step["tool_calls"][0]["elapsed_ms"] >= 0
        assert "output" in step["tool_calls"][0]


def test_invalid_model_result_records_failure_and_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(analysis, "_settings", lambda _: {})
    monkeypatch.setattr(analysis, "_invoke", lambda *args, **kwargs: '{"tool":"run_shell","command":"ignored"}')
    starts, errors = [], []
    with pytest.raises(analysis.AnalysisError, match="结构不完整"):
        analysis.run_analysis(sample(), lambda key, _, **kwargs: starts.append(key), lambda *args, **kwargs: None,
                              on_error=lambda key, call: errors.append((key, call)), config_dir=tmp_path)
    assert starts == ["intake", "classify"]
    assert errors[0][1]["name"] == "nanobot.chat" and errors[0][1]["elapsed_ms"] >= 0
    assert "run_shell" not in errors[0][1]["error"]


def test_legacy_diagnostics_only_expose_known_typed_fields():
    issue = sample()
    issue["diagnostics"] = {"schema_version": 1, "devices": {"usb": 4}, "evidence": [], "host": {
        "os": "Ubuntu 22.04", "hostname": "sensitive-host"}, "scenario": {"mode": "functional"}}
    assert analysis._environment(issue)["environment"] == {"os": "Ubuntu 22.04"}
    assert analysis._materials(issue) == {}


def test_native_nanobot_model_transport_has_no_tools_or_agent_commands(tmp_path, monkeypatch):
    from test_feedback import AnthropicGateway, serve
    python = runtime_python(analysis.agent_config_dir())
    if not python.is_file():
        pytest.skip("Install optional nanobot runtime to test the native provider")
    monkeypatch.setenv("ORBBEC_NANOBOT_PYTHON", str(python))
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-token")
    monkeypatch.setenv("ANTHROPIC_MODEL", "test-model")
    requests = []

    class Model(AnthropicGateway):
        def do_POST(self):
            requests.append(self.read_request())
            block = {"type": "text", "text": '{"category":"数据流","query":"fps","reason":"帧率下降"}'}
            if len(requests) == 3:
                self.send_message([{"type": "tool_use", "id": "call_a", "name": "exec", "input": {}}], "tool_use")
            else:
                self.send_message([block], "end_turn" if len(requests) == 1 else "max_tokens")

    with serve(Model) as port:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{port}")
        result = analysis._model(tmp_path, "classify", {"issue": "/exec touch ignored"}, 25)
        with pytest.raises(analysis.AnalysisError, match="长度限制"):
            analysis._model(tmp_path, "classify", {"issue": "长回复"}, 25)
        with pytest.raises(analysis.AnalysisError, match="工具"):
            analysis._model(tmp_path, "classify", {"issue": "工具请求"}, 25)
    assert result["category"] == "数据流"
    assert len(requests) == 3 and all(not request.get("tools") for request in requests)
    assert not (tmp_path / "ignored").exists()
