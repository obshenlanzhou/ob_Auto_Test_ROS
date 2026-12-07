import csv
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import yaml

from orbbec_camera_auto_test.core import transport_config
from orbbec_camera_auto_test.core.gpu_benchmark import FRAME_TO_CALLBACK, gpu_sampling_complete
from orbbec_camera_auto_test.core.nvidia_gpu_usage import GpuUsage
from orbbec_camera_auto_test.runners import performance_system, transport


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


@pytest.mark.parametrize(("backend", "gpu_mode", "gpu_scope"), [
    ("NITROS_GXF", "NITROS (IPC)", "device"),
    ("NITROS_BUFFER", "NITROS (IPC)", "process"),
    ("CUDA_BUFFER", "CUDA Buffer", "process"),
])
def test_single_camera_gpu_uses_the_tool_subscriber(tmp_path, monkeypatch, backend, gpu_mode, gpu_scope):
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
    (expected_launch.parent / "gpu_camera_benchmark.py").touch()
    (tool_share / "gpu_backend.txt").write_text(backend)
    (tool_share / "ros_distro.txt").write_text("jazzy")
    results = tmp_path / "results"
    results.mkdir()
    monkeypatch.setattr(transport, "capture_runtime_env", lambda *args, **kwargs: {"ROS_DISTRO": "jazzy"})
    monkeypatch.setattr(transport, "_package_share",
                        lambda name, _: camera_share if name == "orbbec_camera" else tool_share)
    configure = Mock(return_value="/tool/local_setup.bash")
    monkeypatch.setattr(transport, "_configured_setup", configure)
    gpu_sampler = Mock()
    gpu_sampler.sample.return_value = GpuUsage(13.75, gpu_scope)
    monkeypatch.setattr(performance_system, "NvidiaGpuSampler", lambda: gpu_sampler)
    monkeypatch.setattr(transport, "_loaded_sdk_paths", lambda _: set())
    monkeypatch.setattr(transport, "time", SimpleNamespace(
        monotonic=Mock(side_effect=[0.0, 0.0, 1.0]), sleep=Mock(),
    ))
    monkeypatch.setattr(transport_config, "camera_launch_options", lambda *_: {
        "enable_gpu_transport": "true", "use_intra_process_comms": "false",
        "component_container_name": "", "enable_color": "false", "time_domain": "global",
    })

    session = Mock()
    session.process.returncode = 0
    session.sample_camera_process_tree.return_value = {
        "pid_count": 2, "pids": [11, 12], "cpu_percent": 7.5, "memory_rss_mb": 245.1,
    }

    def write_samples(name):
        with (results / name).open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow((
                "phase", "elapsed_seconds", "camera_name", "stream", "topic", "backend",
                "samples", "complete", "avg_fps", "current_fps", "latency_avg_ms", "latency_p95_ms",
                "longest_gap_sec", "invalid_stamps", "delivery_mismatches", "read_errors",
                "cpu_fallback_frames",
            ))
            final = name == "transport_summary.csv"
            writer.writerow((gpu_mode, 2.0 if final else 1.0, "test", "depth", "/test/depth/image_raw",
                             backend, 60 if final else 30, str(final).lower(), 30, 25, 10, 12,
                             0.04, 0, 0, 0, 0))

    def poll():
        if session.process.poll.call_count < 3:
            return None
        write_samples("transport_summary.csv")
        return 0

    session.process.poll.side_effect = poll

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
        assert parameters["enable_gpu_transport"] is False
        assert parameters["use_intra_process_comms"] is True
        assert parameters["enable_depth"] is True

        write_samples("transport_progress.csv")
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
    assert [row["phase"] for row in progress["rows"]] == [gpu_mode]
    assert progress["rows"][0]["avg_fps"] == 30
    assert all(row["complete"] for row in progress["rows"])
    assert "system" not in progress
    assert session.sample_camera_process_tree.call_count == 2
    gpu_sampler.sample.assert_called_once_with([11, 12])
    gpu_sampler.close.assert_called_once()
    with (results / "system_usage.csv").open(newline="") as file:
        sample, = csv.DictReader(file)
    assert sample == {"elapsed_seconds": "1.000", "pid_count": "2",
                      "cpu_percent": "7.500", "memory_rss_mb": "245.100",
                      "gpu_percent": "13.750", "gpu_scope": gpu_scope}
    final = json.loads((results / "result.json").read_text())
    assert final["system_summary"]["avg_cpu_percent"] == 7.5
    gpu_metric = "avg_device_gpu_percent" if gpu_scope == "device" else "avg_gpu_percent"
    assert final["system_summary"][gpu_metric] == 13.75
    report = (results / "summary.md").read_text()
    assert "640 x 480" in report
    assert "Test Process Tree Usage" in report and "GPU[%]" not in report
    gpu_label = "GPU Usage, Whole Device (%)" if gpu_scope == "device" else "GPU SM Usage, Test Processes (%)"
    assert f"| {gpu_label} | 13.75 | 13.75 | 13.75 |" in report
    assert f"Valid GPU samples ({gpu_scope} 1/1)" in report
