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


def test_comparison_prefers_matching_receiver_and_can_filter_for_cross_receiver(tmp_path):
    write_transport(tmp_path, "01")
    write_transport(tmp_path, "02")
    write_transport(tmp_path, "03", qos="reliable")
    write_transport(tmp_path, "04", gpu=True)
    write_transport(tmp_path, "05", status="failed")
    write_transport(tmp_path, "06", gpu=True)

    data = compare_transport_runs(tmp_path, "06")
    assert [(row["run_id"], row["compatible"]) for row in data["candidates"]] == [
        ("04", True), ("03", False), ("02", True), ("01", True),
    ]
    assert data["selected"]["run_id"] == "04"
    data = compare_transport_runs(tmp_path, "06", scope="standard")
    assert [item["run_id"] for item in data["candidates"]] == ["03", "02", "01"]
    assert data["selected"]["run_id"] == "02"
    row, = data["comparison"]["rows"]
    assert (row["camera"], row["stream"]) == ("camera", "color")
    assert row["baseline"]["resolution"] == "1280 × 720"
    assert row["current"]["fps"] == 29.9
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
    assert manual["baseline"]["reliability"] == "best_effort"
    assert manual["current"]["reliability"] == "reliable"
    assert manual["differences"] == [
        {"label": "订阅 QoS", "baseline": "best_effort", "current": "reliable", "kind": "qos"},
    ]
    row, = manual["rows"]
    assert row["baseline"]["latency_ms"] == 37
    assert row["current"]["latency_ms"] == 40
    assert row["latency_change_ms"] == 3
    assert row["latency_change_percent"] == pytest.approx(300 / 37)
    assert row["fps_change"] == 0.1
    assert [row["difference"] for row in manual["resources"]] == [3, -7, -50]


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

    data = compare_transport_runs(tmp_path, "02")
    assert data["selected"]["run_id"] == "01"
    assert data["comparison"]["differences"] == []
    assert data["comparison"]["version_differences"] == [
        {"label": "相机驱动安装路径", "baseline": cpu_path, "current": gpu_path, "kind": "path"},
        {"label": "SDK 库文件不同", "baseline": {"versions": ["2.11.2"], "hashes": ["a" * 64]},
         "current": {"versions": ["2.11.2"], "hashes": ["b" * 64]}, "kind": "sdk"},
    ]


def test_comparison_keeps_process_and_device_gpu_usage_separate(tmp_path):
    write_transport(tmp_path, "01", scope="device")
    write_transport(tmp_path, "02", gpu=True)
    comparison = compare_transport_runs(tmp_path, "02")["comparison"]
    gpu_rows = {row["scope"]: row for row in comparison["resources"] if row["metric"] == "gpu"}
    assert gpu_rows["device"]["baseline"] == 5 and gpu_rows["device"]["current"] is None
    assert gpu_rows["process"]["current"] == 12 and gpu_rows["process"]["baseline"] is None
    assert all(row["difference"] is None for row in gpu_rows.values())


def test_comparison_selects_iterations_and_guards_old_latency_basis(tmp_path):
    write_transport(tmp_path, "01", report="iteration_01")
    write_transport(tmp_path, "01", report="iteration_02", qos="reliable")
    write_transport(tmp_path, "02", gpu=True, basis="publish_to_gpu", report="iteration_01")
    data = compare_transport_runs(tmp_path, "02", report="iteration_01", baseline_run_id="01",
                                  baseline_report="iteration_01")
    assert data["selected"]["report"] == "iteration_01"
    assert data["comparison"]["differences"] == [
        {"label": "端到端时延记录", "baseline": "1/1 路", "current": None, "kind": "text"},
    ]
    assert data["comparison"]["rows"][0]["current"]["latency_ms"] is None
    assert data["comparison"]["rows"][0]["latency_change_ms"] is None
    with pytest.raises(ValueError, match="基线已不可用"):
        compare_transport_runs(tmp_path, "02", baseline_run_id="01", baseline_report="missing")
    with pytest.raises(FileNotFoundError):
        compare_transport_runs(tmp_path, "../other")


@pytest.mark.parametrize("gpu", [False, True])
def test_same_receiver_versions_are_recommended_despite_newer_opposite_run(tmp_path, gpu):
    for run_id, version, latency in (("01", "2.11.2", 40), ("03", "2.11.3", 35)):
        result = write_transport(tmp_path, run_id, gpu=gpu)
        result["environment"]["camera"].update(
            ros_sdk_version=version, ob_sdk_version=version, firmware_version="FW" + run_id,
        )
        if gpu:
            result["gpu_transport_summary"][0]["latency_ms"] = latency
        else:
            result["transport_summary"]["/camera/color/image_raw"]["latency_avg_ms"] = latency
        (tmp_path / run_id / "result.json").write_text(json.dumps(result))
    write_transport(tmp_path, "02", gpu=not gpu)
    data = compare_transport_runs(tmp_path, "03")
    assert data["selected"]["run_id"] == "01"
    assert data["anchor"]["driver_versions"] == ["2.11.3"]
    assert data["selected"]["sdk_versions"] == ["2.11.2"]
    assert data["anchor"]["firmware_versions"] == ["FW03"]
    pair = data["comparison"]
    assert pair["current"]["run_id"] == "03"
    assert pair["baseline"]["receiver"] == pair["current"]["receiver"]
    assert pair["differences"] == []
    assert {d["label"] for d in pair["version_differences"]} == {
        "Orbbec SDK 库信息", "camera 相机驱动版本", "camera 固件版本",
    }
    row, = pair["rows"]
    assert row["latency_change_ms"] == -5
    assert row["latency_change_percent"] == -12.5


def test_scope_and_manual_selection_cannot_use_self_or_wrong_receiver(tmp_path):
    write_transport(tmp_path, "01")
    write_transport(tmp_path, "02", gpu=True)
    data = compare_transport_runs(tmp_path, "02", scope="gpu")
    assert data["candidates"] == []
    assert data["selected"] is data["comparison"] is None
    with pytest.raises(ValueError, match="基线已不可用"):
        compare_transport_runs(tmp_path, "02", scope="gpu", baseline_run_id="01")
    with pytest.raises(ValueError, match="基线已不可用"):
        compare_transport_runs(tmp_path, "02", baseline_run_id="02")
    with pytest.raises(ValueError, match="对比范围"):
        compare_transport_runs(tmp_path, "02", scope="invalid")


def test_gpu_backend_mismatch_requires_manual_selection(tmp_path):
    write_transport(tmp_path, "01", gpu=True, gpu_backend="NITROS_GXF")
    write_transport(tmp_path, "02", gpu=True)
    assert compare_transport_runs(tmp_path, "02", scope="gpu")["selected"] is None
    pair = compare_transport_runs(tmp_path, "02", scope="gpu", baseline_run_id="01")["comparison"]
    assert pair["differences"] == [{
        "label": "GPU 接收后端", "kind": "text", "baseline": "NITROS_GXF", "current": "NITROS_BUFFER",
    }]
