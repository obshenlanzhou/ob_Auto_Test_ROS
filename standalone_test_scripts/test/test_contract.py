from __future__ import annotations

import ast
import importlib.util
import io
import json
import re
import shlex
import subprocess
import sys
import threading
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = {
    "export_load": ROOT
    / "export_load_stress_test"
    / "export_load_stress_test.py",
    "firmware_update": ROOT
    / "firmware_update_stress_test"
    / "firmware_update_stress_test.py",
    "image_receive_stats": ROOT
    / "image_receive_stats_test"
    / "image_topic_receive_stats.py",
    "launch_param_load": ROOT
    / "launch_param_load_stress"
    / "launch_param_load_stress.py",
    "launch_restart": ROOT
    / "launch_restart_stream_check"
    / "launch_restart_stream_check.py",
    "preset_upgrade": ROOT
    / "preset_upgrade_stress_test"
    / "preset_upgrade_stress_test.py",
    "stream_toggle": ROOT
    / "stream_toggle_stress_test"
    / "stream_toggle_stress_test.py",
}
PROTOCOLS = [script.parent / "_test_protocol.py" for script in SCRIPTS.values()]
RESULT_KEYS = {
    "schema_version",
    "run_id",
    "test_id",
    "status",
    "started_at",
    "ended_at",
    "duration_seconds",
    "invocation",
    "request",
    "environment",
    "summary",
    "warnings",
    "details",
    "artifacts",
    "error",
}
REMOVED_OPTIONS = {
    "--camera-name",
    "--test-count",
    "--repeat",
    "--save-images-count",
    "--topics",
    "--output_dir",
    "--warning_interval_sec",
    "--warmup_sec",
    "--queue_size",
    "--buff_size",
    "--save_csv",
    "--disable_csv",
    "--jpg-quality",
}
LIMITED_STRESS_SCRIPTS = {
    "export_load": [],
    "firmware_update": [],
    "launch_param_load": [
        "--launch-file",
        "test.launch.py",
        "--camera",
        "name=camera,config-file-path=/tmp/camera.yaml",
    ],
    "launch_restart": [],
    "preset_upgrade": [],
    "stream_toggle": ["--launch-file", "test.launch.py"],
}
IMAGE_CAPTURE_SCRIPTS = {
    name: args
    for name, args in LIMITED_STRESS_SCRIPTS.items()
    if name != "firmware_update"
}


def load_protocol(path: Path):
    module_name = f"test_protocol_{path.parent.name}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_script(path: Path):
    module_name = f"standalone_script_{path.parent.name}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    return module


def script_help(script: Path) -> str:
    completed = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=str(script.parent),
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout


def evaluate_script(script: Path, expression: str):
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import json; import {script.stem} as module; "
            f"print(json.dumps({expression}))",
        ],
        cwd=str(script.parent),
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("script_name", LIMITED_STRESS_SCRIPTS)
def test_stress_scripts_require_duration_or_run_count(script_name):
    script = SCRIPTS[script_name]
    completed = subprocess.run(
        [sys.executable, str(script), *LIMITED_STRESS_SCRIPTS[script_name]],
        cwd=str(script.parent),
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )

    assert completed.returncode != 0
    assert "at least one of --duration or --run-count is required" in completed.stderr


@pytest.mark.parametrize("script_name", LIMITED_STRESS_SCRIPTS)
def test_stress_script_limit_arguments_accept_either_or_both(script_name):
    module = load_script(SCRIPTS[script_name])
    base = LIMITED_STRESS_SCRIPTS[script_name]

    duration_only = module.parse_args([*base, "--duration", "15m"])
    count_only = module.parse_args([*base, "--run-count", "10"])
    both = module.parse_args(
        [*base, "--duration", "1h", "--run-count", "20"]
    )

    assert duration_only.duration == "15m"
    assert duration_only.run_count is None
    assert count_only.duration == ""
    assert count_only.run_count == 10
    assert both.duration == "1h"
    assert both.run_count == 20


@pytest.mark.parametrize("script_name", LIMITED_STRESS_SCRIPTS)
def test_stress_scripts_stop_on_failure_by_default_and_can_opt_in_to_continue(
    script_name,
):
    module = load_script(SCRIPTS[script_name])
    base = [*LIMITED_STRESS_SCRIPTS[script_name], "--run-count", "2"]

    defaults = module.parse_args(base)
    enabled = module.parse_args([*base, "--continue-on-failure"])

    assert defaults.continue_on_failure is False
    assert enabled.continue_on_failure is True


@pytest.mark.parametrize("script_name", LIMITED_STRESS_SCRIPTS)
def test_stress_ui_manifests_expose_continue_on_failure_disabled_by_default(
    script_name,
):
    script = SCRIPTS[script_name]
    manifest = json.loads((script.parent / "ui_manifest.json").read_text(encoding="utf-8"))
    fields = {field["name"]: field for field in manifest["fields"]}

    assert fields["continue_on_failure"]["option"] == "--continue-on-failure"
    assert fields["continue_on_failure"]["type"] == "flag"
    assert fields["continue_on_failure"]["default"] is False


@pytest.mark.parametrize("script_name", IMAGE_CAPTURE_SCRIPTS)
def test_image_capture_scripts_expose_skip_frames_configuration(script_name):
    module = load_script(SCRIPTS[script_name])
    base = [*IMAGE_CAPTURE_SCRIPTS[script_name], "--run-count", "1"]

    defaults = module.parse_args(base)
    configured = module.parse_args([*base, "--skip-image-frames", "7"])

    assert defaults.skip_image_frames == 0
    assert configured.skip_image_frames == 7


@pytest.mark.parametrize("script_name", IMAGE_CAPTURE_SCRIPTS)
def test_image_capture_ui_manifests_expose_skip_frames_configuration(script_name):
    script = SCRIPTS[script_name]
    manifest = json.loads(
        (script.parent / "ui_manifest.json").read_text(encoding="utf-8")
    )
    field = {item["name"]: item for item in manifest["fields"]}[
        "skip_image_frames"
    ]

    assert field["option"] == "--skip-image-frames"
    assert field["type"] == "integer"
    assert int(field["default"]) == 0
    assert field["min"] == 0


def test_image_stats_stop_on_failure_by_default_and_can_opt_in_to_continue():
    module = load_script(SCRIPTS["image_receive_stats"])

    defaults = module.parse_args([], "ros2")
    enabled = module.parse_args(["--continue-on-failure"], "ros2")

    assert defaults.continue_on_failure is False
    assert enabled.continue_on_failure is True


@pytest.mark.parametrize(
    ("ros_version", "expected_suffix"),
    [
        ("ros1", "_image_receive_stats_v2.3.0"),
        ("ros2", "_image_receive_stats_ros2_v2.3.0"),
    ],
)
def test_image_stats_default_result_directory_includes_tool_version(
    ros_version, expected_suffix
):
    module = load_script(SCRIPTS["image_receive_stats"])

    output_dir = Path(module.default_output_dir(ros_version))

    assert re.fullmatch(r"\d{8}_\d{6}" + re.escape(expected_suffix), output_dir.name)


def test_all_ui_manifests_expose_continue_on_failure_disabled_by_default():
    for script in SCRIPTS.values():
        manifest = json.loads(
            (script.parent / "ui_manifest.json").read_text(encoding="utf-8")
        )
        fields = {field["name"]: field for field in manifest["fields"]}
        field = fields["continue_on_failure"]

        assert field["option"] == "--continue-on-failure"
        assert field["type"] == "flag"
        assert field["default"] is False


def test_protocol_copies_are_identical():
    expected = PROTOCOLS[0].read_bytes()
    assert all(path.read_bytes() == expected for path in PROTOCOLS)


def test_terminal_log_tees_stdout_and_stderr(tmp_path, monkeypatch):
    protocol = load_protocol(PROTOCOLS[0])
    captured_stdout = io.StringIO()
    captured_stderr = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured_stdout)
    monkeypatch.setattr(sys, "stderr", captured_stderr)

    log_path = protocol.install_terminal_log(tmp_path / "terminal.log")
    try:
        print("stdout message")
        print("stderr message", file=sys.stderr)
    finally:
        protocol.close_terminal_log()

    assert captured_stdout.getvalue() == "stdout message\n"
    assert captured_stderr.getvalue() == "stderr message\n"
    assert log_path.read_text(encoding="utf-8") == (
        "stdout message\nstderr message\n"
    )
    assert {item["path"] for item in protocol.artifact_list(tmp_path)} == {
        "terminal.log"
    }


def test_camera_spec_allows_each_field_independently_and_together():
    protocol = load_protocol(PROTOCOLS[0])
    field_values = {
        "name": "camera_01",
        "serial-number": "SN001",
        "usb-port": "2-1",
        "device-ip": "192.168.1.10",
        "device-port": "8090",
        "config-file-path": "/tmp/camera.yaml",
    }

    for public_name, value in field_values.items():
        camera = protocol.parse_camera(f"{public_name}={value}")
        internal_name = protocol.CAMERA_FIELDS[public_name]
        assert camera[internal_name] == value

    combined = protocol.parse_camera(
        ",".join(f"{name}={value}" for name, value in field_values.items())
    )
    assert combined == {
        protocol.CAMERA_FIELDS[name]: value
        for name, value in field_values.items()
    }


def test_camera_spec_rejects_unknown_or_positional_fields():
    protocol = load_protocol(PROTOCOLS[0])
    for value in ("camera_01", "unknown=value", ""):
        try:
            protocol.parse_camera(value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"invalid camera specification accepted: {value!r}")


def test_result_envelope_and_atomic_artifacts(tmp_path):
    protocol = load_protocol(PROTOCOLS[0])
    events = protocol.EventWriter(tmp_path / "events.jsonl")
    events.emit("run_started", "started", run_index=1)
    payload = protocol.contract_result(
        test_id="example",
        run_id="run-1",
        started_at="2026-01-01T00:00:00",
        ended_at="2026-01-01T00:00:02",
        request={"run_count": 1},
        details={"status": "passed", "elapsed_seconds": 2.0},
        summary={"runs_passed": 1},
    )
    protocol.atomic_write_json(tmp_path / "result.json", payload)

    persisted = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert set(persisted) == RESULT_KEYS
    assert persisted["status"] == "passed"
    assert persisted["duration_seconds"] == 2.0
    assert persisted["invocation"]["argv"] == [sys.executable, *sys.argv]
    assert shlex.split(persisted["invocation"]["command"]) == persisted["invocation"][
        "argv"
    ]
    assert persisted["invocation"]["cwd"] == str(Path.cwd())
    assert persisted["environment"]["host"]["os"]
    assert event["event"] == "run_started"
    assert event["run_index"] == 1
    assert not (tmp_path / ".result.json.tmp").exists()

    artifacts = protocol.artifact_list(tmp_path)
    assert {item["path"] for item in artifacts} == {"events.jsonl"}


def test_result_envelope_normalizes_unknown_status_to_failed():
    protocol = load_protocol(PROTOCOLS[0])
    payload = protocol.contract_result(
        test_id="example",
        run_id="run-1",
        started_at="start",
        ended_at="end",
        request={},
        details={"status": "unknown"},
    )
    assert payload["status"] == "failed"


def test_environment_contains_host_ros_and_driver_details(tmp_path, monkeypatch):
    protocol = load_protocol(PROTOCOLS[0])
    prefix = tmp_path / "driver"
    package_file = prefix / "share" / "orbbec_camera" / "package.xml"
    package_file.parent.mkdir(parents=True)
    package_file.write_text(
        "<package><name>orbbec_camera</name><version>2.9.3</version></package>",
        encoding="utf-8",
    )
    monkeypatch.setenv("AMENT_PREFIX_PATH", str(prefix))
    monkeypatch.setenv("ROS_DISTRO", "humble")
    monkeypatch.setenv("ROS_VERSION", "2")
    monkeypatch.setattr(
        protocol.subprocess,
        "run",
        lambda *args, **kwargs: protocol.subprocess.CompletedProcess(
            args[0],
            0,
            stdout=(
                "Name: Orbbec Gemini 305\n"
                "Serial: CV2R1610002F\n"
                "Firmware version: 1.0.85\n"
                "Connection: USB\n"
                "USB port: 2-1\n"
            ),
        ),
    )

    environment = protocol.collect_test_environment(
        {"ros_version": "2", "ros_setup": "/opt/ros/humble/setup.bash"}
    )
    host = environment["host"]
    assert host["os"]
    assert host["kernel"]
    assert host["architecture"]
    assert host["logical_cpus"] > 0
    assert host["total_memory_gb"] > 0
    assert host["ros_distro"] == "humble"
    assert host["ros_version"] == "2"
    assert host["camera_driver_version"] == "2.9.3"
    assert environment["cameras"] == [
        {
            "camera_model": "Orbbec Gemini 305",
            "serial_number": "CV2R1610002F",
            "firmware_version": "1.0.85",
            "connection": "USB",
            "usb_port": "2-1",
        }
    ]

    markdown = "\n".join(protocol.test_environment_markdown(environment))
    assert "## Test Environment" in markdown
    assert "Camera driver version: `2.9.3`" in markdown
    assert "Orbbec Gemini 305" in markdown
    assert "1.0.85" in markdown


def test_all_summaries_include_test_environment_section():
    for script in SCRIPTS.values():
        source = script.read_text(encoding="utf-8")
        assert "test_environment_markdown" in source, script


def test_all_scripts_expose_kebab_case_common_options_without_ros_startup():
    for test_id, script in SCRIPTS.items():
        output = script_help(script)
        options = set(re.findall(r"(?<!\\w)--[a-zA-Z0-9_-]+", output))
        assert {"--ros-version", "--ros-setup", "--driver-setup", "--results-dir"} <= options
        assert "--continue-on-failure" in options
        assert not {option for option in options if "_" in option}, test_id
        assert not options.intersection(REMOVED_OPTIONS), test_id


def test_lifecycle_and_camera_options_match_script_capabilities():
    for test_id, script in SCRIPTS.items():
        output = script_help(script)
        assert "--duration" in output
        if test_id == "image_receive_stats":
            assert "--run-count" not in output
            assert "--camera" not in output
            assert "--image-topic" in output
        else:
            assert "--run-count" in output
            assert "--camera" in output


def test_invalid_cli_returns_argparse_exit_code():
    script = SCRIPTS["launch_restart"]
    completed = subprocess.run(
        [sys.executable, str(script), "--unknown-option"],
        cwd=str(script.parent),
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert completed.returncode == 2


def test_preset_launch_log_match_survives_recent_line_eviction(tmp_path):
    module = load_script(SCRIPTS["preset_upgrade"])
    expected = "Loaded device preset: Forklift"
    lines = [expected, *(f"DEBUG startup line {index}" for index in range(600))]
    log_file = tmp_path / "camera.launch.log"
    session = module.LaunchSession(
        camera_name="camera",
        command=[],
        work_dir=tmp_path,
        env={},
        log_file=log_file,
        emit=lambda _message: None,
    )

    session._lines.extend(lines)

    assert len(session._lines) == 300
    assert not any(expected in line for line in session._lines)
    assert not session.has_log_substring(expected)

    log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert session.has_log_substring(expected)


def test_camera_launch_stress_defaults_enable_heartbeat_and_firmware_log():
    expressions = {
        "launch_restart": (
            'module.merge_launch_arg_overrides(module.DEFAULT_STRESS_LAUNCH_ARGS, '
            '["enable_heartbeat=false"])'
        ),
        "launch_param_load": (
            'module.merge_launch_arg_overrides(module.DEFAULT_STRESS_LAUNCH_ARGS, '
            '["enable_heartbeat=false"])'
        ),
        "export_load": 'module.build_common_launch_args(["enable_heartbeat=false"])',
        "preset_upgrade": (
            'module.build_base_launch_args(type("Args", (), '
            '{"launch_arg": ["enable_heartbeat=false"]})())'
        ),
        "stream_toggle": (
            'module.merge_launch_arg_overrides(module.DEFAULT_STRESS_LAUNCH_ARGS, '
            '["enable_heartbeat=false"])'
        ),
    }
    for test_id, expression in expressions.items():
        launch_args = evaluate_script(SCRIPTS[test_id], expression)
        assert launch_args["enable_heartbeat"] == "false", test_id
        assert launch_args["enable_firmware_log"] == "true", test_id


def test_image_saving_uses_stream_directories_and_continuing_indices(tmp_path):
    topics_and_directories = {
        "/camera/color/image_raw": "color",
        "/camera/depth/image_raw": "depth",
        "/camera/depth/image_unaligned": "depth_unaligned",
        "/camera/depth/image_raw/compressedDepth": "depth_compressed_depth",
        "/camera/color/image_raw/compressed": "color_compressed",
        "/camera/color/image_rect_raw": "color_rect_raw",
        "/camera/depth_to_color/image_raw": "depth_to_color",
        "/camera/ir/image_raw": "ir",
        "/camera/left_ir/image_raw": "ir_left",
        "/camera/right_ir/image_raw": "ir_right",
        "/camera/left_color/image_raw": "color_left",
        "/camera/right_color/image_raw": "color_right",
    }
    for test_id in ("export_load", "preset_upgrade", "launch_param_load"):
        module = load_script(SCRIPTS[test_id])
        output_root = tmp_path / test_id / "images"
        for topic, directory in topics_and_directories.items():
            assert module.image_stream_name(topic) == directory

        existing = output_root / "camera_01" / "depth" / "image_0003.jpg"
        existing.parent.mkdir(parents=True)
        existing.write_bytes(b"existing")
        sequence = module.ImagePathSequence(output_root)
        first = sequence.next_path("/camera_01/depth/image_raw", "camera_01")
        second = sequence.next_path("/camera_01/depth/image_raw", "camera_01")
        color = sequence.next_path("/camera_01/color/image_raw", "camera_01")
        other_camera = sequence.next_path("/camera_02/depth/image_raw", "camera_02")

        assert first == output_root / "camera_01" / "depth" / "image_0004.png"
        assert second == output_root / "camera_01" / "depth" / "image_0005.png"
        assert color == output_root / "camera_01" / "color" / "image_0001.png"
        assert other_camera == output_root / "camera_02" / "depth" / "image_0001.png"
        compressed = sequence.next_path(
            "/camera_01/color/image_raw/compressed", "camera_01", ".jpg"
        )
        assert compressed == (
            output_root / "camera_01" / "color_compressed" / "image_0001.jpg"
        )
        unaligned = sequence.next_path(
            "/camera_01/depth/image_unaligned", "camera_01"
        )
        assert unaligned == (
            output_root / "camera_01" / "depth_unaligned" / "image_0001.png"
        )


def test_preset_image_callback_skips_frames_then_writes_in_background(
    monkeypatch, tmp_path
):
    module = load_script(SCRIPTS["preset_upgrade"])
    topic = "/camera/depth/image_raw"

    class Harness:
        def __init__(self):
            self.callback = None

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, _topic, callback, topic_kind=None):
            assert topic_kind == "raw"
            self.callback = callback
            return callback

        def destroy_subscription(self, _subscription):
            self.callback = None

    output_root = tmp_path / "images"
    existing = output_root / "camera" / "depth" / "image_0003.png"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"existing")
    paths = module.ImagePathSequence(output_root)
    harness = Harness()
    monitor = module.ImageCaptureMonitor(
        harness=harness,
        topics=[topic],
        topic_cameras={topic: "camera"},
        output_root=output_root,
        save_images_count=2,
        skip_frames=1,
        path_sequence=paths,
    )
    worker_started = module.threading.Event()
    release_worker = module.threading.Event()
    written_frames = []

    def blocking_write(_topic, message, target_path):
        written_frames.append(message.frame_index)
        worker_started.set()
        assert release_worker.wait(1.0)
        target_path.write_bytes(b"image")

    monkeypatch.setattr(monitor, "_write_image", blocking_write)
    for frame_index in (1, 2, 3, 4):
        message = type(
            "Image",
            (),
            {
                "frame_index": frame_index,
                "width": 1,
                "height": 1,
                "encoding": "16UC1",
                "data": b"\0\0",
            },
        )()
        harness.callback(message)

    assert not worker_started.is_set()
    assert monitor.buffer_ready()
    monitor.submit_first_frames()
    assert worker_started.wait(1.0)
    assert not monitor.complete()

    release_worker.set()
    deadline = module.time.monotonic() + 1.0
    while not monitor.complete() and module.time.monotonic() < deadline:
        monitor.wait_for_pending_save(0.1)
    assert monitor.complete()
    monitor.close()

    assert written_frames == [2, 3]
    assert monitor.snapshot()[0]["skipped_count"] == 1
    assert paths.next_path(topic, "camera").name == "image_0006.png"


@pytest.mark.parametrize(
    ("test_id", "writer_method"),
    [
        ("export_load", "_write_image"),
        ("launch_param_load", "_write_image"),
        ("launch_restart", "_write"),
    ],
)
def test_other_image_callbacks_skip_frames_then_write_in_background(
    monkeypatch, tmp_path, test_id, writer_method
):
    module = load_script(SCRIPTS[test_id])
    topic = "/camera/depth/image_raw"

    class Harness:
        def __init__(self):
            self.callback = None

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, _topic, callback, topic_kind=None):
            assert topic_kind == "raw"
            self.callback = callback
            return callback

        def create_subscription(self, _topic, callback, topic_kind=None):
            return self.create_image_subscription(
                _topic, callback, topic_kind=topic_kind
            )

        def destroy_subscription(self, _subscription):
            self.callback = None

    harness = Harness()
    output_root = tmp_path / test_id / "images"
    paths = module.ImagePathSequence(output_root)
    if test_id == "export_load":
        saver = module.ImageSaver(
            harness=harness,
            topics=[topic],
            topic_cameras={topic: "camera"},
            output_root=output_root,
            count_per_topic=2,
            skip_frames=1,
            path_sequence=paths,
        )
    elif test_id == "launch_param_load":
        saver = module.ImageCaptureMonitor(
            harness=harness,
            camera_name="camera",
            topics=[topic],
            output_root=output_root,
            save_images_count=2,
            skip_frames=1,
            path_sequence=paths,
        )
    else:
        saver = module.ImageSaver(
            harness=harness,
            topics=[topic],
            output_root=output_root,
            count=2,
            skip_frames=1,
            path_sequence=paths,
        )

    worker_started = module.threading.Event()
    release_worker = module.threading.Event()
    written_frames = []

    def blocking_write(_topic, message, target_path):
        written_frames.append(message.frame_index)
        worker_started.set()
        assert release_worker.wait(1.0)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(b"image")

    monkeypatch.setattr(saver, writer_method, blocking_write)
    try:
        for frame_index in (1, 2, 3, 4):
            harness.callback(SimpleNamespace(frame_index=frame_index))
        assert not worker_started.is_set()
        assert saver.buffer_ready()
        saver.submit_first_frames()
        assert worker_started.wait(1.0)
        if test_id == "launch_param_load":
            assert not saver.all_done()
        else:
            assert not saver.complete()

        release_worker.set()
        deadline = module.time.monotonic() + 1.0
        while module.time.monotonic() < deadline:
            if test_id == "launch_param_load":
                if saver.all_done():
                    break
            elif saver.complete():
                break
            saver.wait_for_pending_save(0.1)
        if test_id == "launch_param_load":
            assert saver.all_done()
        else:
            assert saver.complete()
        assert written_frames == [2, 3]
        state = saver.metadata if test_id == "export_load" else saver.state
        assert state[topic]["skipped_count"] == 1
    finally:
        release_worker.set()
        saver.close()


@pytest.mark.parametrize(
    "test_id",
    ["export_load", "launch_param_load", "launch_restart", "preset_upgrade"],
)
def test_restart_stress_image_monitors_reuse_subscriptions_across_cycles(
    tmp_path, test_id
):
    module = load_script(SCRIPTS[test_id])
    topic = "/camera/depth/image_raw"

    class Harness:
        ros_version = "1"

        def __init__(self):
            self.callback = None
            self.create_count = 0
            self.destroy_count = 0

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, _topic, callback, topic_kind=None):
            assert topic_kind == "raw"
            self.create_count += 1
            self.callback = callback
            return callback

        def create_subscription(self, topic_name, callback, topic_kind=None):
            return self.create_image_subscription(
                topic_name, callback, topic_kind=topic_kind
            )

        def destroy_subscription(self, _subscription):
            self.destroy_count += 1
            self.callback = None

    harness = Harness()
    common = {
        "harness": harness,
        "topics": [topic],
        "output_root": tmp_path / test_id,
        "active": False,
    }
    if test_id == "export_load":
        monitor = module.ImageSaver(
            **common,
            topic_cameras={topic: "camera"},
            count_per_topic=1,
        )
    elif test_id == "launch_param_load":
        monitor = module.ImageCaptureMonitor(
            **common,
            camera_name="camera",
            save_images_count=1,
        )
    elif test_id == "preset_upgrade":
        monitor = module.ImageCaptureMonitor(
            **common,
            topic_cameras={topic: "camera"},
            save_images_count=1,
        )
    else:
        monitor = module.ImageSaver(**common, count=1)

    try:
        for _ in range(2):
            monitor.begin_capture(skip_frames=0)
            harness.callback(
                SimpleNamespace(width=1, height=1, data=b"image", encoding="mono8")
            )
            state = monitor.metadata if test_id == "export_load" else monitor.state
            count_key = (
                "message_count" if test_id == "preset_upgrade" else "received_count"
            )
            assert state[topic][count_key] == 1
            monitor.end_capture()
        assert harness.create_count == 1
        assert harness.destroy_count == 0
    finally:
        monitor.close()

    assert harness.destroy_count == 1


@pytest.mark.parametrize(
    "test_id",
    ["export_load", "launch_param_load", "launch_restart", "preset_upgrade"],
)
def test_restart_stress_image_monitors_recreate_only_missing_subscription(
    tmp_path, test_id
):
    module = load_script(SCRIPTS[test_id])
    color_topic = "/camera/color/image_raw"
    depth_topic = "/camera/depth/image_raw"

    class Harness:
        ros_version = "1"

        def __init__(self):
            self.callbacks = {}
            self.create_count = 0
            self.destroy_count = 0

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, topic, callback, topic_kind=None):
            assert topic_kind == "raw"
            self.create_count += 1
            subscription = (topic, self.create_count)
            self.callbacks[topic] = (subscription, callback)
            return subscription

        def create_subscription(self, topic, callback, topic_kind=None):
            return self.create_image_subscription(
                topic, callback, topic_kind=topic_kind
            )

        def destroy_subscription(self, subscription):
            self.destroy_count += 1
            topic = subscription[0]
            if self.callbacks.get(topic, (None,))[0] == subscription:
                self.callbacks.pop(topic, None)

    harness = Harness()
    common = {
        "harness": harness,
        "topics": [color_topic, depth_topic],
        "output_root": tmp_path / test_id,
        "active": False,
    }
    if test_id == "export_load":
        monitor = module.ImageSaver(
            **common,
            topic_cameras={color_topic: "camera", depth_topic: "camera"},
            count_per_topic=1,
        )
    elif test_id == "launch_param_load":
        monitor = module.ImageCaptureMonitor(
            **common,
            camera_name="camera",
            save_images_count=1,
        )
    elif test_id == "preset_upgrade":
        monitor = module.ImageCaptureMonitor(
            **common,
            topic_cameras={color_topic: "camera", depth_topic: "camera"},
            save_images_count=1,
        )
    else:
        monitor = module.ImageSaver(**common, count=1)

    try:
        monitor.begin_capture(skip_frames=0)
        harness.callbacks[depth_topic][1](
            SimpleNamespace(width=1, height=1, data=b"depth", encoding="mono8")
        )
        candidates = monitor.image_recovery_candidates(
            elapsed=3.0,
            peer_wait_seconds=0.0,
            startup_grace_seconds=10.0,
            excluded_topics=[],
        )
        assert candidates == [color_topic]
        assert monitor.recreate_image_subscriptions(candidates) == [color_topic]
        harness.callbacks[color_topic][1](
            SimpleNamespace(width=1, height=1, data=b"color", encoding="mono8")
        )

        state = monitor.metadata if test_id == "export_load" else monitor.state
        first_key = "first_at" if test_id == "launch_param_load" else "first_message_at"
        assert state[color_topic][first_key] is not None
        assert state[depth_topic][first_key] is not None
        assert monitor.resubscribed_image_topics == [color_topic]
        assert harness.create_count == 3
        assert harness.destroy_count == 1
    finally:
        monitor.end_capture()
        monitor.close()

    assert harness.destroy_count == 3


@pytest.mark.parametrize("test_id", ["export_load", "launch_restart", "preset_upgrade"])
def test_restart_image_wait_recovers_after_subscription_recreation(tmp_path, test_id):
    module = load_script(SCRIPTS[test_id])
    color_topic = "/camera/color/image_raw"
    depth_topic = "/camera/depth/image_raw"

    class Harness:
        ros_version = "1"
        queue_size = 10

        def __init__(self):
            self.callbacks = {}
            self.create_counts = {color_topic: 0, depth_topic: 0}

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, topic, callback, topic_kind=None):
            assert topic_kind == "raw"
            self.create_counts[topic] += 1
            subscription = (topic, self.create_counts[topic])
            self.callbacks[topic] = (subscription, callback)
            return subscription

        def destroy_subscription(self, subscription):
            topic = subscription[0]
            if self.callbacks.get(topic, (None,))[0] == subscription:
                self.callbacks.pop(topic, None)

        def spin_once(self, _timeout):
            message = SimpleNamespace(
                width=1, height=1, data=b"image", encoding="mono8"
            )
            self.callbacks[depth_topic][1](message)
            if self.create_counts[color_topic] >= 2:
                self.callbacks[color_topic][1](message)

    class Session:
        def assert_running(self):
            return None

    harness = Harness()
    topics = [color_topic, depth_topic]
    topic_cameras = {color_topic: "camera", depth_topic: "camera"}
    if test_id == "export_load":
        monitor = module.ImageSaver(
            harness=harness,
            topics=topics,
            topic_cameras=topic_cameras,
            output_root=tmp_path,
            count_per_topic=0,
            active=False,
        )
        wait = lambda callback: module.wait_for_stable_streams(
            sessions=[Session()],
            harness=harness,
            topics=topics,
            stable_seconds=0,
            timeout=1,
            max_gap_seconds=1,
            emit=lambda _message: None,
            monitor=monitor,
            recovery_peer_wait_seconds=0,
            recovery_startup_grace_seconds=10,
            on_resubscribe=callback,
        )
    elif test_id == "launch_restart":
        monitor = module.ImageSaver(
            harness=harness,
            topics=topics,
            output_root=tmp_path,
            count=0,
            active=False,
        )
        wait = lambda callback: module.wait_for_stable_streams(
            session=Session(),
            harness=harness,
            topics=topics,
            stable_seconds=0,
            timeout=1,
            max_gap_seconds=1,
            emit=lambda _message: None,
            monitor=monitor,
            recovery_peer_wait_seconds=0,
            recovery_startup_grace_seconds=10,
            on_resubscribe=callback,
        )
    else:
        monitor = module.ImageCaptureMonitor(
            harness=harness,
            topics=topics,
            topic_cameras=topic_cameras,
            output_root=tmp_path,
            save_images_count=0,
            active=False,
        )
        wait = lambda callback: module.wait_for_images(
            sessions=[Session()],
            harness=harness,
            topics=topics,
            topic_cameras=topic_cameras,
            output_root=tmp_path,
            save_images_count=0,
            timeout=1,
            monitor=monitor,
            recovery_peer_wait_seconds=0,
            recovery_startup_grace_seconds=10,
            on_resubscribe=callback,
        )

    recovery_events = []
    try:
        ok, snapshot, _message = wait(
            lambda topics, elapsed: recovery_events.append((list(topics), elapsed))
        )
    finally:
        monitor.close()

    assert ok
    assert len(snapshot) == 2
    assert recovery_events[0][0] == [color_topic]


def test_launch_param_image_save_recovers_after_subscription_recreation(
    monkeypatch, tmp_path
):
    module = load_script(SCRIPTS["launch_param_load"])
    monkeypatch.setattr(module, "IMAGE_RESUBSCRIBE_AFTER_PEER_SECONDS", 0.0)
    color_topic = "/camera/color/image_raw"
    depth_topic = "/camera/depth/image_raw"

    class Harness:
        ros_version = "1"

        def __init__(self):
            self.callbacks = {}
            self.create_counts = {color_topic: 0, depth_topic: 0}

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_subscription(self, topic, callback, topic_kind=None):
            assert topic_kind == "raw"
            self.create_counts[topic] += 1
            subscription = (topic, self.create_counts[topic])
            self.callbacks[topic] = (subscription, callback)
            return subscription

        def destroy_subscription(self, subscription):
            topic = subscription[0]
            if self.callbacks.get(topic, (None,))[0] == subscription:
                self.callbacks.pop(topic, None)

        def spin_once(self, _timeout):
            message = SimpleNamespace(
                width=1, height=1, data=b"image", encoding="mono8"
            )
            self.callbacks[depth_topic][1](message)
            if self.create_counts[color_topic] >= 2:
                self.callbacks[color_topic][1](message)

    harness = Harness()
    monitor = module.ImageCaptureMonitor(
        harness=harness,
        camera_name="camera",
        topics=[color_topic, depth_topic],
        output_root=tmp_path,
        save_images_count=1,
        active=False,
    )
    monkeypatch.setattr(monitor, "_write_image", lambda *_args: None)
    emitted = []
    try:
        saved, topics, error = module.save_topic_images(
            ros_version="1",
            camera_name="camera",
            image_topic_templates=[color_topic, depth_topic],
            output_root=tmp_path,
            save_images_count=1,
            timeout=1,
            emit=emitted.append,
            harness=harness,
            monitor=monitor,
        )
    finally:
        monitor.close()

    assert not error
    assert topics == [color_topic, depth_topic]
    assert len(saved) == 2
    assert monitor.resubscribed_image_topics == [color_topic]
    assert any("recreated subscription" in message for message in emitted)
    assert any("recovered after subscription recreation" in message for message in emitted)


def test_restart_stress_callers_pass_persistent_monitors():
    image_monitor_arguments = {
        "export_load": "saver=image_monitor",
        "launch_param_load": "image_monitor=image_monitors.get(camera.name)",
        "launch_restart": "saver=image_monitor",
        "preset_upgrade": "monitor=image_monitor",
    }
    for test_id, image_monitor_argument in image_monitor_arguments.items():
        source = SCRIPTS[test_id].read_text(encoding="utf-8")
        assert image_monitor_argument in source
        assert "resources.callback(image_monitor.close)" in source
        assert "monitor=sensor_monitor" in source
        assert "resources.callback(sensor_monitor.close)" in source
        assert "recreate-image-subscription" in source
        if test_id != "stream_toggle":
            assert "resubscribe_after_seconds=POINT_CLOUD_RESUBSCRIBE_AFTER_SECONDS" in source


def test_stream_toggle_image_writer_submit_is_non_blocking(monkeypatch, tmp_path):
    module = load_script(SCRIPTS["stream_toggle"])
    writer = module.ImageWriter(tmp_path / "stream_toggle")
    worker_started = module.threading.Event()
    release_worker = module.threading.Event()

    def blocking_write(_target, _message):
        worker_started.set()
        assert release_worker.wait(1.0)
        return {"path": "image.png"}

    monkeypatch.setattr(writer, "write", blocking_write)
    try:
        future = writer.submit(object(), object())
        assert worker_started.wait(1.0)
        assert not future.done()
        release_worker.set()
        assert future.result(timeout=1.0) == {"path": "image.png"}
    finally:
        release_worker.set()
        writer.close()


def test_stream_toggle_monitor_captures_first_frames_per_topic():
    module = load_script(SCRIPTS["stream_toggle"])
    fast_topic = "/camera/color/image_raw"
    slow_topic = "/camera/depth/image_raw"

    class Harness:
        def __init__(self):
            self.callbacks = {}

        def create_image_subscription(self, topic, callback, topic_kind=None):
            self.callbacks[topic] = callback
            return topic

        def destroy_subscription(self, subscription):
            self.callbacks.pop(subscription, None)

    harness = Harness()
    monitor = module.StreamMonitor(harness, [fast_topic, slow_topic])
    try:
        monitor.begin_capture([fast_topic, slow_topic], count=2, skip_frames=1)
        for frame_index in (1, 2, 3, 4):
            harness.callbacks[fast_topic](
                SimpleNamespace(
                    frame_index=frame_index,
                    width=1,
                    height=1,
                    data=b"image",
                    encoding="mono8",
                )
            )
        for frame_index in (10, 11, 12):
            harness.callbacks[slow_topic](
                SimpleNamespace(
                    frame_index=frame_index,
                    width=1,
                    height=1,
                    data=b"image",
                    encoding="mono8",
                )
            )
        assert monitor.capture_ready()
        captured = monitor.take_capture()
        assert [message.frame_index for message in captured[fast_topic]] == [2, 3]
        assert [message.frame_index for message in captured[slow_topic]] == [11, 12]
        assert monitor.latest(fast_topic)[1].frame_index == 4

        monitor.begin_capture([fast_topic, slow_topic], count=1, skip_frames=1)
        for topic, frame_indices in (
            (fast_topic, (20, 21)),
            (slow_topic, (30, 31)),
        ):
            for frame_index in frame_indices:
                harness.callbacks[topic](
                    SimpleNamespace(
                        frame_index=frame_index,
                        width=1,
                        height=1,
                        data=b"image",
                        encoding="mono8",
                    )
                )
        captured = monitor.take_capture()
        assert [message.frame_index for message in captured[fast_topic]] == [21]
        assert [message.frame_index for message in captured[slow_topic]] == [31]
    finally:
        monitor.cancel_capture()
        monitor.close()


def test_stream_toggle_save_monitor_captures_first_shared_and_supplemental_frames():
    module = load_script(SCRIPTS["stream_toggle"])
    raw_topic = "/camera/depth/image_raw"
    compressed_topic = raw_topic + "/compressed"

    class Harness:
        def __init__(self):
            self.callbacks = {}

        def create_image_subscription(self, topic, callback, topic_kind=None):
            self.callbacks[topic] = callback
            return topic

        def destroy_subscription(self, subscription):
            self.callbacks.pop(subscription, None)

    harness = Harness()
    shared = module.StreamMonitor(harness, [raw_topic])
    targets = [
        SimpleNamespace(topic=raw_topic, topic_kind="raw"),
        SimpleNamespace(topic=compressed_topic, topic_kind="compressed"),
    ]
    monitor = module.ImageSaveMonitor(
        harness,
        targets,
        shared_monitor=shared,
    )
    try:
        monitor.begin_capture(
            [raw_topic, compressed_topic], count=2, skip_frames=1
        )
        for frame_index in (1, 2, 3, 4):
            harness.callbacks[raw_topic](
                SimpleNamespace(
                    frame_index=frame_index,
                    width=1,
                    height=1,
                    data=b"raw",
                )
            )
        for frame_index in (10, 11, 12):
            harness.callbacks[compressed_topic](
                SimpleNamespace(frame_index=frame_index, data=b"compressed")
            )
        assert monitor.capture_ready()
        captured = monitor.take_capture()
        assert [message.frame_index for message in captured[raw_topic]] == [2, 3]
        assert [message.frame_index for message in captured[compressed_topic]] == [11, 12]

        monitor.begin_capture(
            [raw_topic, compressed_topic], count=1, skip_frames=1
        )
        for topic, frame_indices in (
            (raw_topic, (20, 21)),
            (compressed_topic, (30, 31)),
        ):
            for frame_index in frame_indices:
                harness.callbacks[topic](
                    SimpleNamespace(
                        frame_index=frame_index,
                        width=1,
                        height=1,
                        data=b"image",
                    )
                )
        captured = monitor.take_capture()
        assert [message.frame_index for message in captured[raw_topic]] == [21]
        assert [message.frame_index for message in captured[compressed_topic]] == [31]
    finally:
        monitor.close()
        shared.close()


def test_image_writer_records_every_failure_before_finishing(monkeypatch, tmp_path):
    module = load_script(SCRIPTS["preset_upgrade"])
    topic = "/camera/depth/image_raw"

    class Harness:
        def __init__(self):
            self.callback = None

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, _topic, callback, topic_kind=None):
            self.callback = callback
            return callback

        def destroy_subscription(self, _subscription):
            self.callback = None

    harness = Harness()
    monitor = module.ImageCaptureMonitor(
        harness=harness,
        topics=[topic],
        topic_cameras={topic: "camera"},
        output_root=tmp_path,
        save_images_count=2,
    )

    def fail_write(_topic, message, _target):
        raise RuntimeError(f"disk failure {message.frame_index}")

    monkeypatch.setattr(monitor, "_write_image", fail_write)
    try:
        harness.callback(SimpleNamespace(frame_index=1, data=b"one"))
        harness.callback(SimpleNamespace(frame_index=2, data=b"two"))
        monitor.submit_first_frames()
        deadline = module.time.monotonic() + 1.0
        while not monitor.saving_finished() and module.time.monotonic() < deadline:
            monitor.wait_for_pending_save(0.1)
        assert monitor.saving_finished()
        snapshot = monitor.snapshot()[0]
        assert snapshot["saved_count"] == 0
        assert snapshot["errors"] == ["disk failure 1", "disk failure 2"]
    finally:
        monitor.close()


def test_image_writer_records_task_submission_failures(monkeypatch, tmp_path):
    module = load_script(SCRIPTS["preset_upgrade"])
    topic = "/camera/depth/image_raw"

    class Harness:
        def __init__(self):
            self.callback = None

        def resolve_image_topic_kind(self, _topic):
            return "raw"

        def create_image_subscription(self, _topic, callback, topic_kind=None):
            self.callback = callback
            return callback

        def destroy_subscription(self, _subscription):
            self.callback = None

    harness = Harness()
    monitor = module.ImageCaptureMonitor(
        harness=harness,
        topics=[topic],
        topic_cameras={topic: "camera"},
        output_root=tmp_path,
        save_images_count=2,
    )
    monkeypatch.setattr(
        monitor._writer,
        "submit",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            RuntimeError("worker unavailable")
        ),
    )
    try:
        harness.callback(SimpleNamespace(data=b"one"))
        harness.callback(SimpleNamespace(data=b"two"))
        monitor.submit_first_frames()
        assert monitor.saving_finished()
        assert monitor.snapshot()[0]["errors"] == [
            "worker unavailable",
            "worker unavailable",
        ]
    finally:
        monitor.close()


def test_stream_toggle_image_save_error_keeps_successes_and_failures():
    module = load_script(SCRIPTS["stream_toggle"])
    topic = "/camera/depth/image_raw"
    messages = [SimpleNamespace(frame_index=1), SimpleNamespace(frame_index=2)]

    class Session:
        def assert_running(self):
            return None

    class Harness:
        def spin_once(self, _timeout):
            return None

    class Monitor:
        def begin_capture(self, topics, count, skip_frames=0):
            assert topics == [topic]
            assert count == 2
            assert skip_frames == 0

        def capture_ready(self):
            return True

        def take_capture(self):
            return {topic: messages}

        def cancel_capture(self):
            return None

    class Writer:
        def submit(self, target, message):
            future = Future()
            if message.frame_index == 1:
                future.set_result(
                    {"topic": target.topic, "path": "image_0001.png"}
                )
            else:
                future.set_exception(RuntimeError("disk full"))
            return future

    target = SimpleNamespace(topic=topic)
    with pytest.raises(module.ImageSaveError) as raised:
        module.save_target_images(
            session=Session(),
            harness=Harness(),
            monitor=Monitor(),
            writer=Writer(),
            targets=[target],
            count=2,
            timeout=1.0,
        )
    assert raised.value.saved == [
        {"topic": topic, "path": "image_0001.png"}
    ]
    assert raised.value.failures == [{"topic": topic, "message": "disk full"}]


def test_stream_toggle_waits_for_submitted_image_task_before_returning():
    module = load_script(SCRIPTS["stream_toggle"])
    topic = "/camera/depth/image_raw"
    future = Future()
    submitted = module.threading.Event()
    outcome = {}

    class Session:
        def assert_running(self):
            return None

    class Harness:
        def spin_once(self, _timeout):
            return None

    class Monitor:
        def begin_capture(self, _topics, _count, _skip_frames=0):
            return None

        def capture_ready(self):
            return True

        def take_capture(self):
            return {topic: [object()]}

        def cancel_capture(self):
            return None

    class Writer:
        def submit(self, _target, _message):
            submitted.set()
            return future

    def invoke():
        try:
            module.save_target_images(
                session=Session(),
                harness=Harness(),
                monitor=Monitor(),
                writer=Writer(),
                targets=[SimpleNamespace(topic=topic)],
                count=1,
                timeout=0.01,
            )
        except Exception as exc:  # noqa: BLE001
            outcome["error"] = exc

    caller = module.threading.Thread(target=invoke)
    caller.start()
    assert submitted.wait(1.0)
    caller.join(0.05)
    assert caller.is_alive()

    future.set_exception(RuntimeError("write failed"))
    caller.join(1.0)
    assert not caller.is_alive()
    assert isinstance(outcome["error"], module.ImageSaveError)
    assert outcome["error"].failures == [
        {"topic": topic, "message": "write failed"}
    ]


def test_all_image_savers_colorize_depth_png_and_preserve_compressed_bytes(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    pixels = np.array([[0, 1, 1024], [4096, 32768, 65535]], dtype=np.uint16)
    raw_message = SimpleNamespace(
        width=3,
        height=2,
        encoding="16UC1",
        step=6,
        is_bigendian=0,
        data=pixels.tobytes(),
    )
    compressed_message = SimpleNamespace(data=b"not-validated-compressed-payload")

    class FakeBridge:
        def imgmsg_to_cv2(self, _message, desired_encoding):
            assert desired_encoding == "passthrough"
            return pixels.copy()

    for test_id in (
        "export_load",
        "preset_upgrade",
        "launch_param_load",
        "launch_restart",
    ):
        module = load_script(SCRIPTS[test_id])
        topic = "/camera_01/depth/image_raw"
        raw_path = tmp_path / test_id / "raw.png"
        compressed_path = tmp_path / test_id / "compressed.jpg"

        if test_id == "export_load":
            saver = object.__new__(module.ImageSaver)
            saver.metadata = {topic: {"topic_kind": "raw"}}
            saver._bridge = FakeBridge()
            saver._cv2 = cv2
            saver._write_image(topic, raw_message, raw_path)
            saver.metadata[topic]["topic_kind"] = "compressed"
            saver._write_image(topic, compressed_message, compressed_path)
        elif test_id in {"preset_upgrade", "launch_param_load"}:
            saver = object.__new__(module.ImageCaptureMonitor)
            saver.state = {topic: {"topic_kind": "raw"}}
            saver._bridge = FakeBridge()
            saver._cv2 = cv2
            saver._write_image(topic, raw_message, raw_path)
            saver.state[topic]["topic_kind"] = "compressed"
            saver._write_image(topic, compressed_message, compressed_path)
        else:
            saver = object.__new__(module.ImageSaver)
            saver.state = {topic: {"topic_kind": "raw"}}
            saver._bridge = FakeBridge()
            saver._cv2 = cv2
            saver._write(topic, raw_message, raw_path)
            saver.state[topic]["topic_kind"] = "compressed"
            saver._write(topic, compressed_message, compressed_path)

        decoded = cv2.imread(str(raw_path), cv2.IMREAD_UNCHANGED)
        assert decoded.dtype == np.uint8
        assert decoded.shape == (*pixels.shape, 3)
        assert np.all(decoded[pixels == 0] == 0)
        assert compressed_path.read_bytes() == compressed_message.data

    module = load_script(SCRIPTS["stream_toggle"])
    writer = module.ImageWriter(tmp_path / "stream_toggle")
    writer.bridge = FakeBridge()
    writer.cv2 = cv2
    raw_target = module.save_image_target_from_topic(
        "/camera_01/depth/image_raw"
    )
    compressed_target = module.save_image_target_from_topic(
        "/camera_01/depth/image_raw/compressed"
    )
    raw_record = writer.write(raw_target, raw_message)
    compressed_record = writer.write(compressed_target, compressed_message)
    decoded = cv2.imread(raw_record["path"], cv2.IMREAD_UNCHANGED)
    assert decoded.dtype == np.uint8
    assert decoded.shape == (*pixels.shape, 3)
    assert np.all(decoded[pixels == 0] == 0)
    assert "preview_path" not in raw_record
    assert Path(compressed_record["path"]).read_bytes() == compressed_message.data


def _run_call_lines(script: Path, call_name: str) -> list[int]:
    tree = ast.parse(script.read_text(encoding="utf-8"))
    run_node = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "run"
    )
    return sorted(
        node.lineno
        for node in ast.walk(run_node)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == call_name
    )


def test_stress_scripts_capture_images_before_stability_validation():
    for test_id in ("launch_restart", "export_load"):
        save_lines = _run_call_lines(SCRIPTS[test_id], "save_images")
        stable_lines = _run_call_lines(SCRIPTS[test_id], "wait_for_stable_streams")
        assert len(save_lines) == len(stable_lines) == 1
        assert save_lines[0] < stable_lines[0], test_id

    save_lines = _run_call_lines(SCRIPTS["stream_toggle"], "save_images_nonfatal")
    stable_lines = _run_call_lines(
        SCRIPTS["stream_toggle"],
        "wait_for_enabled_state_with_subscription_recovery",
    )
    assert len(save_lines) == len(stable_lines) == 2
    assert all(save < stable for save, stable in zip(save_lines, stable_lines))


@pytest.mark.parametrize("mode", ["retry", "fallback", "single_timeout", "mismatch"])
def test_launch_param_timeout_recovery_preserves_failures(monkeypatch, mode):
    module = load_script(SCRIPTS["launch_param_load"])
    calls, messages, warnings = [], [], []
    sleeps = []
    monkeypatch.setattr(module.time, "sleep", sleeps.append)

    def command(args, **kwargs):
        calls.append(args)
        if args[2] == "dump":
            if len(calls) == 1 or mode in {"fallback", "single_timeout"}:
                raise subprocess.TimeoutExpired(args, kwargs["timeout"], output=b"waiting for service")
            value = 99 if mode == "mismatch" else 15
            return subprocess.CompletedProcess(
                args, 0, f"/camera/camera:\n  ros__parameters:\n    color_fps: {value}\n    depth_fps: 15\n"
            )
        if mode == "single_timeout" and args[-1] == "color_fps":
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        return subprocess.CompletedProcess(args, 0, "Integer value is: 15")

    module.run_command = command
    rows = module.check_params(
        yaml_params={"color_fps": 15, "depth_fps": 15},
        supported_params=set(), declaration_filter_enabled=False,
        ros_version="2", camera_name="camera", env={}, timeout=15,
        emit=messages.append, warnings=warnings,
    )
    assert sleeps == [1.0]
    assert len(calls) == (4 if mode in {"fallback", "single_timeout"} else 2)
    assert len(warnings) == (2 if mode in {"fallback", "single_timeout"} else 1)
    assert "waiting for service" in warnings[0]["message"]
    assert rows[1]["status"] == "passed"
    assert rows[0]["status"] == ("failed" if mode in {"single_timeout", "mismatch"} else "passed")
    if mode == "single_timeout":
        assert "timed out" in rows[0]["message"]
    if mode == "mismatch":
        assert "expected 15, got 99" in rows[0]["message"]


def test_launch_param_saves_images_before_other_camera_checks():
    module = load_script(SCRIPTS["launch_param_load"])
    calls = []
    module.save_topic_images = lambda **_kwargs: (
        calls.append("images") or ["image.png"],
        ["/camera/color/image_raw"],
        "",
    )
    module.check_params = lambda **_kwargs: calls.append("params") or []
    module.check_topics = lambda **_kwargs: calls.append("topics") or []
    module.check_services = lambda **_kwargs: calls.append("services") or []

    module._check_one_camera(
        camera_name="camera",
        yaml_params={},
        supported_params=set(),
        declaration_filter_enabled=False,
        ros_version="2",
        runtime_env={},
        topic_timeout=1.0,
        service_timeout=1.0,
        skip_topic_check=False,
        skip_service_check=False,
        save_images_count=1,
        image_topic_templates=["/camera/color/image_raw"],
        images_dir=Path("images"),
        emit=lambda _message: None,
    )

    assert calls == ["images", "params", "topics", "services"]


def test_launch_param_records_image_failure_and_continues_camera_checks():
    module = load_script(SCRIPTS["launch_param_load"])
    calls = []
    module.save_topic_images = lambda **_kwargs: (
        calls.append("images") or [],
        ["/camera/color/image_raw"],
        "disk full",
    )
    module.check_params = lambda **_kwargs: calls.append("params") or []
    module.check_topics = lambda **_kwargs: calls.append("topics") or []
    module.check_services = lambda **_kwargs: calls.append("services") or []

    camera = module._check_one_camera(
        camera_name="camera",
        yaml_params={},
        supported_params=set(),
        declaration_filter_enabled=False,
        ros_version="2",
        runtime_env={},
        topic_timeout=1.0,
        service_timeout=1.0,
        skip_topic_check=False,
        skip_service_check=False,
        save_images_count=1,
        image_topic_templates=["/camera/color/image_raw"],
        images_dir=Path("images"),
        emit=lambda _message: None,
    )

    assert calls == ["images", "params", "topics", "services"]
    assert camera["image_save_status"] == "failed"
    assert camera["image_save_error"] == "disk full"


def test_default_image_discovery_finds_all_raw_streams_per_camera():
    topic_types = {
        "/camera_01/color/image_raw": ["sensor_msgs/msg/Image"],
        "/camera_01/depth/image_raw": ["sensor_msgs/msg/Image"],
        "/camera_01/left_ir/image_raw": ["sensor_msgs/msg/Image"],
        "/camera_02/right_ir/image_raw": ["sensor_msgs/Image"],
        "/camera_01/color/image_raw/compressed": ["sensor_msgs/msg/CompressedImage"],
        "/unrelated/image_raw": ["sensor_msgs/msg/Image"],
    }

    class FakeHarness:
        def get_topic_names_and_types(self):
            return topic_types

        def spin_once(self, _timeout):
            pass

    class FakeSession:
        def assert_running(self):
            pass

    expected_topics = [
        "/camera_01/color/image_raw",
        "/camera_01/depth/image_raw",
        "/camera_01/left_ir/image_raw",
        "/camera_02/right_ir/image_raw",
    ]
    for test_id in ("export_load", "preset_upgrade"):
        module = load_script(SCRIPTS[test_id])
        topics, topic_cameras = module.discover_image_topics(
            harness=FakeHarness(),
            camera_names=["camera_01", "camera_02"],
            sessions=[FakeSession(), FakeSession()],
            timeout=0.1,
            settle_seconds=0.0,
        )
        assert topics == expected_topics
        assert topic_cameras["/camera_01/left_ir/image_raw"] == "camera_01"
        assert topic_cameras["/camera_02/right_ir/image_raw"] == "camera_02"

    module = load_script(SCRIPTS["launch_param_load"])
    assert module.discover_image_topics(
        harness=FakeHarness(),
        camera_name="camera_01",
        timeout=0.1,
        settle_seconds=0.0,
    ) == expected_topics[:3]


@pytest.mark.parametrize(
    "test_id", ("preset_upgrade", "export_load", "launch_param_load")
)
def test_explicit_image_topics_are_not_reexpanded_for_each_camera(test_id):
    module = load_script(SCRIPTS[test_id])
    explicit_topics = [
        f"/camera_{camera_index:02d}/{stream}/image_raw"
        for camera_index in (1, 2)
        for stream in ("left_ir", "right_ir", "color", "depth")
    ]

    topics, topic_cameras = module.resolve_image_topics(
        explicit_topics, ["camera_01", "camera_02"]
    )

    assert topics == sorted(explicit_topics)
    assert len(topics) == 8
    assert topic_cameras["/camera_01/color/image_raw"] == "camera_01"
    assert topic_cameras["/camera_02/color/image_raw"] == "camera_02"


@pytest.mark.parametrize(
    "test_id", ("preset_upgrade", "export_load", "launch_param_load")
)
def test_image_topic_templates_expand_once_per_camera(test_id):
    module = load_script(SCRIPTS[test_id])

    topics, topic_cameras = module.resolve_image_topics(
        ["/{camera}/color/image_raw", "/{camera}/depth/image_raw"],
        ["camera_01", "camera_02"],
    )

    assert topics == [
        "/camera_01/color/image_raw",
        "/camera_01/depth/image_raw",
        "/camera_02/color/image_raw",
        "/camera_02/depth/image_raw",
    ]
    assert topic_cameras == {
        "/camera_01/color/image_raw": "camera_01",
        "/camera_01/depth/image_raw": "camera_01",
        "/camera_02/color/image_raw": "camera_02",
        "/camera_02/depth/image_raw": "camera_02",
    }


def test_launch_param_filters_resolved_image_topics_per_camera():
    module = load_script(SCRIPTS["launch_param_load"])
    topics, topic_cameras = module.resolve_image_topics(
        [
            "/camera_01/color/image_raw",
            "/camera_01/depth/image_raw",
            "/camera_02/color/image_raw",
            "/camera_02/depth/image_raw",
        ],
        ["camera_01", "camera_02"],
    )

    assert module.image_topics_for_camera(
        topics, topic_cameras, "camera_01"
    ) == [
        "/camera_01/color/image_raw",
        "/camera_01/depth/image_raw",
    ]
    assert module.image_topics_for_camera(
        topics, topic_cameras, "camera_02"
    ) == [
        "/camera_02/color/image_raw",
        "/camera_02/depth/image_raw",
    ]


def test_explicit_compressed_topics_resolve_to_compressed_message_type():
    topic_types = {
        "/camera/color/image_raw": ["sensor_msgs/msg/Image"],
        "/camera/color/image_raw/compressed": [
            "sensor_msgs/msg/CompressedImage"
        ],
    }
    for test_id in ("export_load", "preset_upgrade", "launch_param_load"):
        module = load_script(SCRIPTS[test_id])
        harness_type = (
            module.RosHarness if test_id == "export_load" else module.RosImageHarness
        )
        harness = object.__new__(harness_type)
        harness.get_topic_names_and_types = lambda: topic_types

        assert harness.resolve_image_topic_kind(
            "/camera/color/image_raw"
        ) == "raw"
        assert harness.resolve_image_topic_kind(
            "/camera/color/image_raw/compressed"
        ) == "compressed"


def test_launch_restart_summary_lists_only_failed_attempts():
    module = load_script(SCRIPTS["launch_restart"])
    result = {
        "status": "failed",
        "tool_version": "2.1.1",
        "successful_restarts": 1,
        "launch_attempts": 3,
        "attempts": [
            {
                "attempt": 1,
                "status": "passed",
                "started_at": "2026-09-01T10:00:00",
                "message": "streams stable",
                "launch_log": "/tmp/results/logs/test_0001/camera.launch.log",
            },
            {
                "attempt": 2,
                "status": "failed",
                "started_at": "2026-09-01T10:01:00",
                "message": "point cloud | timeout",
                "launch_log": "/tmp/results/logs/test_0002/camera.launch.log",
            },
            {
                "attempt": 3,
                "status": "interrupted",
                "started_at": "2026-09-01T10:02:00",
                "message": "interrupted",
                "launch_log": "/tmp/results/logs/test_0003/camera.launch.log",
            },
        ],
    }

    summary = module.build_summary(result)

    assert "- Failed restarts: 1" in summary
    assert "## Failed Attempts" in summary
    assert (
        "| 2 | 2026-09-01T10:01:00 | point cloud \\| timeout | "
        "logs/test_0002/camera.launch.log |"
    ) in summary
    assert "streams stable" not in summary
    assert "interrupted" not in summary


def test_launch_restart_summary_reports_no_failed_attempts():
    module = load_script(SCRIPTS["launch_restart"])

    summary = module.build_summary(
        {
            "status": "passed",
            "tool_version": "2.1.1",
            "successful_restarts": 1,
            "launch_attempts": 1,
            "attempts": [{"attempt": 1, "status": "passed"}],
        }
    )

    assert "- Failed restarts: 0" in summary
    assert "## Failed Attempts\n\n- None" in summary


def test_launch_restart_summary_records_recovered_point_cloud_warning():
    module = load_script(SCRIPTS["launch_restart"])

    summary = module.build_summary(
        {
            "status": "passed",
            "tool_version": "2.1.3",
            "successful_restarts": 1,
            "launch_attempts": 1,
            "attempts": [{"attempt": 1, "status": "passed"}],
            "warnings": [
                {
                    "attempt": 1,
                    "action": "recreate-point-cloud-subscription",
                    "topics": ["/camera_02/depth/points"],
                    "message": (
                        "point cloud recovered after subscription recreation; "
                        "attempt accepted"
                    ),
                }
            ],
        }
    )

    assert "## Warnings" in summary
    assert "attempt `1`, topics `/camera_02/depth/points`" in summary
    assert "point cloud recovered after subscription recreation" in summary


def test_launch_restart_emits_failed_attempt_event_for_ui_counter():
    module = load_script(SCRIPTS["launch_restart"])
    emitted = []

    module.emit_failed_attempt(
        lambda message, **fields: emitted.append((message, fields)),
        "attempt 2: failed; continuing with the next cycle",
        attempt_index=2,
        run_count=10,
    )

    assert emitted == [
        (
            "attempt 2: failed; continuing with the next cycle",
            {
                "event": "failure",
                "status": "failed",
                "current": 2,
                "total": 10,
                "attempt": 2,
                "phase": "failed-cycle",
            },
        )
    ]


@pytest.mark.parametrize(
    "script_name",
    ("export_load", "firmware_update", "launch_param_load", "preset_upgrade"),
)
def test_stress_cycle_outcomes_emit_exactly_one_ui_counter_event(script_name):
    module = load_script(SCRIPTS[script_name])
    emitted = []
    logger = lambda message, **fields: emitted.append((message, fields))

    module.emit_cycle_outcome(
        logger,
        "cycle passed",
        current=2,
        total=10,
        status="passed",
    )
    module.emit_cycle_outcome(
        logger,
        "cycle failed",
        current=3,
        total=10,
        status="failed",
    )

    assert emitted == [
        (
            "cycle passed",
            {
                "event": "progress",
                "status": "passed",
                "current": 2,
                "total": 10,
                "phase": "completed-cycle",
            },
        ),
        (
            "cycle failed",
            {
                "event": "failure",
                "status": "failed",
                "current": 3,
                "total": 10,
                "phase": "failed-cycle",
            },
        ),
    ]


@pytest.mark.parametrize(
    "script_name", ("firmware_update", "export_load", "preset_upgrade")
)
def test_stress_summaries_count_only_failed_statuses(script_name):
    module = load_script(SCRIPTS[script_name])
    tests = [
        {
            "test_index": 1,
            "status": "passed",
            "message": "passed detail",
            "firmware_path": "/tmp/fw.bin",
            "config_json": "/tmp/config.json",
            "preset_path": "/tmp/preset.bin",
        },
        {
            "test_index": 2,
            "status": "failed",
            "message": "failed detail",
            "firmware_path": "/tmp/fw.bin",
            "config_json": "/tmp/config.json",
            "preset_path": "/tmp/preset.bin",
        },
        {
            "test_index": 3,
            "status": "interrupted",
            "message": "interrupted detail",
            "firmware_path": "/tmp/fw.bin",
            "config_json": "/tmp/config.json",
            "preset_path": "/tmp/preset.bin",
        },
    ]

    summary = module.build_summary(
        {
            "status": "failed",
            "tests": tests,
            "passed_tests": 1,
            "planned_tests": 3,
        }
    )

    assert "failed detail" in summary
    assert "interrupted detail" not in summary
    assert "passed detail" not in summary
    assert "failed: 1" in summary


def test_launch_param_summary_lists_only_failed_runs_with_reasons():
    module = load_script(SCRIPTS["launch_param_load"])
    result = {
        "status": "failed",
        "runs_passed": 1,
        "run_count": 3,
        "runs": [
            {"run": 1, "status": "passed", "cameras": []},
            {
                "run": 2,
                "status": "failed",
                "cameras": [
                    {
                        "camera": "camera_01",
                        "param_checks": [
                            {
                                "name": "enable_depth",
                                "status": "failed",
                                "message": "expected true, got false",
                            }
                        ],
                        "topic_checks": [],
                        "service_checks": [],
                    }
                ],
            },
            {"run": 3, "status": "interrupted", "cameras": []},
        ],
    }

    summary = module.build_summary(result)

    assert "- Failed runs: 1" in summary
    assert "## Failed Runs" in summary
    assert (
        "| 2 | camera_01/enable_depth: expected true, got false | "
        "logs/test_0002/*.launch.log |"
    ) in summary
    assert "## Run 1/" not in summary
    assert "## Run 3/" not in summary


def test_launch_param_failure_details_preserve_camera_and_topic():
    module = load_script(SCRIPTS["launch_param_load"])
    run = {
        "status": "failed",
        "cameras": [
            {
                "camera": "camera_02",
                "param_checks": [],
                "topic_checks": [
                    {
                        "topic": "/camera_02/depth/image_raw",
                        "status": "failed",
                        "message": "no message within 20.0s",
                    }
                ],
                "service_checks": [],
            }
        ],
    }

    assert module.run_failure_details(run) == [
        {
            "stage": "TOPIC_VERIFY",
            "kind": "topic",
            "camera": "camera_02",
            "topic": "/camera_02/depth/image_raw",
            "reason": "no message within 20.0s",
        }
    ]


def test_export_stream_failure_details_identify_stalled_camera_topic():
    module = load_script(SCRIPTS["export_load"])

    details = module.stream_failure_details(
        [
            {
                "name": "/camera_03/color/image_raw",
                "message_count": 8,
                "seconds_since_last_message": 5.0,
                "stable_seconds": 0.0,
            }
        ],
        {"/camera_03/color/image_raw": "camera_03"},
        stable_seconds=4.0,
        max_gap_seconds=1.5,
    )

    assert details[0]["camera"] == "camera_03"
    assert details[0]["topic"] == "/camera_03/color/image_raw"
    assert "last frame was 5.0s ago" in details[0]["reason"]


@pytest.mark.parametrize("script_name", ("launch_restart", "preset_upgrade"))
def test_sensor_failure_details_identify_camera_and_topic(script_name):
    module = load_script(SCRIPTS[script_name])

    details = module.sensor_failure_details(
        [
            {
                "camera": "camera_04",
                "topic": "/camera_04/depth/points",
                "kind": "point_cloud",
                "expected_count": 1,
                "message_count": 13,
                "skipped_count": 13,
                "skip_frames": 30,
                "saved_count": 0,
                "valid_message_count": 0,
            }
        ]
    )

    assert details == [
        {
            "camera": "camera_04",
            "topic": "/camera_04/depth/points",
            "reason": "received 13 message(s), skipped 13/30 warm-up message(s), "
                      "parsed 0, saved 0 file(s); completed 0/1 required point_cloud output(s)",
        }
    ]


def test_firmware_summary_identifies_failed_target():
    module = load_script(SCRIPTS["firmware_update"])
    summary = module.build_summary(
        {
            "status": "failed",
            "tests": [
                {
                    "test_index": 2,
                    "status": "failed",
                    "firmware_path": "/tmp/fw.bin",
                    "returncode": 1,
                    "message": "update command failed",
                    "failure_details": [
                        {
                            "target": "serial=SN001,SN002",
                            "reason": "firmware_update_tool exited with 1",
                        }
                    ],
                }
            ],
        }
    )

    assert "target `serial=SN001,SN002`" in summary
    assert "firmware_update_tool exited with 1" in summary


def test_launch_param_run_logs_use_common_logs_directory(tmp_path):
    module = load_script(SCRIPTS["launch_param_load"])

    assert module.run_log_directory(tmp_path, 2) == tmp_path / "logs" / "test_0002"


def test_stream_toggle_summary_has_empty_failed_cycles_section():
    module = load_script(SCRIPTS["stream_toggle"])

    summary = module.build_summary({"status": "passed", "cycles": []})

    assert "## Failed Cycles\n\n- None" in summary


def test_image_receive_summary_includes_aggregated_failure_reasons():
    module = load_script(SCRIPTS["image_receive_stats"])
    failures = [
        {
            "message": "callback | failed",
            "count": 2,
            "first_at": "2026-09-01T10:00:00",
            "last_at": "2026-09-01T10:00:01",
        }
    ]

    summary = module.build_markdown_summary(
        {}, "failed", 2, 0, 1.5, failures
    )

    assert "- Failures: 2" in summary
    assert "## Failures" in summary
    assert "callback \\| failed" in summary


def test_image_receive_failures_are_deduplicated_and_counted():
    module = load_script(SCRIPTS["image_receive_stats"])
    core = object.__new__(module.ReceiveStatsCore)
    core.status = "passed"
    core.failures = []
    core.failure_lock = threading.Lock()
    core.events = SimpleNamespace(emit=lambda *args, **kwargs: None)

    core.record_failure("callback failed")
    core.record_failure("callback failed")

    assert core.status == "failed"
    assert core.failure_snapshot()[0]["count"] == 2


def test_launch_param_startup_warning_does_not_fail(tmp_path):
    module = load_script(SCRIPTS["launch_param_load"])
    log = tmp_path / "camera.launch.log"
    text = ("[WARN] Color frame queue overflow: queue=color count=1 capacity_frames=1\n"
            "[WARNING] startup warning\nInitialize device cost: 100 ms\n")
    log.write_text(text)
    session = SimpleNamespace(log_path=log, assert_running=lambda: None)
    messages = []
    module.wait_for_launch_start(session, 1, emit=messages.append)
    assert messages[-1] == "all cameras startup confirmed"
    assert log.read_text() == text
    assert module.scan_launch_log_errors(log, 0) == ([], 3)


@pytest.mark.parametrize("error", ["[ERROR] failed", "[FATAL] failed",
                                      "process has died", "Traceback (most recent call last)"])
def test_launch_param_startup_real_errors_still_fail(tmp_path, error):
    module = load_script(SCRIPTS["launch_param_load"])
    log = tmp_path / "camera.launch.log"
    log.write_text("[WARN] warning\n" + error + "\nInitialize device cost: 100 ms\n")
    session = SimpleNamespace(log_path=log, assert_running=lambda: None)
    with pytest.raises(RuntimeError, match="launch log contains errors:"):
        module.wait_for_launch_start(session, 1, emit=lambda _: None)
    assert module.scan_launch_log_errors(log, 3) == ([], 3)


def test_launch_param_warning_does_not_bypass_readiness_or_process_check(tmp_path):
    module = load_script(SCRIPTS["launch_param_load"])
    log = tmp_path / "camera.launch.log"
    log.write_text("[WARN] warning\n")
    session = SimpleNamespace(log_path=log, assert_running=lambda: None)
    with pytest.raises(RuntimeError, match="launch did not become ready"):
        module.wait_for_launch_start(session, 0, emit=lambda _: None)

    def died():
        raise RuntimeError("child exited abnormally")

    session.assert_running = died
    log.write_text("[WARN] warning\nInitialize device cost: 100 ms\n")
    with pytest.raises(RuntimeError, match="child exited abnormally"):
        module.wait_for_launch_start(session, 1, emit=lambda _: None)


@pytest.mark.parametrize("legacy_events", [False, True])
def test_preset_snapshot_uses_test_indices_across_multiple_presets(tmp_path, legacy_events):
    preset = load_script(SCRIPTS["preset_upgrade"])
    packager = load_script(ROOT / "package_stress_results.py")
    events = preset.EventWriter(tmp_path / "events.jsonl")
    logger = lambda message, **fields: events.emit(fields.pop("event"), message, **fields)
    for index in range(1, 13):
        # Three different presets in each outer loop: current repeats.
        outer_round = (index - 1) // 3 + 1
        identity = {} if legacy_events else {"test_index": index}
        events.emit("progress", f"test_{index:04d}: upgrade preset for camera",
                    current=outer_round, phase="updating", **identity)
        log_dir = tmp_path / "logs" / f"test_{index:04d}" / "camera" / "sdk"
        log_dir.mkdir(parents=True)
        (log_dir / "camera.log").write_text(f"test {index}")
        if index < 12:
            preset.emit_cycle_outcome(
                logger, f"test_{index:04d}: outcome", current=outer_round, total=4,
                status="failed" if index in {4, 8} else "passed", **identity,
            )
    archive_path = packager.package_results(tmp_path, snapshot=True,
                                            test_id="preset_upgrade_stress_test")
    import tarfile
    with tarfile.open(archive_path) as archive:
        metadata = json.load(archive.extractfile(f"{tmp_path.name}/packaging_snapshot.json"))
        assert metadata["failed_rounds"] == [4, 8]
        assert metadata["selected_rounds"] == list(range(2, 11))
        selected = {int(Path(name).parts[-4].removeprefix("test_"))
                    for name in archive.getnames() if name.endswith("/sdk/camera.log")}
        assert selected == set(range(2, 11))


@pytest.mark.parametrize("snapshot", [False, True])
def test_launch_param_package_includes_current_sdk_log_directory(tmp_path, snapshot):
    launch = load_script(SCRIPTS["launch_param_load"])
    packager = load_script(ROOT / "package_stress_results.py")
    events = launch.EventWriter(tmp_path / "events.jsonl")
    logger = lambda message, **fields: events.emit(fields.pop("event"), message, **fields)
    rounds = []
    for index in range(1, 9):
        log_dir = launch.run_log_directory(tmp_path, index) / "sdk"
        log_dir.mkdir(parents=True)
        (log_dir / "camera.log").write_text(f"test {index}")
        status = "failed" if index == 4 else "passed"
        launch.emit_cycle_outcome(logger, f"run {index}: {status}", current=index,
                                  total=10, status=status)
        rounds.append({"run": index, "status": status})
    if not snapshot:
        (tmp_path / "result.json").write_text(json.dumps({
            "test_id": "launch_param_load_stress", "status": "failed",
            "details": {"runs": rounds},
        }))
    output = packager.package_results(tmp_path, snapshot=snapshot,
                                     test_id="launch_param_load_stress")
    import tarfile
    with tarfile.open(output) as archive:
        selected = {int(Path(name).parts[-3].removeprefix("test_"))
                    for name in archive.getnames() if name.endswith("/sdk/camera.log")}
        assert selected == {2, 3, 4, 5, 6}


def test_stress_helpers_ship_identical_independent_copies():
    stress = set(LIMITED_STRESS_SCRIPTS)
    for name, scripts in (
        ("_stress_log.py", stress - {"stream_toggle"}),
        ("_stream_diagnostics.py", stress - {"firmware_update"}),
    ):
        assert len({(SCRIPTS[script].parent / name).read_bytes() for script in scripts}) == 1


@pytest.mark.parametrize("script_name, stage, key", [
    ("launch_restart", "STREAM_VERIFY", "attempts"),
    ("export_load", "STREAM_VERIFY", "tests"),
    ("export_load", "CONFIG_COMPARE", "tests"),
    ("export_load", "EXPORT_FILE", "tests"),
    ("export_load", "EXPORT_SERVICE", "tests"),
    ("launch_restart", "LAUNCH_EXIT", "attempts"),
    ("preset_upgrade", "PRESET_VERIFY", "tests"),
    ("preset_upgrade", "PRESET_UPGRADE", "tests"),
    ("firmware_update", "FIRMWARE_VERIFY", "tests"),
    ("firmware_update", "FIRMWARE_UPDATE", "tests"),
    ("launch_param_load", "PARAMETER_VERIFY", "runs"),
    ("launch_param_load", "TOPIC_VERIFY", "runs"),
])
def test_stress_failure_console_and_event_contract(
    script_name, stage, key, tmp_path, capsys
):
    from contextlib import nullcontext

    module = load_script(SCRIPTS[script_name])
    module.prepare_runtime_env = lambda _: {}
    module.collect_test_environment = lambda _: {}
    module.install_terminal_log = lambda _: None
    config = tmp_path / "config.json"
    config.write_text('{"parameters": {}}')
    topic = "/camera/color/image_raw"
    args = ["--ros-version", "2", "--run-count", "1", "--results-dir", str(tmp_path)]
    if script_name == "firmware_update":
        args.extend(["--firmware", str(config)])
        module.run_command_to_log = lambda *a: (0 if stage == "FIRMWARE_VERIFY" else 1, "")
    else:
        harness = SimpleNamespace(ros_version="1")
        module.RosHarness = module.RosImageHarness = lambda *a: nullcontext(harness)
        module.LaunchSession.start = lambda self: None
        module.LaunchSession.stop = lambda self: None
        module.LaunchSession.poll = lambda self: 0
        if stage == "LAUNCH_EXIT":
            module.LaunchSession.start = lambda self: self.assert_running()
        module.ImageSaver = lambda *a, **kw: SimpleNamespace(close=lambda: None)
        module.save_images = lambda **kw: (True, [], "")
        module.wait_for_stable_streams = lambda **kw: (
            False, [{"name": topic, "message_count": 0}], "stream timeout"
        )
        args.extend(["--launch-file", "mock.launch.py", "--save-image-count", "0"])
        if script_name == "launch_param_load":
            args.extend(["--camera", f"name=camera,config-file-path={config}", "--skip-service-check"])
            module.resolve_launch_file_path = lambda **kw: config
            module.discover_supported_params = lambda *a: (set(), "")
            module.load_yaml_file = lambda _: {"enable_color": True}
            module.wait_for_launch_start = lambda *a, **kw: None
            module.check_params = lambda **kw: [] if stage == "TOPIC_VERIFY" else [
                {"name": "enable_color", "status": "failed", "message": "expected true, got false"}
            ]
            module.topic_has_message = lambda **kw: (stage != "TOPIC_VERIFY", "no message within 5.0s")
            module.discover_sensor_topics = lambda **kw: ([], [], {})
            module.capture_sensor_artifacts = lambda **kw: (True, [], "")
        elif script_name == "preset_upgrade":
            args.extend(["--preset-a-path", str(config), "--preset-b-path", str(config)])
            module.run_command_to_log = lambda *a: 1 if stage == "PRESET_UPGRADE" else 0
            module.wait_for_launch_log = lambda **kw: (False, "Preset not loaded")
        else:
            args.extend(["--image-topic", topic, "--continue-on-failure", "--restart-delay", "0.01"])
            if script_name == "export_load":
                args.extend(["--config-json", str(config), "--config-json", str(config)])
                if stage in {"CONFIG_COMPARE", "EXPORT_FILE", "EXPORT_SERVICE"}:
                    module.wait_for_stable_streams = lambda **kw: (True, [], "stable")
                    module.discover_sensor_topics = lambda **kw: ([], [], {})
                    module.capture_sensor_artifacts = lambda **kw: (True, [], "")

                    def export(*args, request_data, **kwargs):
                        if stage == "CONFIG_COMPARE":
                            Path(request_data["data"]).write_text('{"parameters": {"color_fps": 30}}')
                        elif stage == "EXPORT_FILE":
                            Path(request_data["data"]).write_text("invalid JSON")
                        return SimpleNamespace(success=stage != "EXPORT_SERVICE", message="")

                    harness.call_service = export
    assert module.run(module.parse_args(args)) == 1
    lines = capsys.readouterr().out.splitlines()
    assert any(f"[FAIL] Cycle=1 " in line and f"Stage={stage}" in line for line in lines), lines
    assert not any("Cycle=1/" in line for line in lines)
    assert "[INFO] Total=1 Passed=0 Failed=1" in lines[-2]
    assert "[FAIL] Test finished | Duration=" in lines[-1]
    result = json.loads((tmp_path / "result.json").read_text())
    detail = result["details"][key][0]["failure_details"][0]
    assert detail["stage"] == stage
    assert f"- {stage}: 1" in (tmp_path / "summary.md").read_text()
    events = [json.loads(line) for line in (tmp_path / "events.jsonl").read_text().splitlines()]
    assert sum(event["event"] == "failure" for event in events) == 1
    assert events[-1]["event"] == "completed"
    if stage in {"STREAM_VERIFY", "TOPIC_VERIFY"}:
        assert detail["suspected_layer"] == "UNKNOWN"
        assert any("[DATA] DriverFPS=N/A PublishFPS=N/A ReceiveFPS=0.00" in line for line in lines)


def test_launch_diagnostics_isolate_camera_topic_and_restart_window(tmp_path, monkeypatch):
    module = load_script(SCRIPTS["launch_restart"])
    harness = SimpleNamespace(ros_version="1")
    diagnostics = module.LaunchDiagnostics(harness)
    topics = [f"/{cam}/depth_registered/image_raw" for cam in ("cam1", "cam2")]
    logs = {cam: tmp_path / f"{cam}.log" for cam in ("cam1", "cam2")}
    for path in logs.values():
        path.touch()
    monkeypatch.setattr(module.time, "time", lambda: 100)
    diagnostics.begin(topics, logs)
    for name, path in logs.items():
        path.write_text("".join(
            f"[DEBUG] [{t}] [{name}.camera]: Depth FPS 30\n" for t in (101, 102, 103)
        ))
    monkeypatch.setattr(module.time, "time", lambda: 104)
    diagnostics.capture_baseline(topics)
    next_log = tmp_path / "next.log"
    next_log.touch()
    diagnostics.begin(topics, {**logs, "cam2": next_log})
    next_log.write_text("".join(
        f"[DEBUG] [{t}] [cam2.camera]: Depth FPS 15\n" for t in (107, 108, 109)
    ))
    for topic in topics:
        namespace = topic.rsplit("/", 2)[0]
        for t in (107, 108, 109):
            msg = SimpleNamespace(
                header=SimpleNamespace(stamp=SimpleNamespace(sec=t, nanosec=0)),
                device_online=True,
                streams=[SimpleNamespace(topic_name=topic, has_subscribers=True, publish_rate_hz=0)],
            )
            diagnostics.sources[namespace].record_status(namespace, msg)
    monkeypatch.setattr(module.time, "time", lambda: 110)
    details = [{"topic": topic} for topic in topics]
    diagnostics.explain(details, topics, [topics[0]])
    assert details[0]["resubscribe"] == "failed"
    assert details[0]["suspected_layer"] == "DEVICE_OR_SDK"
    assert details[0]["evidence"]["driver_fps"] == "NO_OUTPUT"
    assert details[1]["evidence"]["driver_fps"] == 15
    assert details[1]["suspected_layer"] == "ROS_DRIVER"
    assert "resubscribe" not in details[1]
    stalled = [{"topic": topics[0]}]
    diagnostics.explain(stalled, [])
    assert "evidence" not in stalled[0]


def test_firmware_safe_stop_keeps_passed_cycle_and_final_interruption(tmp_path, capsys):
    module = load_script(SCRIPTS["firmware_update"])
    module.prepare_runtime_env = lambda _: {}
    module.collect_test_environment = lambda _: {}
    module.install_terminal_log = lambda _: None
    firmware = tmp_path / "mock.bin"
    firmware.touch()

    def update(*args):
        module.INTERRUPTED = True
        return 0, "Firmware tool completed successfully. Updated 1/1 target device(s)."

    module.run_command_to_log = update
    args = module.parse_args(["--firmware", str(firmware), "--run-count", "3",
                              "--results-dir", str(tmp_path)])
    assert module.run(args) == 130
    lines = capsys.readouterr().out.splitlines()
    assert sum("[PASS] Cycle=1 Duration=" in line for line in lines) == 1
    assert "[INFO] Total=1 Passed=1 Failed=0" in lines[-2]
    assert "[INTERRUPTED] Test finished | Duration=" in lines[-1]
    assert not any("Cycle=2" in line for line in lines)


def test_stress_recovery_preserves_log_order_and_one_failure_per_cycle(tmp_path, capsys):
    module = load_script(SCRIPTS["launch_restart"])
    path = tmp_path / "events.jsonl"
    emit = module.StatusLogger(module.EventWriter(path))
    emit.begin(1, "STREAM_VERIFY")
    record = {"status": "failed"}
    emit.failure(record, "No images", [
        {"topic": "/camera/color/image_raw", "reason": "No color frames"},
        {"topic": "/camera/depth/image_raw", "reason": "No depth frames"},
    ])
    module.emit_failed_attempt(emit, "Failed", attempt_index=1, run_count=2)
    emit.begin(2, "LAUNCH")
    emit("Launch succeeded", event="progress", phase="completed-cycle", current=2, total=2)
    emit.finish({"status": "failed", "elapsed_seconds": 8}, [record, {"status": "passed"}])
    lines = capsys.readouterr().out.splitlines()
    assert sum("[FAIL] Cycle=1" in line for line in lines) == 2
    assert "[PASS] Cycle=2 Duration=" in lines[-3]
    assert "[INFO] Total=2 Passed=1 Failed=1" in lines[-2]
    assert "[FAIL] Test finished | Duration=8.00s" in lines[-1]
    assert module.failure_summary([record]).count("- STREAM_VERIFY: 1") == 1
    events = [json.loads(line) for line in path.read_text().splitlines()]
    assert sum(event["event"] == "failure" for event in events) == 1
