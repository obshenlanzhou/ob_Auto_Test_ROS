"""Sample NVIDIA GPU utilization, with an explicitly labeled Jetson device fallback."""

from __future__ import annotations

import ctypes
import time
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple


_SUCCESS = 0
_NOT_SUPPORTED = 3
_NOT_FOUND = 6
_INSUFFICIENT_SIZE = 7
_JETSON_LOAD_PATHS = (
    Path("/sys/devices/platform/gpu.0/load"),
    Path("/sys/devices/gpu.0/load"),
    Path("/sys/devices/platform/17000000.gpu/load"),
    Path("/sys/devices/platform/bus@0/17000000.gpu/load"),
    Path("/sys/devices/platform/17000000.ga10b/load"),
    Path("/sys/class/devfreq/17000000.gpu/device/load"),
)


class GpuUsage(NamedTuple):
    percent: float
    scope: str


def _jetson_device_usage() -> GpuUsage | None:
    for path in _JETSON_LOAD_PATHS:
        try:
            permille = int(path.read_text())
        except (OSError, ValueError):
            continue
        if 0 <= permille <= 1000:
            return GpuUsage(permille / 10.0, "device")
    return None


class _ProcessSample(ctypes.Structure):
    _fields_ = [
        ("pid", ctypes.c_uint),
        ("timestamp", ctypes.c_ulonglong),
        ("sm_util", ctypes.c_uint),
        ("memory_util", ctypes.c_uint),
        ("encoder_util", ctypes.c_uint),
        ("decoder_util", ctypes.c_uint),
    ]


class NvidiaGpuSampler:
    def __init__(self) -> None:
        self._library = None
        self._devices: dict[int, int] = {}
        self._process_query_supported = False
        try:
            library = ctypes.CDLL("libnvidia-ml.so.1")
            query = library.nvmlDeviceGetProcessUtilization
            query.argtypes = [ctypes.c_void_p, ctypes.POINTER(_ProcessSample),
                              ctypes.POINTER(ctypes.c_uint), ctypes.c_ulonglong]
            count_devices = library.nvmlDeviceGetCount_v2
            get_device = library.nvmlDeviceGetHandleByIndex_v2
            shutdown = library.nvmlShutdown
            if library.nvmlInit_v2() != _SUCCESS:
                return
        except (AttributeError, OSError):
            return

        self._library = library
        self._query = query
        self._shutdown = shutdown
        count = ctypes.c_uint()
        if count_devices(ctypes.byref(count)) != _SUCCESS:
            return
        start_us = time.time_ns() // 1000
        for index in range(count.value):
            handle = ctypes.c_void_p()
            if get_device(index, ctypes.byref(handle)) == _SUCCESS and handle.value is not None:
                self._devices[handle.value] = start_us

    def _query_samples(self, handle: int, since: int) -> tuple[int, list[_ProcessSample]]:
        count = ctypes.c_uint()
        status = self._query(handle, None, ctypes.byref(count), since)
        for _ in range(2):
            if status != _INSUFFICIENT_SIZE or not count.value:
                break
            buffer = (_ProcessSample * count.value)()
            status = self._query(handle, buffer, ctypes.byref(count), since)
            if status == _SUCCESS:
                return status, buffer[:count.value]
        return status, []

    def sample(self, pids: Iterable[int]) -> GpuUsage | None:
        selected = set(pids)
        if not selected:
            return None
        usage = []
        for handle, since in list(self._devices.items()):
            status, samples = self._query_samples(handle, since)
            if status == _NOT_SUPPORTED:
                del self._devices[handle]
            elif status == _NOT_FOUND:
                self._process_query_supported = True
            elif status == _SUCCESS:
                self._process_query_supported = True
                if samples:
                    self._devices[handle] = max(since, max(sample.timestamp for sample in samples))
                latest = {}
                for sample in samples:
                    if sample.pid not in selected:
                        continue
                    previous = latest.get(sample.pid)
                    if previous is None or sample.timestamp > previous.timestamp:
                        latest[sample.pid] = sample
                # A query can succeed with samples only for other processes.
                if latest and all(sample.sm_util <= 100 for sample in latest.values()):
                    usage.append(min(100.0, sum(sample.sm_util for sample in latest.values())))
        if usage:
            return GpuUsage(max(usage), "process")
        if self._process_query_supported:
            return None
        return _jetson_device_usage()

    def close(self) -> None:
        if self._library is not None:
            self._shutdown()
            self._library = None
            self._devices.clear()
