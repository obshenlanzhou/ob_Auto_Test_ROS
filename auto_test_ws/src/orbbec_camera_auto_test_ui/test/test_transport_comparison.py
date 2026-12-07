import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orbbec_camera_auto_test_ui.transport_comparison import compare_transport_runs


def write_transport(root, run_id, *, gpu=False, qos="best_effort", scope="process",
                    basis="frame_to_callback", report=None, status="passed", **overrides):
    directory = root / run_id
    directory.mkdir(exist_ok=True)
    (directory / "ui_status.json").write_text(json.dumps({
        "mode": "transport_latency", "status": status, "started_at": run_id,
    }))
    result = {
        "status": status,
        "scenario_name": "transport_latency",
        "transport_mode": "intra_process",
        "transport_reliability": qos,
        "duration_seconds": 60,
        "warmup_frames": 30,
        "stream_config": [
            {"camera": "camera", "stream": "color", "width": 1280, "height": 720, "fps": 30, "format": "MJPG"},
        ],
        "environment": {
            "host": {"hostname": "test-host", "ros_distro": "jazzy"},
            "driver_share": "/driver/share",
            "camera": {
                "camera_model": "Gemini 336L", "serial_number": "camera-1",
                "ros_sdk_version": "2.11.2", "firmware_version": "1.8.00",
            },
        },
        "system_summary": {
            "avg_cpu_percent": 5 if gpu else 8,
            "avg_memory_rss_mb": 300 if gpu else 250,
            "gpu_poll_count": 57,
            f"{scope}_gpu_sample_count": 33,
            "avg_gpu_percent" if scope == "process" else "avg_device_gpu_percent": 12 if gpu else 5,
        },
    }
    topic = "/camera/color/image_raw"
    if gpu:
        result.update(
            transport_receiver="gpu", gpu_backend="NITROS_BUFFER",
            gpu_transport_summary=[{
                "topic": topic, "camera_name": "camera", "stream": "color", "phase": "NITROS (IPC)",
                "avg_fps": 29.9, "latency_ms": 37, "latency_basis": basis,
            }],
        )
    else:
        result["transport_summary"] = {topic: {"avg_fps": 30, "latency_avg_ms": 40}}
    result.update(overrides)
    if report:
        directory = directory / report
        directory.mkdir()
    (directory / "result.json").write_text(json.dumps(result))
    return result


def test_comparison_recommends_latest_compatible_completed_opposite_backend(tmp_path):
    write_transport(tmp_path, "01")
    write_transport(tmp_path, "02")
    write_transport(tmp_path, "03", qos="reliable")
    write_transport(tmp_path, "04", gpu=True)
    write_transport(tmp_path, "05", status="failed")
    write_transport(tmp_path, "06", gpu=True)

    data = compare_transport_runs(tmp_path, "06")
    assert [(row["run_id"], row["compatible"]) for row in data["candidates"]] == [
        ("03", False), ("02", True), ("01", True),
    ]
    assert data["selected"]["run_id"] == "02"
    row, = data["comparison"]["rows"]
    assert (row["camera"], row["stream"]) == ("camera", "color")
    assert row["standard"]["resolution"] == "1280 × 720"
    assert row["gpu"]["fps"] == 29.9
    assert row["fps_change"] == -0.1
    assert row["latency_change_ms"] == -3
    assert row["latency_change_percent"] == -7.5
    cpu, gpu, ram = data["comparison"]["resources"]
    assert cpu["difference"] == -3
    assert gpu["difference"] == 7
    assert gpu["samples"] == [{"valid": 33, "total": 57}] * 2
    assert ram["difference"] == 50


def test_comparison_keeps_recorded_precision_for_stream_changes(tmp_path):
    write_transport(tmp_path, "01", transport_summary={
        "/camera/color/image_raw": {"avg_fps": 25.683, "latency_avg_ms": 72.487},
    })
    write_transport(tmp_path, "02", gpu=True, gpu_transport_summary=[{
        "topic": "/camera/color/image_raw", "camera_name": "camera", "stream": "color",
        "phase": "NITROS (IPC)", "avg_fps": 29.967, "latency_ms": 32.652, "latency_basis": "frame_to_callback",
    }])
    row, = compare_transport_runs(tmp_path, "02")["comparison"]["rows"]
    assert row["latency_change_ms"] == -39.835
    assert row["fps_change"] == 4.284


def test_comparison_reports_numeric_changes_for_a_manual_qos_mismatch(tmp_path):
    write_transport(tmp_path, "01", qos="reliable")
    write_transport(tmp_path, "02", gpu=True)
    assert compare_transport_runs(tmp_path, "02")["comparison"] is None
    manual = compare_transport_runs(tmp_path, "01", baseline_run_id="02")["comparison"]
    assert manual["standard"]["reliability"] == "reliable"
    assert manual["gpu"]["reliability"] == "best_effort"
    assert manual["differences"] == [
        {"label": "订阅 QoS", "standard": "reliable", "gpu": "best_effort", "kind": "qos"},
    ]
    row, = manual["rows"]
    assert row["standard"]["latency_ms"] == 40
    assert row["gpu"]["latency_ms"] == 37
    assert row["latency_change_ms"] == -3
    assert row["latency_change_percent"] == -7.5
    assert [row["difference"] for row in manual["resources"]] == [-3, 7, 50]


def test_comparison_records_both_install_paths_and_sdk_hashes(tmp_path):
    standard = write_transport(tmp_path, "01")
    gpu = write_transport(tmp_path, "02", gpu=True)
    cpu_path = "/home/jetson/ros2/driver_cpu/install/orbbec_camera/share/orbbec_camera"
    gpu_path = "/home/jetson/ros2/driver_gpu/install/orbbec_camera/share/orbbec_camera"
    for run, result, path, digest in (
        ("01", standard, cpu_path, "a" * 64),
        ("02", gpu, gpu_path, "b" * 64),
    ):
        env = result["environment"]
        env["driver_share"] = path
        env["camera"]["ob_sdk_version"] = "2.11.2"
        env["loaded_sdk"] = [{"sha256": digest}]
        (tmp_path / run / "result.json").write_text(json.dumps(result))

    data = compare_transport_runs(tmp_path, "02", baseline_run_id="01")
    assert data["comparison"]["differences"] == [
        {"label": "相机驱动安装路径", "standard": cpu_path, "gpu": gpu_path, "kind": "path"},
        {"label": "SDK 库文件不同", "standard": {"versions": ["2.11.2"], "hashes": ["a" * 64]},
         "gpu": {"versions": ["2.11.2"], "hashes": ["b" * 64]}, "kind": "sdk"},
    ]


def test_comparison_keeps_process_and_device_gpu_usage_separate(tmp_path):
    write_transport(tmp_path, "01", scope="device")
    write_transport(tmp_path, "02", gpu=True)
    comparison = compare_transport_runs(tmp_path, "02")["comparison"]
    gpu_rows = {row["scope"]: row for row in comparison["resources"] if row["metric"] == "gpu"}
    assert gpu_rows["device"]["standard"] == 5 and gpu_rows["device"]["gpu"] is None
    assert gpu_rows["process"]["gpu"] == 12 and gpu_rows["process"]["standard"] is None
    assert all(row["difference"] is None for row in gpu_rows.values())


def test_comparison_selects_iterations_and_guards_old_latency_basis(tmp_path):
    write_transport(tmp_path, "01", report="iteration_01")
    write_transport(tmp_path, "01", report="iteration_02", qos="reliable")
    write_transport(tmp_path, "02", gpu=True, basis="publish_to_gpu", report="iteration_01")
    data = compare_transport_runs(tmp_path, "02", report="iteration_01", baseline_run_id="01",
                                  baseline_report="iteration_01")
    assert data["selected"]["report"] == "iteration_01"
    assert data["comparison"]["differences"] == [
        {"label": "端到端时延记录", "standard": "1/1 路", "gpu": None, "kind": "text"},
    ]
    assert data["comparison"]["rows"][0]["gpu"]["latency_ms"] is None
    assert data["comparison"]["rows"][0]["latency_change_ms"] is None
    with pytest.raises(ValueError, match="基线已不可用"):
        compare_transport_runs(tmp_path, "02", baseline_run_id="01", baseline_report="missing")
    with pytest.raises(FileNotFoundError):
        compare_transport_runs(tmp_path, "../other")
