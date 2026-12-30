from pathlib import Path
import json
import os
import re
import signal
import subprocess
import sys

import pytest


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = Path(__file__).resolve().parents[4]
STANDALONE_ROOT = REPOSITORY_ROOT / "standalone_test_scripts"
sys.path.insert(0, str(PACKAGE_ROOT))
sys.path.insert(
    0,
    str(REPOSITORY_ROOT / "auto_test_ws" / "src" / "orbbec_camera_auto_test"),
)

import orbbec_camera_auto_test_ui.server as ui_server  # noqa: E402
import orbbec_camera_auto_test_ui.run_manager as run_manager  # noqa: E402
from orbbec_camera_auto_test_ui.standalone import (  # noqa: E402
    REQUIRED_RESULT_KEYS,
    build_command,
    load_manifests,
    manifest_catalog,
    packageable_test_ids,
    validate_request,
    validate_result_contract,
)
from orbbec_camera_auto_test_ui.run_manager import (  # noqa: E402
    RunManager,
    TestJob as _TestJob,
    _build_standalone_progress,
    _standalone_base_run_id,
)


def test_all_seven_standalone_manifests_load():
    manifests = load_manifests(STANDALONE_ROOT)
    assert len(manifests) == 7
    assert {item["id"] for item in manifests} == {
        "export_load_stress_test",
        "firmware_update_stress_test",
        "image_receive_stats_test",
        "launch_param_load_stress",
        "launch_restart_stream_check",
        "preset_upgrade_stress_test",
        "stream_toggle_stress_test",
    }
    manifests_with_launch_args = {
        manifest["id"]
        for manifest in manifests
        if any(field["option"] == "--launch-arg" for field in manifest["fields"])
    }
    assert manifests_with_launch_args == {
        "export_load_stress_test",
        "launch_param_load_stress",
        "launch_restart_stream_check",
        "preset_upgrade_stress_test",
        "stream_toggle_stress_test",
    }
    for manifest in manifests:
        assert re.fullmatch(r"\d+\.\d+(?:\.\d+)?", manifest["version"])
        for field in manifest["fields"]:
            assert field["group"] in {
                "environment",
                "configuration",
                "cameras",
                "limits",
                "advanced",
            }
            assert field["label_en"]
    assert packageable_test_ids(STANDALONE_ROOT) == {
        "export_load_stress_test",
        "firmware_update_stress_test",
        "launch_param_load_stress",
        "launch_restart_stream_check",
        "preset_upgrade_stress_test",
        "stream_toggle_stress_test",
    }


def test_manifest_versions_match_script_versions():
    for manifest in load_manifests(STANDALONE_ROOT):
        command = [sys.executable, manifest["script_path"]]
        if manifest["id"] == "image_receive_stats_test":
            command.extend(["--ros-version", "2"])
        command.append("--version")
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.strip().endswith(manifest["version"])


def test_standalone_ui_exposes_tool_version():
    payload = ui_server.list_standalone_tests()
    assert payload["tests"]
    assert all(item.get("version") for item in payload["tests"])

    template = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "templates"
        / "index.html"
    ).read_text(encoding="utf-8")
    app_js = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")
    assert 'id="standaloneVersion"' in template
    assert "test.version" in app_js


def test_ui_packages_standalone_result_and_opens_run_directory(tmp_path, monkeypatch):
    run_id = "20260902_120000_standalone_firmware_update_stress_test_v2.0.0"
    run_dir = tmp_path / run_id
    run_dir.mkdir()
    (run_dir / "ui_status.json").write_text(
        json.dumps(
            {
                "runner_type": "standalone",
                "test_id": "firmware_update_stress_test",
                "status": "passed",
            }
        ),
        encoding="utf-8",
    )
    (run_dir / "result.json").write_text(
        json.dumps(
            {
                "test_id": "firmware_update_stress_test",
                "status": "passed",
                "details": {"status": "passed", "tests": []},
            }
        ),
        encoding="utf-8",
    )
    opened = []
    monkeypatch.setattr(ui_server, "UI_RESULTS_ROOT", tmp_path)
    monkeypatch.setattr(ui_server.MANAGER, "is_active_run", lambda _run_id: False)
    monkeypatch.setattr(
        ui_server,
        "_open_directory",
        lambda path: opened.append(path) or True,
    )

    payload, status = ui_server.package_run_results(run_id)

    assert status == 200
    assert Path(payload["archive"]).is_file()
    assert payload["directory"] == str(run_dir)
    assert payload["opened"] is True
    assert opened == [run_dir]
    progress = ui_server.get_package_progress(run_id)
    assert progress["status"] == "completed"
    assert progress["processed_bytes"] == progress["total_bytes"] > 0


def test_ui_rejects_packaging_for_image_receive_stats(tmp_path, monkeypatch):
    run_id = "20260902_120000_standalone_image_receive_stats_test_v2.1.1"
    run_dir = tmp_path / run_id
    run_dir.mkdir()
    (run_dir / "ui_status.json").write_text(
        json.dumps(
            {
                "runner_type": "standalone",
                "test_id": "image_receive_stats_test",
                "status": "passed",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(ui_server, "UI_RESULTS_ROOT", tmp_path)
    monkeypatch.setattr(ui_server.MANAGER, "is_active_run", lambda _run_id: False)

    payload, status = ui_server.package_run_results(run_id)

    assert status == 400
    assert "not supported" in payload["error"]


def test_run_history_marks_only_stress_results_as_packageable(tmp_path, monkeypatch):
    for run_id, test_id in (
        ("stress", "firmware_update_stress_test"),
        ("stats", "image_receive_stats_test"),
    ):
        run_dir = tmp_path / run_id
        run_dir.mkdir()
        (run_dir / "ui_status.json").write_text(
            json.dumps(
                {
                    "runner_type": "standalone",
                    "test_id": test_id,
                    "status": "passed",
                }
            ),
            encoding="utf-8",
        )
    monkeypatch.setattr(ui_server, "UI_RESULTS_ROOT", tmp_path)

    runs = {item["run_id"]: item for item in ui_server.list_runs()["runs"]}

    assert runs["stress"]["package_supported"] is True
    assert runs["stats"]["package_supported"] is False


def test_ui_opens_selected_report_directory(tmp_path, monkeypatch):
    run_id = "20260902_120000_functional"
    run_dir = tmp_path / run_id
    run_dir.mkdir()
    opened = []
    monkeypatch.setattr(ui_server, "UI_RESULTS_ROOT", tmp_path)
    monkeypatch.setattr(
        ui_server,
        "_open_directory",
        lambda path: opened.append(path) or True,
    )

    payload, status = ui_server.open_run_directory(run_id)

    assert status == 200
    assert payload == {"directory": str(run_dir), "opened": True}
    assert opened == [run_dir]


def test_standalone_history_has_package_button():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert "async function packageRun(runId, button)" in script
    assert 'packageButton.textContent = "打包"' in script
    assert "if (run.package_supported) actions.append(packageButton)" in script
    assert "/package`" in script


def test_report_preview_has_open_directory_button():
    template = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "templates"
        / "index.html"
    ).read_text(encoding="utf-8")
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert 'id="openReportDirectory"' in template
    assert "async function openRunDirectory(runId, button)" in script
    assert "/open-directory`" in script


def test_standalone_ui_run_directory_includes_tool_version():
    run_id = _standalone_base_run_id("stream_toggle_stress_test", "2.0.0")
    assert re.fullmatch(
        r"\d{8}_\d{6}_standalone_stream_toggle_stress_test_v2\.0\.0",
        run_id,
    )


def test_manifest_options_exist_in_script_help():
    for manifest in load_manifests(STANDALONE_ROOT):
        commands = [[sys.executable, manifest["script_path"], "--help"]]
        if manifest["id"] == "image_receive_stats_test":
            commands.append(
                [sys.executable, manifest["script_path"], "--ros-version", "1", "--help"]
            )
        output = ""
        for command in commands:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
            assert completed.returncode == 0
            output += completed.stdout
        options = set(re.findall(r"(?<!\w)--[a-z0-9-]+", output))
        assert {field["option"] for field in manifest["fields"]} <= options


def test_camera_fields_build_launch_style_specs(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["launch_restart_stream_check"]
    args, values = build_command(
        manifest,
        {
            "ros_version": "2",
            "run_count": "1",
            "launch_file": "camera.launch.py",
            "cameras": [
                {
                    "name": "camera_01",
                    "serial-number": "SN001",
                    "usb-port": "2-1",
                    "device-ip": "",
                    "device-port": "",
                    "config-file-path": "",
                }
            ],
        },
        tmp_path,
    )
    camera_index = args.index("--camera")
    assert args[camera_index + 1] == "name=camera_01,serial-number=SN001,usb-port=2-1"
    assert values["cameras"][0]["serial-number"] == "SN001"
    assert args[-2:] == ["--results-dir", str(tmp_path)]


def test_network_camera_defaults_device_port(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["launch_restart_stream_check"]
    args, values = build_command(
        manifest,
        {
            "run_count": "1",
            "launch_file": "camera.launch.py",
            "cameras": [
                {
                    "name": "camera_01",
                    "device-ip": "192.168.1.10",
                    "device-port": "",
                }
            ],
        },
        tmp_path,
    )

    camera_index = args.index("--camera")
    assert args[camera_index + 1] == (
        "name=camera_01,device-ip=192.168.1.10,device-port=8090"
    )
    assert values["cameras"][0]["device-port"] == "8090"


def test_network_camera_preserves_explicit_device_port(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["launch_restart_stream_check"]
    args, values = build_command(
        manifest,
        {
            "run_count": "1",
            "launch_file": "camera.launch.py",
            "cameras": [
                {
                    "device-ip": "192.168.1.10",
                    "device-port": "9000",
                }
            ],
        },
        tmp_path,
    )

    camera_index = args.index("--camera")
    assert args[camera_index + 1] == "device-ip=192.168.1.10,device-port=9000"
    assert values["cameras"][0]["device-port"] == "9000"


def test_ros_specific_image_fields_are_conditional(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["image_receive_stats_test"]
    base = {"image_topics": ["/camera/color/image_raw"]}

    ros1, _ = build_command(manifest, {**base, "ros_version": "1"}, tmp_path)
    ros2, _ = build_command(manifest, {**base, "ros_version": "2"}, tmp_path)

    assert "--buff-size" in ros1
    assert "--qos" not in ros1
    assert "--qos" in ros2
    assert "--buff-size" not in ros2


def test_launch_param_manifest_requires_camera_config_file():
    manifest = manifest_catalog(STANDALONE_ROOT)["launch_param_load_stress"]
    _values, errors = validate_request(
        manifest,
        {
            "launch_file": "camera.launch.py",
            "cameras": [{"name": "camera"}],
        },
    )
    assert any("config-file-path" in error for error in errors)


def test_stream_toggle_manifest_requires_duration_or_run_count(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["stream_toggle_stress_test"]

    values, errors = validate_request(manifest, {})
    assert values["toggle_mode"] == "all"
    assert values["duration"] == ""
    assert values["run_count"] == ""
    assert "压测时间和压测次数至少填写一项" in errors

    duration_args, _ = build_command(manifest, {"launch_file": "camera.launch.py", "duration": "15m"}, tmp_path)
    count_args, _ = build_command(manifest, {"launch_file": "camera.launch.py", "run_count": "10"}, tmp_path)
    both_args, _ = build_command(
        manifest, {"launch_file": "camera.launch.py", "duration": "1h", "run_count": "20"}, tmp_path
    )

    assert duration_args[duration_args.index("--duration") + 1] == "15m"
    assert "--run-count" not in duration_args
    assert count_args[count_args.index("--run-count") + 1] == "10"
    assert "--duration" not in count_args
    assert "--duration" in both_args and "--run-count" in both_args


def test_stream_toggle_manifest_defaults_mode_by_ros_version(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["stream_toggle_stress_test"]

    ros2_args, ros2_values = build_command(
        manifest, {"ros_version": "2", "launch_file": "camera.launch.py", "run_count": "1"}, tmp_path
    )
    ros1_args, ros1_values = build_command(
        manifest, {"ros_version": "1", "launch_file": "camera.launch", "run_count": "1"}, tmp_path
    )

    assert ros2_values["toggle_mode"] == "all"
    assert ros2_args[ros2_args.index("--toggle-mode") + 1] == "all"
    assert ros1_values["toggle_mode"] == "individual"
    assert ros1_args[ros1_args.index("--toggle-mode") + 1] == "individual"


def test_all_stress_manifests_require_duration_or_run_count():
    manifests = manifest_catalog(STANDALONE_ROOT)
    test_ids = {
        "export_load_stress_test",
        "firmware_update_stress_test",
        "launch_param_load_stress",
        "launch_restart_stream_check",
        "preset_upgrade_stress_test",
        "stream_toggle_stress_test",
    }

    for test_id in test_ids:
        manifest = manifests[test_id]
        values, errors = validate_request(manifest, {})
        assert values["duration"] == ""
        assert values["run_count"] == ""
        assert "压测时间和压测次数至少填写一项" in errors


def test_result_contract_rejects_missing_and_accepts_complete_result(tmp_path):
    result_path = tmp_path / "result.json"
    _payload, errors = validate_result_contract(result_path, "example")
    assert errors == ["result.json is missing"]

    payload = {key: None for key in REQUIRED_RESULT_KEYS}
    payload.update(
        {
            "schema_version": 1,
            "run_id": "run-1",
            "test_id": "example",
            "status": "passed",
            "request": {},
            "environment": {},
            "summary": {},
            "warnings": [],
            "details": {},
            "artifacts": [],
        }
    )
    result_path.write_text(json.dumps(payload), encoding="utf-8")
    persisted, errors = validate_result_contract(result_path, "example")
    assert not errors
    assert persisted["status"] == "passed"


def test_high_risk_run_requires_server_side_confirmation():
    manager = RunManager()
    status, payload = manager.start_standalone(
        {
            "test_id": "firmware_update_stress_test",
            "values": {"firmwares": ["/tmp/fw.bin"]},
        }
    )
    assert status == 400
    assert payload["errors"] == ["high-risk confirmation is required"]


def test_standalone_localhost_only_defaults_to_compatible_ros2_variables(
    tmp_path, monkeypatch
):
    captured = {}

    class DeferredThread:
        def __init__(self, *, target, args, daemon):
            captured["target"] = target
            captured["args"] = args
            captured["daemon"] = daemon

        def start(self):
            captured["started"] = True

    monkeypatch.setattr(run_manager, "CONFIG_PATH", tmp_path / "ui_config.json")
    monkeypatch.setattr(run_manager, "UI_RESULTS_ROOT", tmp_path / "ui_runs")
    monkeypatch.setattr(run_manager.threading, "Thread", DeferredThread)

    manager = RunManager()
    status, payload = manager.start_standalone(
        {
            "test_id": "image_receive_stats_test",
            "values": {
                "ros_version": "2",
                "ros_setup": "/opt/ros/humble/setup.bash",
                "image_topics": ["/camera/color/image_raw"],
            },
        }
    )

    assert status == 200
    assert captured["started"] is True
    script = captured["args"][1]
    assert "export ROS_LOCALHOST_ONLY=1" in script
    assert "export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST" in script
    environment = subprocess.check_output(
        ["bash", "-c", script.rsplit("exec ", 1)[0] + "env"],
        env={"PATH": os.environ["PATH"]}, text=True,
    ).splitlines()
    for key in ("FASTDDS_DEFAULT_PROFILES_FILE", "FASTRTPS_DEFAULT_PROFILES_FILE"):
        assert f"{key}={run_manager.LOCALHOST_SHM_PROFILE}" in environment
    request = json.loads(
        (tmp_path / "ui_runs" / payload["run_id"] / "ui_request.json").read_text(
            encoding="utf-8"
        )
    )
    assert request["request"]["ros_localhost_only"] is True
    assert "\n" not in request["command_lines"][0]
    subprocess.run(["bash", "-n", "-c", request["command_lines"][0]], check=True)


def test_run_manager_requires_valid_standalone_result(tmp_path):
    manager = RunManager()
    job = _TestJob(
        run_id="run-1",
        mode="standalone:example",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
        runner_type="standalone",
        test_id="example",
    )
    manager._run_job(job, "true")
    assert job.status == "failed"
    assert job.done_event.is_set()
    assert any("result.json is missing" in line for line in job.logs)


def test_run_manager_accepts_valid_standalone_result(tmp_path):
    payload = {key: None for key in REQUIRED_RESULT_KEYS}
    payload.update(
        {
            "schema_version": 1,
            "run_id": "script-run-1",
            "test_id": "example",
            "status": "passed",
            "request": {},
            "environment": {},
            "summary": {},
            "warnings": [],
            "details": {},
            "artifacts": [],
        }
    )
    (tmp_path / "result.json").write_text(json.dumps(payload), encoding="utf-8")
    manager = RunManager()
    job = _TestJob(
        run_id="run-1",
        mode="standalone:example",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
        runner_type="standalone",
        test_id="example",
    )
    manager._run_job(job, "true")
    assert job.status == "passed"
    assert job.exit_code == 0


@pytest.mark.parametrize("test_id", [
    "stream_toggle_stress_test", "export_load_stress_test", "firmware_update_stress_test",
    "launch_restart_stream_check", "preset_upgrade_stress_test", "launch_param_load_stress",
])
def test_stress_log_keeps_diagnostics_and_uses_visible_cursor(tmp_path, test_id):
    manifest = manifest_catalog(STANDALONE_ROOT)[test_id]
    assert any(field.get("name") == "run_count" for field in manifest["fields"])
    job = _TestJob(
        run_id="run-1", mode=f"standalone:{test_id}",
        run_root=tmp_path, command_lines=[], shell="bash",
        runner_type="standalone", test_id=test_id, standalone_rounds_supported=True,
    )
    metadata = ["[UI] run id: run-1", "[UI] results dir: /tmp/run-1",
                "[UI] shell: bash", "[UI] command: python3 test.py"]
    for line in metadata:
        job.add_log(line)
    assert job.snapshot()["log_offset"] == 0
    messages = [
        "results dir: /tmp/run-1",
        "launch command: ros2 launch orbbec_camera camera.launch.py log_level:=debug",
        "ROS2 middleware: rmw_fastrtps_cpp",
        "all-stream services: /camera/set_streams_enable",
    ]
    for message in messages:
        job.add_log(f"[2026-12-17 09:04:05] {message}")
    first = job.snapshot()
    assert first["logs"] == [f"[09:04:05] {line}" for line in messages]
    assert first["log_offset"] == 4
    job.add_log("[WARN] [123.456] [rcl]: unrelated warning")
    job.add_log("[2026-12-17 09:04:06] [FAIL] Test finished | Duration=1.2s")
    job.status, job.exit_code = "failed", 1
    job.add_log("[UI] finished with status=failed, exit_code=1")
    tail = job.snapshot(first["log_offset"])
    assert tail["logs"] == [
        "[WARN] [123.456] [rcl]: unrelated warning",
        "[09:04:06] [FAIL] Test finished | Duration=1.2s",
    ]
    assert tail["log_offset"] == 6
    raw = (tmp_path / "ui_stdout.log").read_text().splitlines()
    assert raw[:4] == metadata
    assert raw[4] == "[2026-12-17 09:04:05] results dir: /tmp/run-1"
    assert raw[-1] == "[UI] finished with status=failed, exit_code=1"


def test_stream_toggle_early_exit_keeps_ui_error_and_exit_code(tmp_path):
    job = _TestJob(
        run_id="run-1", mode="standalone:stream_toggle_stress_test",
        run_root=tmp_path, command_lines=[], shell="bash",
        runner_type="standalone", test_id="stream_toggle_stress_test", standalone_rounds_supported=True,
    )
    RunManager()._run_job(job, "echo '[UI] command: test.py'; exit 2")
    snapshot = job.snapshot()
    assert "test.py" in snapshot["command_lines"]
    assert any("result contract error" in line for line in snapshot["logs"])
    assert snapshot["logs"][-1] == "[UI] finished with status=failed, exit_code=2"


def test_other_standalone_logs_retain_headers_and_dates(tmp_path):
    job = _TestJob(
        run_id="other", mode="standalone:other", run_root=tmp_path,
        command_lines=[], shell="bash", runner_type="standalone", test_id="other",
    )
    lines = ["[UI] run id: other", "[2026-12-17 09:04:05] test started"]
    for line in lines:
        job.add_log(line)
    assert job.snapshot()["logs"] == lines


def test_log_snapshot_cursor_survives_rolling_buffer(tmp_path):
    job = _TestJob(
        run_id="long-run",
        mode="performance",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
    )

    for index in range(2000):
        job.add_log(f"log-{index}")
    at_buffer_limit = job.snapshot(log_offset=1999)
    assert at_buffer_limit["log_offset"] == 2000
    assert at_buffer_limit["logs"] == ["log-1999"]

    for index in range(2000, 2100):
        job.add_log(f"log-{index}")
    after_rollover = job.snapshot(log_offset=at_buffer_limit["log_offset"])
    assert after_rollover["log_offset"] == 2100
    assert after_rollover["logs"] == [f"log-{index}" for index in range(2000, 2100)]

    stale_client = job.snapshot(log_offset=0)
    assert stale_client["log_offset"] == 2100
    assert len(stale_client["logs"]) == 2000
    assert stale_client["logs"][0] == "log-100"
    assert stale_client["logs"][-1] == "log-2099"


def test_ui_keeps_only_latest_one_hundred_log_lines():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert "const MAX_VISIBLE_LOG_LINES = 100;" in script
    assert "visibleLines.slice(-(MAX_VISIBLE_LOG_LINES + 1))" in script
    assert "if (state.statusPollPending) return;" in script


class _FakeProcess:
    def __init__(self, pid=1234):
        self.pid = pid
        self.signals = []

    def poll(self):
        return None

    def send_signal(self, value):
        self.signals.append(value)


class _ImmediateEvent:
    def __init__(self, result=False):
        self.result = result
        self.waits = []

    def wait(self, timeout=None):
        self.waits.append(timeout)
        return self.result

    def set(self):
        self.result = True


def test_stop_requested_during_start_is_delivered_after_process_is_created(tmp_path):
    manager = RunManager()
    job = _TestJob(
        run_id="run-starting",
        mode="functional",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
    )
    manager._current = job

    snapshot = manager.stop()
    assert snapshot["status"] == "stopping"
    assert job.stop_requested is True
    assert job.stop_signal_sent is False

    process = _FakeProcess()
    job.process = process
    manager._send_requested_stop(job)
    assert job.stop_signal_sent is True


def test_safe_point_stop_signals_only_the_script_process(tmp_path, monkeypatch):
    manager = RunManager()
    process = _FakeProcess()
    job = _TestJob(
        run_id="safe-run",
        mode="standalone:upgrade",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
        process=process,
        status="running",
        stop_policy="safe-point",
    )
    manager._current = job
    group_signals = []
    monkeypatch.setattr(os, "killpg", lambda pid, sig: group_signals.append((pid, sig)))

    manager.stop()

    assert process.signals == [signal.SIGINT]
    assert group_signals == []


def test_shutdown_escalates_an_unresponsive_immediate_process_group(tmp_path, monkeypatch):
    manager = RunManager()
    process = _FakeProcess()
    event = _ImmediateEvent(result=False)
    job = _TestJob(
        run_id="hung-run",
        mode="functional",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
        process=process,
        status="running",
        done_event=event,
    )
    manager._current = job
    signals = []
    monkeypatch.setattr(os, "getpgid", lambda pid: pid)
    monkeypatch.setattr(os, "killpg", lambda pid, sig: signals.append((pid, sig)))

    assert manager.shutdown(timeout=0) is False
    assert [item[1] for item in signals] == [
        signal.SIGINT,
        signal.SIGTERM,
        signal.SIGKILL,
    ]


def test_standalone_snapshot_reports_initial_and_current_round(tmp_path):
    job = _TestJob(
        run_id="run-1",
        mode="standalone:example",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
        runner_type="standalone",
        test_id="example",
        standalone_rounds_supported=True,
        standalone_round_total=10,
    )

    initial = job.snapshot()
    assert initial["standalone"]["progress"] == {
        "supported": True,
        "current": 0,
        "total": 10,
        "successes": 0,
        "failures": 0,
    }

    events = [
        {"event": "phase", "phase": "starting"},
        {"event": "progress", "current": 3, "total": 10, "phase": "running"},
        {"event": "log", "message": "round still running"},
    ]
    (tmp_path / "events.jsonl").write_text(
        "\n".join(json.dumps(event) for event in events) + "\n",
        encoding="utf-8",
    )

    current = job.snapshot()
    assert current["standalone"]["progress"] == {
        "supported": True,
        "current": 3,
        "total": 10,
        "successes": 0,
        "failures": 0,
    }
    assert set(current["performance"]) == {"elapsed_seconds"}
    assert current["restart"] == {"available": False}


def test_standalone_snapshot_marks_rounds_not_applicable(tmp_path):
    job = _TestJob(
        run_id="run-1",
        mode="standalone:image_receive_stats_test",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
        runner_type="standalone",
        test_id="image_receive_stats_test",
    )

    snapshot = job.snapshot()
    assert snapshot["standalone"]["progress"] == {
        "supported": False,
        "current": None,
        "total": None,
        "successes": 0,
        "failures": 0,
    }


def test_standalone_progress_counts_completed_and_failed_rounds_from_result():
    progress = _build_standalone_progress(
        [
            {
                "event": "progress",
                "current": 2,
                "total": 2,
                "cycle": 3,
                "stream_index": 2,
                "stream_total": 2,
                "phase": "completed-cycle",
            }
        ],
        supported=True,
        requested_total=10,
        result={
            "status": "failed",
            "details": {
                "cycles": [
                    {"cycle": 1, "status": "passed"},
                    {"cycle": 2, "status": "failed"},
                    {"cycle": 3, "status": "passed"},
                ]
            },
        },
    )

    assert progress == {
        "supported": True,
        "current": 3,
        "total": 10,
        "successes": 2,
        "failures": 1,
    }


def test_standalone_progress_counts_failure_events_while_running():
    progress = _build_standalone_progress(
        [
            {"event": "progress", "current": 1, "total": 3, "phase": "completed-cycle"},
            {"event": "failure", "status": "failed"},
        ],
        supported=True,
        requested_total=3,
    )

    assert progress["successes"] == 1
    assert progress["failures"] == 1


def test_standalone_snapshot_accumulates_event_counts_incrementally(tmp_path):
    job = _TestJob(
        run_id="run-1",
        mode="standalone:example",
        run_root=tmp_path,
        command_lines=[],
        shell="bash",
        runner_type="standalone",
        test_id="example",
        standalone_rounds_supported=True,
        standalone_round_total=3000,
    )
    events_path = tmp_path / "events.jsonl"
    events_path.write_text(
        json.dumps(
            {
                "event": "progress",
                "current": 1001,
                "total": 3000,
                "phase": "completed-cycle",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    first = job.snapshot()["standalone"]["progress"]
    with events_path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"event": "failure", "status": "failed"}) + "\n")
    second = job.snapshot()["standalone"]["progress"]

    assert first["successes"] == 1
    assert first["failures"] == 0
    assert second["successes"] == 1
    assert second["failures"] == 1


def test_standalone_monitor_template_contains_only_compact_metrics():
    template = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "templates"
        / "index.html"
    ).read_text(encoding="utf-8")

    assert 'id="standaloneElapsed"' in template
    assert 'id="standaloneRound"' in template
    assert 'id="standaloneSuccesses"' in template
    assert 'id="standaloneFailures"' in template
    assert 'id="standaloneEventList"' not in template
    assert 'id="standaloneProgressStatus"' not in template


def test_framework_launch_argument_help_and_standalone_multi_camera_warning():
    template = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "templates"
        / "index.html"
    ).read_text(encoding="utf-8")
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    warning = "页面设置的日志级别和 Launch 参数不会生效，请直接在 Launch 文件中配置。"
    assert warning not in template
    assert '<p class="risk-banner" id="singleCameraLaunchArgsNote">' in template
    assert 'aria-describedby="singleCameraLaunchArgsNote"' in template
    assert warning in script
    assert "groups.advanced.fields.prepend(multiCameraLaunchWarning)" in script


@pytest.mark.parametrize(("saved_launch", "expected_launch"), [
    ("gemini_330_series_sdk_json.launch.py", "gemini_330_series_sdk_json.launch"),
    ("gemini_330_series.launch.py", "gemini_330_series_sdk_json.launch"),
    ("/opt/driver/custom_json.launch.py", "/opt/driver/custom_json.launch"),
])
def test_standalone_ros1_defaults_switch_setup_driver_and_launch(monkeypatch, saved_launch, expected_launch):
    monkeypatch.setattr(
        ui_server,
        "setup_defaults",
        lambda: {
            "2": {
                "ros_setup": "/opt/ros/humble/setup.bash",
                "driver_setup": "/driver/ros2/install/setup.bash",
            },
            "1": {
                "ros_setup": "/opt/ros/one/setup.bash",
                "driver_setup": "/driver/ros1/devel/setup.bash",
            },
        },
    )
    monkeypatch.setattr(
        ui_server,
        "load_config",
        lambda: {
            "standalone_configs": {
                "export_load_stress_test": {
                    "ros_version": "1",
                    "ros_setup": "/opt/ros/humble/setup.bash",
                    "driver_setup": "",
                    "launch_file": saved_launch,
                }
            }
        },
    )

    payload = ui_server.list_standalone_tests()
    test = next(
        item
        for item in payload["tests"]
        if item["id"] == "export_load_stress_test"
    )

    assert test["values"]["ros_setup"] == "/opt/ros/one/setup.bash"
    assert test["values"]["driver_setup"] == "/driver/ros1/devel/setup.bash"
    assert test["title"] == "SDK参数导入导出压测"
    assert test["values"]["launch_file"] == expected_launch


def test_sdk_parameter_stress_launch_requires_json_in_the_filename(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["export_load_stress_test"]
    for ros_version, extension in (("1", ".launch"), ("2", ".launch.py")):
        args, _ = build_command(manifest, {"ros_version": ros_version, "launch_file": "", "run_count": "1"}, tmp_path)
        assert args[args.index("--launch-file") + 1] == f"gemini_330_series_sdk_json{extension}"

    with pytest.raises(ValueError, match="文件名必须包含 json"):
        build_command(manifest, {"launch_file": "/opt/json/camera.launch.py", "run_count": "1"}, tmp_path)


def test_standalone_ros_change_handler_updates_version_dependent_fields():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert "function updateStandaloneRosVersion(rosVersion)" in script
    assert "updateStandaloneRosVersion(control.value)" in script
    assert "launchFileForRosVersion(launchFile.value, rosVersion)" in script
    assert "launchFileForRosVersion(launchFile.placeholder, rosVersion)" in script
    assert "field.defaults_by_ros_version" in script
    assert "versionDefaults[rosVersion]" in script


def test_localhost_controls_use_compact_switch_styling():
    template = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "templates"
        / "index.html"
    ).read_text(encoding="utf-8")
    stylesheet = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "style.css"
    ).read_text(encoding="utf-8")

    assert template.count('class="checkbox-field localhost-toggle"') == 2
    assert template.count('class="localhost-switch-track"') == 2
    assert template.count('role="switch"') == 2
    assert ".localhost-toggle" in stylesheet
    assert ".localhost-switch input:checked + .localhost-switch-track" in stylesheet
    assert ".standalone-group-fields .field-label small" in stylesheet


def test_camera_editor_separates_usb_and_network_fields():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert 'usb: ["name", "serial-number", "usb-port"]' in script
    assert 'network: ["name", "device-ip", "device-port"]' in script
    assert 'const DEFAULT_NETWORK_DEVICE_PORT = "8090"' in script
    assert 'kind === "network" && name === "device-port"' in script
    assert 'if (field.config_file_required) cameraFields.push("config-file-path")' in script
    assert 'rowHeader.className = "camera-row-header"' in script
    assert 'headingTitle.textContent = kind === "usb" ? "USB 相机" : "网络相机"' in script
    assert '["", "＋ 添加相机"]' in script
    assert '["usb", "USB 相机"]' in script
    assert '["network", "网络相机"]' in script
    assert "rowHeader.append(heading, remove)" in script
    assert "groupHeading.insertBefore(cameraActions, group.status)" in script


def test_launch_restart_camera_editor_enforces_single_camera_with_multi_launch_hint():
    manifest = manifest_catalog(STANDALONE_ROOT)["launch_restart_stream_check"]
    cameras = next(
        field for field in manifest["fields"] if field["name"] == "cameras"
    )
    assert cameras["max_items"] == 1
    assert cameras["note"] == (
        "仅支持添加一台相机；多相机压测请配置并选择多相机启动 Launch 文件。"
    )

    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")
    assert 'header.classList.toggle("is-hidden", reachedMaximum)' in script
    assert "addSelect.disabled = reachedMaximum" in script
    assert "addCameraRow(editor, kind, camera, field, syncCameraAddActions)" in script
    assert 'note.className = "field-note camera-limit-note"' in script


def test_standalone_ui_renders_grouped_sections_and_completion_statuses():
    template = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "templates"
        / "index.html"
    ).read_text(encoding="utf-8")
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert 'id="standaloneFieldGroups"' in template
    for group in ("environment", "configuration", "cameras", "limits", "advanced"):
        assert f'id: "{group}"' in script
    assert "function createStandaloneGroup(definition)" in script
    assert "function updateStandaloneGroupStatuses(errors)" in script
    assert 'status.textContent = complete ? "已完成"' in script
    assert "满足任一条件即结束；留空表示不限制。" in script


def test_standalone_ui_prefers_failed_cycle_over_retry_warning():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert "function resultFailureMessage(result = {})" in script
    assert "function resultFailureDetails(result = {})" in script
    assert '"attempts"' in script
    assert "formatResultFailureDetails(failureDetails)" in script
    assert 'cycle.status === "failed"' in script
    assert "failedCycle.error" in script
    assert "warning.outcome_message || warning.message" in script
    assert 'failed_cycles: "失败轮次"' in script
    assert 'recovery_successes: "恢复成功"' in script
    assert 'recovery_failures: "恢复失败"' in script


def test_standalone_completion_card_normalizes_outcome_counters():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert "function standaloneResultHighlights(" in script
    assert 'successful_restarts", "passed_runs", "passed_tests", "passed_cycles"' in script
    assert '"failed_restarts", "failed_runs", "failed_tests", "failed_cycles"' in script
    assert '"completed_runs", "completed_tests", "completed_cycles", "launch_attempts"' in script
    assert '["成功次数", successes]' in script
    assert '["失败次数", failures]' in script
    assert '["完成次数", completed]' in script
    assert (
        "const completed = (Number(successes) || 0) + (Number(failures) || 0);"
        in script
    )
    assert '["警告次数", warningCount]' in script
    assert 'if (!progress.supported)' in script


def test_standalone_paths_use_full_width_and_bilingual_labels():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")
    stylesheet = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "style.css"
    ).read_text(encoding="utf-8")

    assert 'wrapper.classList.add("standalone-path-field", "grid-span-2")' in script
    assert "function createFieldLabel(primaryText, secondaryText" in script
    assert ".standalone-path-field" in stylesheet
    assert ".path-input" in stylesheet


def test_multi_value_fields_show_at_least_two_examples():
    for manifest in load_manifests(STANDALONE_ROOT):
        for field in manifest["fields"]:
            if field["type"] != "list":
                continue
            examples = [
                line.strip()
                for line in str(field.get("placeholder") or "").splitlines()
                if line.strip()
            ]
            assert len(examples) >= 2, (manifest["id"], field["name"])

    template = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "templates"
        / "index.html"
    ).read_text(encoding="utf-8")
    assert 'placeholder="enable_point_cloud=true&#10;ordered_pc=true"' in template
    assert 'placeholder="/{camera}/color/image_raw&#10;/{camera}/depth/image_raw"' in template


def test_camera_launch_stress_manifests_enable_diagnostics_by_default():
    manifests = manifest_catalog(STANDALONE_ROOT)
    for test_id in (
        "launch_restart_stream_check",
        "launch_param_load_stress",
        "export_load_stress_test",
        "preset_upgrade_stress_test",
    ):
        launch_args = next(
            field
            for field in manifests[test_id]["fields"]
            if field["name"] == "launch_args"
        )
        assert launch_args["default"] == [
            "enable_heartbeat=true",
            "enable_firmware_log=true",
        ]


def test_dynamic_fields_use_direct_placeholders_without_example_prefix():
    script = (
        PACKAGE_ROOT
        / "orbbec_camera_auto_test_ui"
        / "static"
        / "app.js"
    ).read_text(encoding="utf-8")

    assert 'control.placeholder = field.placeholder || "示例值 1\\n示例值 2"' in script
    assert '"serial-number": "CV2R1610002F"' in script
    assert '"device-ip": "192.168.1.10"' in script
    assert "例如：" not in script


def test_package_progress_prevents_duplicate_work_and_reports_failure(monkeypatch):
    run_id = "progress-test"
    monkeypatch.setattr(ui_server, "PACKAGE_PROGRESS", {})

    def package(_run_id):
        assert ui_server.get_package_progress(run_id)["status"] == "preparing"
        duplicate, status = ui_server.package_run_results(run_id)
        assert status == 409
        assert "already running" in duplicate["error"]
        assert duplicate["code"] == "packaging_in_progress"
        assert duplicate["progress"] == ui_server.get_package_progress(run_id)
        assert duplicate["progress"]["package_id"]
        return {"error": "disk full"}, 500

    monkeypatch.setattr(ui_server, "_package_run_results", package)
    assert ui_server.get_package_progress(run_id) == {"status": "idle"}
    _, status = ui_server.package_run_results(run_id)
    assert status == 500
    progress = ui_server.get_package_progress(run_id)
    assert progress["status"] == "failed"
    assert progress["error"] == "disk full"
    previous_id = progress["package_id"]
    ui_server.package_run_results(run_id)
    assert ui_server.get_package_progress(run_id)["package_id"] != previous_id


@pytest.mark.parametrize("test_id", [
    "export_load_stress_test", "firmware_update_stress_test", "launch_param_load_stress",
    "launch_restart_stream_check", "preset_upgrade_stress_test", "stream_toggle_stress_test",
])
def test_ui_packages_live_failure_snapshot_without_stopping_test(tmp_path, monkeypatch, test_id):
    run_id = "live-failure"
    run_dir = tmp_path / run_id
    run_dir.mkdir()
    (run_dir / "ui_status.json").write_text(json.dumps({
        "runner_type": "standalone", "test_id": test_id, "status": "running",
    }))
    (run_dir / "events.jsonl").write_text(
        '{"current": 1, "test_index": 1, "phase": "failed-cycle"}\n'
        '{"current": 2, "test_index": 2, "phase": "completed-cycle"}\n'
        '{"current": 3, "test_index": 3, "phase": "updating"}\n'
    )
    monkeypatch.setattr(ui_server, "UI_RESULTS_ROOT", tmp_path)
    monkeypatch.setattr(ui_server.MANAGER, "is_active_run", lambda _: True)
    monkeypatch.setattr(ui_server, "_open_directory", lambda _: True)
    payload, status = ui_server.package_run_results(run_id)
    assert status == 200
    assert payload["snapshot"] is True
    assert Path(payload["archive"]).is_file()
    assert payload["archive"].endswith("_snapshot.tar.gz")
    assert ui_server.MANAGER.is_active_run(run_id)
    assert not (run_dir / "result.json").exists()


def test_launch_file_is_required_before_building_stress_command(tmp_path):
    import pytest

    for test_id in ("launch_restart_stream_check", "stream_toggle_stress_test"):
        manifest = manifest_catalog(STANDALONE_ROOT)[test_id]
        for ros_version, launch_file in (("1", "camera.launch"), ("2", "camera.launch.py")):
            for blank in ("", "   "):
                with pytest.raises(ValueError, match="Launch 文件 is required"):
                    build_command(manifest, {"ros_version": ros_version, "run_count": "1",
                                             "launch_file": blank}, tmp_path)
            args, _ = build_command(manifest, {"ros_version": ros_version, "run_count": "1",
                                              "launch_file": launch_file}, tmp_path)
            assert args[args.index("--launch-file") + 1] == launch_file


def test_run_history_uses_live_status_before_final_status_file_exists(tmp_path, monkeypatch):
    run_id = "live-launch-restart"
    root = tmp_path / run_id
    root.mkdir()
    (root / "ui_request.json").write_text(json.dumps({
        "runner_type": "standalone", "test_id": "launch_restart_stream_check",
        "mode": "standalone:launch_restart_stream_check",
    }))
    manager = RunManager()
    job = _TestJob(
        run_id=run_id, mode="standalone:launch_restart_stream_check", run_root=root,
        command_lines=[], shell="bash", runner_type="standalone",
        test_id="launch_restart_stream_check",
    )
    manager._current = job
    monkeypatch.setattr(ui_server, "MANAGER", manager)
    monkeypatch.setattr(ui_server, "UI_RESULTS_ROOT", tmp_path)
    for status in ("starting", "running", "stopping", "failed"):
        job.status = status
        run = ui_server.list_runs()["runs"][0]
        assert run["status"] == status
        assert run["started_at"] == job.started_at
        assert run["package_supported"] is True
    assert not (root / "ui_status.json").exists()

    # Even a stale on-disk status must not hide the live state.
    (root / "ui_status.json").write_text(json.dumps({"status": "unknown"}))
    job.status = "running"
    assert ui_server.list_runs()["runs"][0]["status"] == "running"
    (root / "events.jsonl").write_text(
        '{"current": 1, "phase": "failed-cycle"}\n'
        '{"current": 2, "phase": "completed-cycle"}\n'
        '{"current": 3, "phase": "launching"}\n'
    )
    monkeypatch.setattr(ui_server, "_open_directory", lambda _: True)
    payload, status = ui_server.package_run_results(run_id)
    assert status == 200
    assert payload["snapshot"] is True
    assert Path(payload["archive"]).is_file()
    assert job.status == "running"


def test_run_history_exposes_existing_package_task_for_page_reload(tmp_path, monkeypatch):
    (tmp_path / "run").mkdir()
    progress = {"status": "running", "package_id": "task-1", "processed_bytes": 50, "total_bytes": 100}
    monkeypatch.setattr(ui_server, "UI_RESULTS_ROOT", tmp_path)
    monkeypatch.setattr(ui_server, "PACKAGE_PROGRESS", {"run": progress})
    assert ui_server.list_runs()["runs"][0]["package_progress"] == progress


def test_imu_first_flag_only_for_ros2(tmp_path):
    manifest = manifest_catalog(STANDALONE_ROOT)["stream_toggle_stress_test"]
    for version, enabled, expected in (("2", True, 1), ("2", False, 0), ("1", True, 0)):
        command, _ = build_command(manifest, {
            "ros_version": version, "launch_file": "camera.launch", "run_count": "1",
            "imu_first": enabled,
        }, tmp_path)
        assert command.count("--imu-first") == expected
