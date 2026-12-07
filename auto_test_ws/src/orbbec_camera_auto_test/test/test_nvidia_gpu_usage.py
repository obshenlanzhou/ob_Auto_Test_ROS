from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from orbbec_camera_auto_test.core import nvidia_gpu_usage
from orbbec_camera_auto_test.runners import performance_system


def mock_nvml(monkeypatch, query, *, devices=1):
    def count_devices(count):
        count._obj.value = devices
        return 0

    def get_device(index, handle):
        handle._obj.value = index + 1
        return 0

    library = SimpleNamespace(
        nvmlInit_v2=lambda: 0,
        nvmlDeviceGetCount_v2=count_devices,
        nvmlDeviceGetHandleByIndex_v2=get_device,
        nvmlDeviceGetProcessUtilization=query,
        nvmlShutdown=Mock(),
    )
    monkeypatch.setattr(nvidia_gpu_usage.ctypes, "CDLL", lambda _: library)
    monkeypatch.setattr(nvidia_gpu_usage.time, "time_ns", lambda: 10_000)
    return library


def test_gpu_usage_filters_other_pids_and_uses_fresh_samples(monkeypatch):
    last_seen = {}

    def query(device, buffer, count, since):
        last_seen[device] = since
        samples = {
            1: [(22, 11, 36), (11, 12, 20), (11, 11, 44), (33, 15, 85)],
            2: [(11, 13, 10)],
        }
        fresh = [sample for sample in samples[device] if sample[1] > since]
        count._obj.value = len(fresh)
        if not fresh:
            return 6
        if buffer is None:
            return 7
        for index, (pid, stamp, usage) in enumerate(fresh):
            buffer[index].pid = pid
            buffer[index].timestamp = stamp
            buffer[index].sm_util = usage
        return 0

    library = mock_nvml(monkeypatch, Mock(side_effect=query), devices=2)
    sampler = nvidia_gpu_usage.NvidiaGpuSampler()
    assert sampler.sample([11, 22]) == nvidia_gpu_usage.GpuUsage(56, "process")
    assert sampler.sample([11, 22]) is None
    assert last_seen == {1: 15, 2: 13}
    sampler.close()
    library.nvmlShutdown.assert_called_once()


@pytest.mark.parametrize(("nvml_status", "expected"), [(3, nvidia_gpu_usage.GpuUsage(36, "device")), (6, None)])
def test_gpu_usage_falls_back_only_when_process_query_is_unavailable(monkeypatch, nvml_status, expected):
    mock_nvml(monkeypatch, Mock(return_value=nvml_status))
    monkeypatch.setattr(nvidia_gpu_usage, "_jetson_device_usage", lambda: nvidia_gpu_usage.GpuUsage(36, "device"))
    sampler = nvidia_gpu_usage.NvidiaGpuSampler()
    assert sampler.sample([11]) == expected
    assert sampler.sample([]) is None
    sampler.close()


@pytest.mark.parametrize(("pid", "expected"), [(42, None), (11, nvidia_gpu_usage.GpuUsage(0, "process"))])
def test_gpu_usage_requires_a_matching_pid_to_report_zero(monkeypatch, pid, expected):
    def query(device, buffer, count, since):
        count._obj.value = 1
        if buffer is None:
            return 7
        buffer[0].pid = 11
        buffer[0].timestamp = since + 1
        buffer[0].memory_util = 10
        return 0

    mock_nvml(monkeypatch, Mock(side_effect=query))
    monkeypatch.setattr(nvidia_gpu_usage, "_jetson_device_usage", lambda: nvidia_gpu_usage.GpuUsage(36, "device"))
    sampler = nvidia_gpu_usage.NvidiaGpuSampler()
    assert sampler.sample([pid]) == expected
    sampler.close()


def test_jetson_device_load_has_its_own_scope_when_nvml_is_unavailable(monkeypatch, tmp_path):
    load = tmp_path / "load"
    load.write_text("360\n")
    monkeypatch.setattr(nvidia_gpu_usage.ctypes, "CDLL", Mock(side_effect=OSError))
    monkeypatch.setattr(nvidia_gpu_usage, "_JETSON_LOAD_PATHS", (tmp_path / "missing", load))
    sampler = nvidia_gpu_usage.NvidiaGpuSampler()
    assert sampler.sample([11]) == nvidia_gpu_usage.GpuUsage(36.0, "device")
    load.write_text("0\n")
    assert sampler.sample([11]) == nvidia_gpu_usage.GpuUsage(0.0, "device")
    load.write_text("8500\n")
    assert sampler.sample([11]) is None
    sampler.close()


def test_gpu_resource_summary_keeps_process_and_device_averages_separate(monkeypatch, tmp_path):
    gpu_sampler = Mock()
    gpu_sampler.sample.side_effect = [
        nvidia_gpu_usage.GpuUsage(20.0, "process"),
        nvidia_gpu_usage.GpuUsage(80.0, "device"),
        nvidia_gpu_usage.GpuUsage(30.0, "process"),
        None,
        nvidia_gpu_usage.GpuUsage(0.0, "process"),
    ]
    monkeypatch.setattr(performance_system, "NvidiaGpuSampler", lambda: gpu_sampler)
    session = Mock()
    session.sample_camera_process_tree.return_value = {
        "pids": [11], "pid_count": 1, "cpu_percent": 7.5, "memory_rss_mb": 245.1,
    }
    sampler = performance_system.ProcessTreeSampler(session, tmp_path / "system_usage.csv", measure_gpu=True)
    for elapsed in range(6):
        sampler.sample(elapsed)
    summary = sampler.build_summary()
    sampler.close()
    assert summary["avg_gpu_percent"] == pytest.approx(50 / 3)
    assert summary["avg_device_gpu_percent"] == 80
    assert summary["gpu_poll_count"] == 5
    assert summary["process_gpu_sample_count"] == 3
    assert summary["device_gpu_sample_count"] == 1
