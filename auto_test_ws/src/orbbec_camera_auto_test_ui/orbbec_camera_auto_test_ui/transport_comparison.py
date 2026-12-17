"""Compare a transport report (B) against a selected baseline (A)."""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from orbbec_camera_auto_test.core.gpu_benchmark import FRAME_TO_CALLBACK, gpu_latency_basis, number
from orbbec_camera_auto_test.core.transport_config import transport_topic_identity

from .file_preview import result_preview_or_default
from .run_manager import TRANSPORT_MODE, read_json


_CLOUD_FORMATS = {"points": "XYZ", "colored_points": "XYZRGB"}
_TRANSPORT_ONLY_ARGS = {
    "component_container_name", "enable_gpu_transport", "use_intra_process_comms", "use_cpu_fallback_ipc",
}


@dataclass
class TransportResult:
    run_id: str
    report: str
    started_at: str
    result: dict[str, Any]
    config: dict[str, Any]
    streams: dict[tuple[str, str], dict[str, Any]]

    @property
    def gpu(self) -> bool:
        return self.result.get("transport_receiver") == "gpu"

    @property
    def receiver(self) -> str:
        return "gpu" if self.gpu else "standard"

    def reference(self) -> dict[str, Any]:
        env = self.result.get("environment", {})
        cameras = env.get("cameras") or {"": env.get("camera", {})}

        def versions(key: str) -> list[str]:
            return sorted({str(cam[key]) for cam in cameras.values() if cam.get(key)})

        return {
            "receiver": self.receiver,
            "driver_versions": versions("ros_sdk_version"),
            "sdk_versions": versions("ob_sdk_version"),
            "firmware_versions": versions("firmware_version"),
            "run_id": self.run_id,
            "report": self.report,
            "started_at": self.started_at,
            "mode": self.result.get("transport_mode"),
            "reliability": self.result.get("transport_reliability"),
            "backend": self.result.get("gpu_backend") if self.gpu else "CPU",
            "duration_seconds": self.result.get("duration_seconds"),
        }


def _streams(result: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    profiles = {(config.get("camera") or "", config.get("stream")): config
                for config in result.get("stream_config", [])}
    gpu = result.get("transport_receiver") == "gpu"
    if gpu:
        rows = result.get("gpu_transport_summary", [])
        basis = gpu_latency_basis(result.get("gpu_backend"), rows)
        measurements = (
            (row.get("topic", ""), row) for row in rows
            if row.get("phase") != "cpu" and row.get("backend") != "cpu" and row.get("complete", True)
        )
    else:
        basis = FRAME_TO_CALLBACK
        measurements = result.get("transport_summary", {}).items()
    streams = {}
    for topic, row in measurements:
        topic_stream, namespace = transport_topic_identity(topic)
        camera = row.get("camera_name") or namespace or result.get("camera_name") or ""
        stream = row.get("stream") or topic_stream
        if not stream:
            continue
        config = profiles.get((camera, stream), profiles.get(("", stream), {}))
        width, height, fps = (number(config.get(key)) for key in ("width", "height", "fps"))
        end_to_end = (row.get("latency_basis") or basis) == FRAME_TO_CALLBACK
        streams[camera, stream] = {
            "resolution": f"{width:g} × {height:g}" if width and height else None,
            "format": _CLOUD_FORMATS.get(stream) or config.get("format"),
            "configured_fps": fps,
            "fps": number(row.get("avg_fps", row.get("fps"))),
            "latency_ms": number(row.get("latency_ms" if gpu else "latency_avg_ms")) if end_to_end else None,
        }
    return streams


def _load_run(root: Path, run_dir: Path) -> list[TransportResult]:
    if not run_dir.is_dir() or run_dir.resolve().parent != root:
        return []
    status = read_json(run_dir / "ui_status.json", {})
    if status.get("runner_type") == "standalone" or status.get("status") in {
        "starting", "running", "stopping",
    }:
        return []
    if status.get("mode") and status["mode"] not in {TRANSPORT_MODE, "performance", "all"}:
        return []
    results = []
    for path in sorted(run_dir.rglob("result.json"), reverse=True):
        relative = path.parent.relative_to(run_dir)
        if "scenarios" in relative.parts or not path.resolve().is_relative_to(run_dir.resolve()):
            continue
        result = result_preview_or_default(path, {})
        if not isinstance(result, dict) or result.get("status") != "passed":
            continue
        if result.get("scenario_name") != TRANSPORT_MODE or not result.get("transport_mode"):
            continue
        streams = _streams(result)
        if streams:
            results.append(TransportResult(
                run_dir.name, relative.as_posix() if relative.parts else "result",
                status.get("started_at") or "", result,
                read_json(path.with_name("transport_config.json"), {}), streams,
            ))
    return results


def _camera_data(run: TransportResult, camera: str) -> dict[str, Any]:
    env = run.result.get("environment", {})
    cameras = env.get("cameras", {})
    return cameras.get(camera, {}) if cameras else env.get("camera", {})


def _camera_parameters(run: TransportResult) -> list[dict[str, str]]:
    launches = run.config.get("launches", []) if run.result.get("transport_camera_config") else []
    arguments = [launch.get("arguments", {}) for launch in launches] or [run.result.get("launch_args", {})]
    return sorted(
        [{name: str(value) for name, value in args.items() if name not in _TRANSPORT_ONLY_ARGS}
         for args in arguments],
        key=lambda args: sorted(args.items()),
    )


def _image_profiles(run: TransportResult) -> list[tuple[str, ...]]:
    return sorted(
        (item.get("camera") or "", item.get("stream") or "",
         str(item.get("width")), str(item.get("height")), str(item.get("fps")), item.get("format") or "")
        for item in run.result.get("stream_config", [])
    )


def _sdk_details(env: dict[str, Any]) -> dict[str, list[str]]:
    cameras = env.get("cameras") or {"": env.get("camera", {})}
    return {
        "versions": sorted({camera["ob_sdk_version"] for camera in cameras.values() if camera.get("ob_sdk_version")}),
        "hashes": sorted({library["sha256"] for library in env.get("loaded_sdk", []) if library.get("sha256")}),
    }


def _configuration_differences(baseline: TransportResult, current: TransportResult) -> list[dict[str, Any]]:
    """Differences in test conditions block automatic selection, but allow manual comparison."""
    differences = []

    def add(label: str, first: Any, second: Any, kind: str = "text") -> None:
        differences.append({"label": label, "baseline": first, "current": second, "kind": kind})

    def compare(label: str, first: Any, second: Any, kind: str = "text") -> None:
        if first in (None, "") or second in (None, "") or first != second:
            add(label, first, second, kind)

    for key, label, kind in (
        ("transport_mode", "通信方式", "mode"),
        ("transport_reliability", "订阅 QoS", "qos"),
        ("duration_seconds", "采样时长", "duration"),
        ("warmup_frames", "预热帧数", "text"),
    ):
        compare(label, baseline.result.get(key), current.result.get(key), kind)
    if baseline.gpu and current.gpu:
        compare("GPU 接收后端", baseline.result.get("gpu_backend"), current.result.get("gpu_backend"))
    first_env = baseline.result.get("environment", {})
    second_env = current.result.get("environment", {})
    for key, label in (("hostname", "测试主机"), ("ros_distro", "ROS 版本")):
        compare(label, first_env.get("host", {}).get(key), second_env.get("host", {}).get(key))
    compare("RMW", first_env.get("rmw_implementation") or "default",
            second_env.get("rmw_implementation") or "default")
    latency_coverage = []
    for run in (baseline, current):
        valid = sum(row["latency_ms"] is not None for row in run.streams.values())
        latency_coverage.append((valid, len(run.streams)))
    if any(valid != total for valid, total in latency_coverage):
        add("端到端时延记录", *(f"{valid}/{total} 路" if valid else None for valid, total in latency_coverage))

    if baseline.streams.keys() != current.streams.keys():
        add("相机与测试流", *(sorted("/".join(filter(None, key)) for key in run.streams)
                         for run in (baseline, current)), kind="list")
    common = baseline.streams.keys() & current.streams.keys()
    for camera in sorted({camera for camera, _ in common}):
        first, second = _camera_data(baseline, camera), _camera_data(current, camera)
        for key, label in (("serial_number", "相机序列号"), ("camera_model", "相机型号")):
            compare(f"{camera} {label}".strip(), first.get(key), second.get(key))
    compare("相机 Launch 参数", _camera_parameters(baseline), _camera_parameters(current), "details")
    for camera, stream in sorted(common):
        first, second = baseline.streams[camera, stream], current.streams[camera, stream]
        label = "/".join(filter(None, (camera, stream)))
        compare(f"{label} 格式", first["format"], second["format"])
        if stream not in _CLOUD_FORMATS:
            compare(f"{label} 分辨率", first["resolution"], second["resolution"])
            compare(f"{label} 配置帧率", first["configured_fps"], second["configured_fps"])
    if any(stream in _CLOUD_FORMATS for _, stream in common):
        compare("点云输入图像配置", _image_profiles(baseline) or None, _image_profiles(current) or None, "details")
    return differences


def _version_differences(baseline: TransportResult, current: TransportResult) -> list[dict[str, Any]]:
    """Keep build provenance visible even when it is the variable under test."""
    differences = []

    def compare(label: str, first: Any, second: Any, kind: str = "text") -> None:
        if first != second:
            differences.append({"label": label, "baseline": first, "current": second, "kind": kind})

    first_env, second_env = (run.result.get("environment", {}) for run in (baseline, current))
    compare("相机驱动安装路径", first_env.get("driver_share"), second_env.get("driver_share"), "path")
    first_sdk, second_sdk = _sdk_details(first_env), _sdk_details(second_env)
    if first_sdk != second_sdk:
        hashes_differ = first_sdk["hashes"] and second_sdk["hashes"] and first_sdk["hashes"] != second_sdk["hashes"]
        compare("SDK 库文件不同" if hashes_differ else "Orbbec SDK 库信息", first_sdk, second_sdk, "sdk")

    for camera in sorted({name for name, _ in baseline.streams.keys() & current.streams.keys()}):
        first, second = _camera_data(baseline, camera), _camera_data(current, camera)
        for key, label in (("ros_sdk_version", "相机驱动版本"), ("firmware_version", "固件版本")):
            compare(f"{camera} {label}".strip(), first.get(key), second.get(key))
        if first_env.get("cameras") or second_env.get("cameras"):
            compare(f"{camera} SDK 版本".strip(), first.get("ob_sdk_version"), second.get("ob_sdk_version"))
    return differences


def _resource_rows(baseline: TransportResult, current: TransportResult) -> list[dict[str, Any]]:
    first, second = (run.result.get("system_summary", {}) for run in (baseline, current))
    rows = []
    for metric, key, scope in (
        ("cpu", "avg_cpu_percent", None),
        ("gpu", "avg_gpu_percent", "process"),
        ("gpu", "avg_device_gpu_percent", "device"),
        ("ram", "avg_memory_rss_mb", None),
    ):
        values = [number(summary.get(key)) for summary in (first, second)]
        if scope and values == [None, None]:
            continue
        samples = [{
            "valid": summary.get(f"{scope}_gpu_sample_count", 0 if value is None else None),
            "total": summary.get("gpu_poll_count"),
        } for summary, value in zip((first, second), values)] if scope else None
        a, b = values
        rows.append({
            "metric": metric, "scope": scope, "baseline": a, "current": b,
            "difference": _difference(a, b),
            "samples": samples,
        })
    if not any(row["metric"] == "gpu" for row in rows):
        rows.insert(1, {"metric": "gpu", "scope": None, "baseline": None, "current": None,
                        "difference": None, "samples": [
                            {"valid": 0, "total": summary.get("gpu_poll_count")} for summary in (first, second)
                        ]})
    return rows


def _pair(baseline: TransportResult, current: TransportResult, differences: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for camera, stream in dict.fromkeys([*baseline.streams, *current.streams]):
        first = baseline.streams.get((camera, stream))
        second = current.streams.get((camera, stream))
        a, b = (entry.get("latency_ms") if entry else None for entry in (first, second))
        change = _difference(a, b)
        first_fps, second_fps = (entry.get("fps") if entry else None for entry in (first, second))
        rows.append({
            "camera": camera, "stream": stream, "baseline": first, "current": second,
            "latency_change_ms": change,
            "latency_change_percent": 100 * change / a if change is not None and a > 0 else None,
            "fps_change": _difference(first_fps, second_fps),
        })
    return {
        "baseline": baseline.reference(), "current": current.reference(),
        "differences": differences, "version_differences": _version_differences(baseline, current),
        "rows": rows,
        "resources": _resource_rows(baseline, current),
    }


def _difference(baseline: float | None, current: float | None) -> float | None:
    if baseline is None or current is None:
        return None
    # Match the recorded decimal precision when subtracting the two measurements.
    return float(Decimal(str(current)) - Decimal(str(baseline)))


def compare_transport_runs(
    root: Path, run_id: str, *, report: str = "", baseline_run_id: str = "", baseline_report: str = "",
    scope: str = "all",
) -> dict[str, Any]:
    root = root.resolve()
    if not run_id or Path(run_id).name != run_id:
        raise FileNotFoundError(run_id)
    if scope not in {"all", "standard", "gpu"}:
        raise ValueError("无效的传输对比范围。")
    anchors = _load_run(root, root / run_id)
    anchor = next((item for item in anchors if not report or item.report == report), None)
    if anchor is None:
        raise ValueError("未找到可对比的传输延迟结果。")

    candidates = []
    for path in root.iterdir():
        if path.name == run_id:
            continue
        for candidate in _load_run(root, path):
            if scope != "all" and candidate.receiver != scope:
                continue
            differences = _configuration_differences(candidate, anchor)
            candidates.append((candidate, differences))
    candidates.sort(key=lambda item: (item[0].started_at, item[0].run_id, item[0].report), reverse=True)

    if baseline_run_id:
        selected = next((item for item in candidates if item[0].run_id == baseline_run_id
                         and (not baseline_report or item[0].report == baseline_report)), None)
        if selected is None:
            raise ValueError("所选基线已不可用，请重新选择。")
    else:
        # Candidates are newest first. Prefer the same receiver for version regressions.
        compatible = [item for item in candidates if not item[1]]
        selected = next((item for item in compatible if item[0].gpu == anchor.gpu),
                        compatible[0] if compatible else None)
    comparison = _pair(selected[0], anchor, selected[1]) if selected else None
    return {
        "anchor": anchor.reference(),
        "reports": [item.reference() for item in anchors],
        "candidates": [{**item.reference(), "compatible": not differences} for item, differences in candidates],
        "selected": selected[0].reference() if selected else None,
        "comparison": comparison,
    }
