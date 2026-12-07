"""Compare recorded standard ROS and GPU transport measurements."""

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

    def reference(self) -> dict[str, Any]:
        return {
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


def _configuration_differences(standard: TransportResult, gpu: TransportResult) -> list[dict[str, Any]]:
    differences = []

    def add(label: str, first: Any, second: Any, kind: str = "text") -> None:
        differences.append({"label": label, "standard": first, "gpu": second, "kind": kind})

    def compare(label: str, first: Any, second: Any, kind: str = "text") -> None:
        if first in (None, "") or second in (None, "") or first != second:
            add(label, first, second, kind)

    for key, label, kind in (
        ("transport_mode", "通信方式", "mode"),
        ("transport_reliability", "订阅 QoS", "qos"),
        ("duration_seconds", "采样时长", "duration"),
        ("warmup_frames", "预热帧数", "text"),
    ):
        compare(label, standard.result.get(key), gpu.result.get(key), kind)
    first_env = standard.result.get("environment", {})
    second_env = gpu.result.get("environment", {})
    for key, label in (("hostname", "测试主机"), ("ros_distro", "ROS 版本")):
        compare(label, first_env.get("host", {}).get(key), second_env.get("host", {}).get(key))
    compare("RMW", first_env.get("rmw_implementation") or "default",
            second_env.get("rmw_implementation") or "default")
    compare("相机驱动安装路径", first_env.get("driver_share"), second_env.get("driver_share"), "path")
    first_sdk, second_sdk = _sdk_details(first_env), _sdk_details(second_env)
    if first_sdk != second_sdk:
        hashes_differ = first_sdk["hashes"] and second_sdk["hashes"] and first_sdk["hashes"] != second_sdk["hashes"]
        add("SDK 库文件不同" if hashes_differ else "Orbbec SDK 库信息", first_sdk, second_sdk, "sdk")

    latency_coverage = []
    for run in (standard, gpu):
        valid = sum(row["latency_ms"] is not None for row in run.streams.values())
        latency_coverage.append((valid, len(run.streams)))
    if any(valid != total for valid, total in latency_coverage):
        add("端到端时延记录", *(f"{valid}/{total} 路" if valid else None for valid, total in latency_coverage))

    if standard.streams.keys() != gpu.streams.keys():
        add("相机与测试流", *(sorted("/".join(filter(None, key)) for key in run.streams)
                         for run in (standard, gpu)), kind="list")
    common = standard.streams.keys() & gpu.streams.keys()
    for camera in sorted({camera for camera, _ in common}):
        first, second = _camera_data(standard, camera), _camera_data(gpu, camera)
        for key, label in (("serial_number", "相机序列号"), ("camera_model", "相机型号"),
                           ("ros_sdk_version", "相机驱动版本"), ("firmware_version", "固件版本")):
            compare(f"{camera} {label}".strip(), first.get(key), second.get(key))
    compare("相机 Launch 参数", _camera_parameters(standard), _camera_parameters(gpu), "details")
    for camera, stream in sorted(common):
        first, second = standard.streams[camera, stream], gpu.streams[camera, stream]
        label = "/".join(filter(None, (camera, stream)))
        compare(f"{label} 格式", first["format"], second["format"])
        if stream not in _CLOUD_FORMATS:
            compare(f"{label} 分辨率", first["resolution"], second["resolution"])
            compare(f"{label} 配置帧率", first["configured_fps"], second["configured_fps"])
    if any(stream in _CLOUD_FORMATS for _, stream in common):
        compare("点云输入图像配置", _image_profiles(standard) or None, _image_profiles(gpu) or None, "details")
    return differences


def _resource_rows(standard: TransportResult, gpu: TransportResult) -> list[dict[str, Any]]:
    first, second = (run.result.get("system_summary", {}) for run in (standard, gpu))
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
            "metric": metric, "scope": scope, "standard": a, "gpu": b,
            "difference": b - a if a is not None and b is not None else None,
            "samples": samples,
        })
    if not any(row["metric"] == "gpu" for row in rows):
        rows.insert(1, {"metric": "gpu", "scope": None, "standard": None, "gpu": None,
                        "difference": None, "samples": [
                            {"valid": 0, "total": summary.get("gpu_poll_count")} for summary in (first, second)
                        ]})
    return rows


def _pair(standard: TransportResult, gpu: TransportResult, differences: list[dict[str, Any]]) -> dict[str, Any]:
    rows = []
    for camera, stream in dict.fromkeys([*standard.streams, *gpu.streams]):
        first = standard.streams.get((camera, stream))
        second = gpu.streams.get((camera, stream))
        a, b = (entry.get("latency_ms") if entry else None for entry in (first, second))
        change = _stream_difference(a, b)
        first_fps, second_fps = (entry.get("fps") if entry else None for entry in (first, second))
        rows.append({
            "camera": camera, "stream": stream, "standard": first, "gpu": second,
            "latency_change_ms": change,
            "latency_change_percent": 100 * change / a if change is not None and a > 0 else None,
            "fps_change": _stream_difference(first_fps, second_fps),
        })
    return {
        "standard": standard.reference(), "gpu": gpu.reference(),
        "differences": differences, "rows": rows,
        "resources": _resource_rows(standard, gpu),
    }


def _stream_difference(standard: float | None, gpu: float | None) -> float | None:
    if standard is None or gpu is None:
        return None
    # Match the recorded decimal precision when subtracting the two measurements.
    return float(Decimal(str(gpu)) - Decimal(str(standard)))


def compare_transport_runs(
    root: Path, run_id: str, *, report: str = "", baseline_run_id: str = "", baseline_report: str = "",
) -> dict[str, Any]:
    root = root.resolve()
    if not run_id or Path(run_id).name != run_id:
        raise FileNotFoundError(run_id)
    anchors = _load_run(root, root / run_id)
    anchor = next((item for item in anchors if not report or item.report == report), None)
    if anchor is None:
        raise ValueError("未找到可对比的传输延迟结果。")

    candidates = []
    for path in root.iterdir():
        if path.name == run_id:
            continue
        for candidate in _load_run(root, path):
            if candidate.gpu == anchor.gpu:
                continue
            standard, gpu = (candidate, anchor) if anchor.gpu else (anchor, candidate)
            differences = _configuration_differences(standard, gpu)
            candidates.append((candidate, differences))
    candidates.sort(key=lambda item: (item[0].started_at, item[0].run_id, item[0].report), reverse=True)

    if baseline_run_id:
        selected = next((item for item in candidates if item[0].run_id == baseline_run_id
                         and (not baseline_report or item[0].report == baseline_report)), None)
        if selected is None:
            raise ValueError("所选基线已不可用，请重新选择。")
    else:
        selected = next((item for item in candidates if not item[1]), None)
    comparison = None
    if selected:
        candidate, differences = selected
        standard, gpu = (candidate, anchor) if anchor.gpu else (anchor, candidate)
        comparison = _pair(standard, gpu, differences)
    return {
        "anchor": anchor.reference(),
        "reports": [item.reference() for item in anchors],
        "candidates": [{**item.reference(), "compatible": not differences} for item, differences in candidates],
        "selected": selected[0].reference() if selected else None,
        "comparison": comparison,
    }
