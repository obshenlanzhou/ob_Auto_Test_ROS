import csv
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from orbbec_camera_auto_test.core import transport_config
from orbbec_camera_auto_test.core.gpu_benchmark import FRAME_TO_CALLBACK, gpu_sampling_complete
from orbbec_camera_auto_test.runners import transport


@pytest.mark.parametrize(("changes", "complete"), [
    ({}, True),
    ({"latency_ms": None, "latency_p95_ms": None}, False),
    ({"invalid_stamps": 6}, False),
    ({"fps": 0.033}, False),
    ({"longest_gap_sec": 58.999}, False),
    ({"cpu_fallback_frames": 1}, False),
])
def test_gpu_sampling_requires_latency_coverage_and_continuous_delivery(changes, complete):
    row = {
        "complete": True, "samples": 100, "invalid_stamps": 5, "latency_ms": 13.0,
        "latency_p95_ms": 15.0, "latency_basis": FRAME_TO_CALLBACK,
        "fps": 25.0, "longest_gap_sec": 0.08,
    }
    assert gpu_sampling_complete({**row, **changes}) is complete


@pytest.mark.parametrize(("backend", "gpu_phase"), [
    ("NITROS_GXF", "NITROS (IPC)"),
    ("NITROS_BUFFER", "NITROS (IPC)"),
    ("CUDA_BUFFER", "CUDA Buffer"),
])
def test_single_camera_gpu_uses_the_tool_subscriber(tmp_path, monkeypatch, backend, gpu_phase):
    camera_share = tmp_path / "driver" / "share" / "orbbec_camera"
    launch = camera_share / "launch" / "test_camera.launch.py"
    launch.parent.mkdir(parents=True)
    launch.touch()
    camera_yaml = camera_share / "config" / "test_camera.yaml"
    camera_yaml.parent.mkdir()
    original = {"enable_gpu_transport": False, "use_intra_process_comms": True, "enable_depth": True}
    camera_yaml.write_text(yaml.safe_dump(original))
    index = camera_share.parent / "ament_index/resource_index/orbbec_gpu_backend"
    index.mkdir(parents=True)
    (index / "orbbec_camera").write_text(backend)
    tool_share = tmp_path / "tool" / "share" / "orbbec_camera_transport_test"
    expected_launch = tool_share / "launch/transport_benchmark.launch.py"
    expected_launch.parent.mkdir(parents=True)
    (expected_launch.parent / "cuda_benchmark_phases.py").touch()
    (tool_share / "gpu_backend.txt").write_text(backend)
    (tool_share / "ros_distro.txt").write_text("jazzy")
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setattr(transport, "capture_runtime_env", lambda *args, **kwargs: {"ROS_DISTRO": "jazzy"})
    monkeypatch.setattr(transport, "_package_share",
                        lambda name, _: camera_share if name == "orbbec_camera" else tool_share)
    configure = Mock(return_value="/tool/local_setup.bash")
    monkeypatch.setattr(transport, "_configured_setup", configure)
    monkeypatch.setattr(transport_config, "camera_launch_options", lambda *_: {
        "enable_gpu_transport": "true", "use_intra_process_comms": "false",
        "component_container_name": "", "enable_color": "false", "time_domain": "global",
    })

    session = Mock()
    session.process.poll.return_value = 0
    session.process.returncode = 0

    def start_session(launch_path, launch_args, *_args, **_kwargs):
        assert Path(launch_path) == expected_launch
        config = json.loads(launch_args["benchmark_config"].read_text())
        assert config["gpu_backend"] == backend
        assert config["streams"] == [{
            "camera_name": "test", "topic": "/test/depth/image_raw", "stream": "depth",
            "kind": "image", "host_clock": True,
        }]
        driver, = config["launches"]
        assert driver["path"] == str(launch)
        parameters = yaml.safe_load(Path(driver["arguments"]["config_file_path"]).read_text())
        assert parameters["enable_gpu_transport"] is True
        assert parameters["use_intra_process_comms"] is False
        assert parameters["enable_depth"] is True

        with (results / "transport_summary.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow((
                "phase", "elapsed_seconds", "camera_name", "stream", "topic", "backend",
                "samples", "complete", "avg_fps", "current_fps", "latency_avg_ms", "latency_p95_ms",
                "longest_gap_sec", "invalid_stamps", "delivery_mismatches", "read_errors",
                "cpu_fallback_frames", "system_cpu_pct", "system_gpu_pct",
            ))
            for phase, received in (("CPU (DDS)", "cpu"), (gpu_phase, backend)):
                writer.writerow((phase, 2.0, "test", "depth", "/test/depth/image_raw",
                                 received, 60, "true", 30, 25, 10, 12, 0.04, 0, 0, 0, 0, 25, 12))
        return session

    monkeypatch.setattr(transport, "TestSession", start_session)
    args = SimpleNamespace(
        ros_version="2", ros_setup="", driver_setup="", launch_file=launch.name,
        transport_receiver="gpu", transport_mode="cross_process", transport_reliability="best_effort",
        transport_warmup_frames=30, transport_warmup_timeout_sec=60, transport_preset_profile=[],
    )
    launch_args = {"config_file_path": "test_camera.yaml", "camera_name": "test"}
    streams = [{"camera": "test", "stream": "depth", "width": 640, "height": 480, "format": "Y16"}]
    assert transport.run_transport_test(args, launch_args, results, {}, 2, Mock(), lambda _: streams) == 0
    configure.assert_called_once_with(args, backend)
    assert yaml.safe_load(camera_yaml.read_text()) == original
    progress = json.loads((results / "gpu_transport_progress.json").read_text())
    assert progress["final"] and not progress["configured"]
    assert [row["phase"] for row in progress["rows"]] == ["CPU (DDS)", gpu_phase]
    assert all(row["complete"] for row in progress["rows"])
    assert "640 x 480" in (results / "summary.md").read_text()
