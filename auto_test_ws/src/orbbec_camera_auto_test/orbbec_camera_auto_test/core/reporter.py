from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

from .gpu_benchmark import FRAME_TO_CALLBACK, gpu_latency_basis
from .transport_config import STREAM_TOPICS


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    ensure_dir(path.parent)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def append_log(path: Path, line: str) -> None:
    ensure_dir(path.parent)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(line.rstrip("\n"))
        stream.write("\n")


def write_markdown(path: Path, lines: Iterable[str]) -> None:
    ensure_dir(path.parent)
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _stringify_markdown_value(value: Any) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, (dict, list, tuple)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = str(value)
    text = text.strip()
    if not text:
        return "N/A"
    return text.replace("|", "\\|").replace("\n", "<br>")


def _format_stream_config_summary(stream_config: List[Dict[str, Any]]) -> str:
    parts = []
    for stream in stream_config:
        label = stream.get("label") or stream.get("stream", "")
        width = stream.get("width", "")
        height = stream.get("height", "")
        fps = stream.get("fps", "")
        fmt = stream.get("format", "")
        resolution = f"{width}x{height}" if width or height else ""
        detail = " ".join(
            str(item)
            for item in (resolution, f"{fps}fps" if fps else "", fmt)
            if item
        )
        camera = stream.get("camera", "")
        name = f"{camera}/{label}" if camera else str(label)
        parts.append(f"{name}: {detail}" if detail else name)
    return "; ".join(parts)


def _markdown_table(headers: List[str], rows: List[List[Any]]) -> List[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_stringify_markdown_value(value) for value in row) + " |")
    return lines


def _key_value_table(title: str, items: List[tuple[str, Any]]) -> List[str]:
    lines = [title, ""]
    lines.extend(_markdown_table(["Item", "Value"], [[key, value] for key, value in items]))
    lines.append("")
    return lines


def summarize_statuses(items: List[Dict[str, Any]]) -> Dict[str, int]:
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    for item in items:
        status = item.get("status", "failed")
        if status not in counts:
            counts[status] = 0
        counts[status] += 1
    return counts


def _functional_result_detail(item: Dict[str, Any]) -> Any:
    message = item.get("message")
    metrics = item.get("metrics")
    if message and metrics:
        return {"message": message, "metrics": metrics}
    return message or metrics or ""


def _functional_check_name(item: Dict[str, Any]) -> str:
    mode = str(item.get("mode", ""))
    validator = str(item.get("validator", ""))
    if mode == "message" and validator:
        return f"{mode} ({validator})"
    return mode


def _required_label(item: Dict[str, Any]) -> str:
    return "Yes" if item.get("required", False) else "No"


def _append_functional_detail_tables(
    lines: List[str], scenario: Dict[str, Any]
) -> None:
    scenario_name = scenario.get("name", "")
    lines.extend([f"## Scenario Details: {scenario_name}", ""])

    scenario_message = scenario.get("message")
    if scenario_message:
        lines.extend(
            _key_value_table(
                "### Scenario Result",
                [
                    ("Status", scenario.get("status", "")),
                    ("Message", scenario_message),
                ],
            )
        )

    requirements = scenario.get("requirements")
    if requirements:
        missing_topics = set(requirements.get("missing_topics", []))
        missing_services = set(requirements.get("missing_services", []))
        conformance_checked = requirements.get("status") != "not_checked"
        required_rows = [
            [
                "Topic",
                name,
                (
                    "not checked"
                    if not conformance_checked
                    else ("failed" if name in missing_topics else "passed")
                ),
            ]
            for name in requirements.get("required_topics", [])
        ]
        required_rows.extend(
            [
                "Service",
                name,
                (
                    "not checked"
                    if not conformance_checked
                    else ("failed" if name in missing_services else "passed")
                ),
            ]
            for name in requirements.get("required_services", [])
        )
        lines.extend(["### Required Interface Conformance", ""])
        lines.extend(
            _key_value_table(
                "#### Matched Requirement Profile",
                [
                    ("Profile", requirements.get("profile_name", "")),
                    ("Launch file", requirements.get("launch_file", "")),
                    (
                        "Effective launch arguments",
                        requirements.get("effective_launch_args", {}),
                    ),
                    ("Matched rules", requirements.get("matched_rules", [])),
                    ("Status", requirements.get("status", "")),
                ],
            )
        )
        lines.extend(
            _markdown_table(
                ["Kind", "Required Interface", "Graph Status"],
                required_rows
                or [["N/A", "No required interfaces resolved", "N/A"]],
            )
        )
        lines.append("")

    lines.extend(["### Topics", ""])
    topics = scenario.get("topics", [])
    if topics:
        lines.extend(
            _markdown_table(
                ["Topic", "Type", "Required", "Check", "Status", "Details"],
                [
                    [
                        item.get("name", ""),
                        item.get("type", ""),
                        _required_label(item),
                        _functional_check_name(item),
                        item.get("status", ""),
                        _functional_result_detail(item),
                    ]
                    for item in topics
                ],
            )
        )
    else:
        lines.extend(
            _markdown_table(
                ["Topic", "Type", "Required", "Check", "Status", "Details"],
                [
                    [
                        "N/A",
                        "N/A",
                        "N/A",
                        "N/A",
                        "N/A",
                        "No topic checks were executed",
                    ]
                ],
            )
        )
    lines.append("")

    lines.extend(["### Services", ""])
    services = scenario.get("services", [])
    if services:
        lines.extend(
            _markdown_table(
                ["Service", "Type", "Required", "Check", "Status", "Details"],
                [
                    [
                        item.get("name", ""),
                        item.get("type", ""),
                        _required_label(item),
                        _functional_check_name(item),
                        item.get("status", ""),
                        _functional_result_detail(item),
                    ]
                    for item in services
                ],
            )
        )
    else:
        lines.extend(
            _markdown_table(
                ["Service", "Type", "Required", "Check", "Status", "Details"],
                [
                    [
                        "N/A",
                        "N/A",
                        "N/A",
                        "N/A",
                        "N/A",
                        "No service checks were executed",
                    ]
                ],
            )
        )
    lines.append("")

    lines.extend(["### Artifacts", ""])
    artifacts = scenario.get("artifacts", [])
    if artifacts:
        lines.extend(
            _markdown_table(
                [
                    "Service",
                    "Type",
                    "Required",
                    "Check",
                    "Status",
                    "Details",
                    "New Files",
                ],
                [
                    [
                        item.get("name", ""),
                        item.get("type", ""),
                        _required_label(item),
                        _functional_check_name(item),
                        item.get("status", ""),
                        _functional_result_detail(item),
                        item.get("new_files", []),
                    ]
                    for item in artifacts
                ],
            )
        )
    else:
        lines.extend(
            _markdown_table(
                [
                    "Service",
                    "Type",
                    "Required",
                    "Check",
                    "Status",
                    "Details",
                    "New Files",
                ],
                [
                    [
                        "N/A",
                        "N/A",
                        "N/A",
                        "N/A",
                        "N/A",
                        "No artifact checks were executed",
                        "N/A",
                    ]
                ],
            )
        )
    lines.append("")

    lines.extend(["### Reboot Recovery", ""])
    default_reboot = {
        "status": "skipped",
        "message": "reboot check was not configured",
    }
    reboot = scenario.get("reboot", default_reboot)
    lines.extend(
        _markdown_table(
            ["Service", "Type", "Required", "Status", "Details"],
            [
                [
                    reboot.get("name", "reboot_device"),
                    reboot.get("type", ""),
                    _required_label(reboot),
                    reboot.get("status", "skipped"),
                    reboot.get("message", ""),
                ]
            ],
        )
    )
    lines.append("")


def build_functional_summary(result: Dict[str, Any]) -> List[str]:
    lines = [
        f"# Functional Test Summary: {result['profile_name']}",
        "",
    ]

    lines.extend(
        _key_value_table(
            "## Overview",
            [
                ("Status", result.get("status", "")),
                ("Camera name", result.get("camera_name", "")),
                ("Launch file", result.get("launch_file", "")),
                (
                    "Requirement profile",
                    result.get("requirement_profile", {}).get("name", "N/A"),
                ),
            ],
        )
    )

    lines.append("## Launch Scenarios")
    lines.append("")
    scenario_rows: List[List[Any]] = []
    for scenario in result.get("scenarios", []):
        topic_counts = summarize_statuses(scenario.get("topics", []))
        service_counts = summarize_statuses(scenario.get("services", []))
        artifact_counts = summarize_statuses(scenario.get("artifacts", []))
        reboot = scenario.get("reboot", {"status": "skipped"})
        scenario_rows.append(
            [
                scenario.get("name", ""),
                scenario.get("status", ""),
                json.dumps(topic_counts, ensure_ascii=False, sort_keys=True),
                json.dumps(service_counts, ensure_ascii=False, sort_keys=True),
                json.dumps(artifact_counts, ensure_ascii=False, sort_keys=True),
                reboot.get("status", "skipped"),
            ]
        )
    if scenario_rows:
        lines.extend(
            _markdown_table(
                ["Scenario", "Status", "Topics", "Services", "Artifacts", "Reboot"],
                scenario_rows,
            )
        )
    else:
        lines.append("| Scenario | Status | Topics | Services | Artifacts | Reboot |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        lines.append("| N/A | N/A | N/A | N/A | N/A | N/A |")
    lines.append("")

    for scenario in result.get("scenarios", []):
        _append_functional_detail_tables(lines, scenario)

    lines.append("## Failures")
    lines.append("")
    failures = collect_failures(result)
    if not failures:
        lines.extend(_markdown_table(["Failure"], [["None"]]))
    else:
        lines.extend(_markdown_table(["Failure"], [[failure] for failure in failures]))
    return lines


def _standard_transport_rows(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    modes = {"cross_process": "Inter-process", "intra_process": "In-process IPC"}
    mode = result["transport_mode"]
    rows = []
    for topic, stats in result.get("transport_summary", {}).items():
        topic_path = topic.strip("/")
        stream, camera = next(
            ((name, topic_path.removesuffix(path).rstrip("/")) for name, path in STREAM_TOPICS.items()
             if topic_path == path or topic_path.endswith(f"/{path}")),
            (topic, ""),
        )
        rows.append({
            "stream": stats.get("stream") or stream,
            "camera_name": stats.get("camera_name") or camera or result.get("camera_name"),
            "phase": modes.get(mode, mode),
            "backend": "CPU",
            "fps": stats.get("avg_fps"),
            "latency_ms": stats.get("latency_avg_ms"),
            "latency_p95_ms": stats.get("latency_p95_ms"),
        })
    return rows


def _transport_latency_table(
    summary: List[Dict[str, Any]],
    stream_config: List[Dict[str, Any]],
    *,
    configured: bool,
    latency_basis: str | None = FRAME_TO_CALLBACK,
) -> List[str]:
    show_camera = configured or len({row["camera_name"] for row in summary if row.get("camera_name")}) > 1
    configs = {config.get("stream"): config for config in stream_config}
    camera_configs = {(config.get("camera") or "", config.get("stream")): config
                      for config in stream_config}
    cloud_formats = {"points": "XYZ", "colored_points": "XYZRGB"}
    phase_names = {"cpu": "CPU (DDS)", "cuda": "CUDA Buffer"}
    rows = []
    for row in summary:
        phase, stream = row["phase"], row["stream"]
        camera = row.get("camera_name")
        if camera:
            config = camera_configs.get((camera, stream), camera_configs.get(("", stream), {}))
        else:
            config = configs.get(stream, {})
        width, height = config.get("width"), config.get("height")
        end_to_end = (row.get("latency_basis") or latency_basis) == FRAME_TO_CALLBACK
        metrics = [
            row.get("fps"),
            row.get("latency_ms") if end_to_end else None,
            row.get("latency_p95_ms") if end_to_end else None,
        ]
        rows.append([
            *([camera] if show_camera else []),
            stream, f"{width} x {height}" if width and height else None,
            cloud_formats.get(stream) or config.get("format"), phase_names.get(phase, phase),
            row.get("backend"),
            *[f"{value:.3f}" if value is not None else "n/a" for value in metrics],
        ])
    headers = [
        *(["Camera"] if show_camera else []),
        "Stream", "Resolution", "Format", "Mode", "Receiver backend", "FREQ[Hz]",
        "LATENCY AVG (ms)", "LATENCY P95 (ms)",
    ]
    return _markdown_table(headers, rows or [["n/a"] * len(headers)])


def build_performance_summary(result: Dict[str, Any]) -> List[str]:
    if "scenarios" in result:
        lines = [f"# Performance Test Summary: {result['profile_name']}", ""]
        host_environment = result.get("environment", {}).get("host", {})
        lines.append("## Test Environment")
        lines.append("")
        lines.append(f"- OS: `{_stringify_markdown_value(host_environment.get('os'))}`")
        lines.append(f"- Kernel: `{_stringify_markdown_value(host_environment.get('kernel'))}`")
        lines.append(
            f"- Architecture: `{_stringify_markdown_value(host_environment.get('architecture'))}`"
        )
        lines.append(
            f"- Logical CPUs: `{_stringify_markdown_value(host_environment.get('logical_cpus'))}`"
        )
        lines.append(
            f"- Total memory (GB): `{_stringify_markdown_value(host_environment.get('total_memory_gb'))}`"
        )
        lines.append(
            f"- ROS distro: `{_stringify_markdown_value(host_environment.get('ros_distro'))}`"
        )
        lines.append("")
        lines.append("## Scenario Summary")
        lines.append("")
        scenario_rows: List[List[Any]] = []
        for scenario in result.get("scenarios", []):
            scenario_rows.append(
                [
                    scenario.get("scenario_name", ""),
                    scenario.get("status", ""),
                    scenario.get("duration_seconds", 0.0),
                    _format_stream_config_summary(scenario.get("stream_config", [])),
                    scenario.get("scenario_description", ""),
                    scenario.get("result_dir", ""),
                ]
            )
        if scenario_rows:
            lines.extend(
                _markdown_table(
                    [
                        "Scenario",
                        "Status",
                        "Duration Seconds",
                        "Stream Configuration",
                        "Description",
                        "Result Directory",
                    ],
                    scenario_rows,
                )
            )
        else:
            lines.extend(
                _markdown_table(
                    [
                        "Scenario",
                        "Status",
                        "Duration Seconds",
                        "Stream Configuration",
                        "Description",
                        "Result Directory",
                    ],
                    [["N/A", "N/A", "N/A", "N/A", "N/A", "N/A"]],
                )
            )
        return lines

    environment = result.get("environment", {})
    host_environment = environment.get("host", {})
    camera_environment = environment.get("camera", {})
    camera_environments = environment.get("cameras", {})
    resource_attribution = environment.get("resource_attribution", {})
    launch_args = camera_environment.get("launch_args", {})
    if not launch_args:
        launch_args = result.get("launch_args", {})

    lines = [
        f"# Performance Test Summary: {result['profile_name']}"
        + (
            f" ({result['scenario_name']})"
            if result.get("scenario_name")
            else ""
        ),
        "",
    ]

    lines.append("## Test Environment")
    lines.append("")
    lines.append(f"- OS: `{_stringify_markdown_value(host_environment.get('os'))}`")
    lines.append(f"- Kernel: `{_stringify_markdown_value(host_environment.get('kernel'))}`")
    lines.append(
        f"- Architecture: `{_stringify_markdown_value(host_environment.get('architecture'))}`"
    )
    lines.append(
        f"- Logical CPUs: `{_stringify_markdown_value(host_environment.get('logical_cpus'))}`"
    )
    lines.append(
        f"- Total memory (GB): `{_stringify_markdown_value(host_environment.get('total_memory_gb'))}`"
    )
    lines.append(
        f"- ROS distro: `{_stringify_markdown_value(host_environment.get('ros_distro'))}`"
    )
    if camera_environments:
        lines.append(f"- Cameras: `{_stringify_markdown_value(result.get('camera_names'))}`")
        lines.append(
            f"- Resource mode: `{_stringify_markdown_value(result.get('resource_mode'))}`"
        )
        if resource_attribution:
            per_camera = resource_attribution.get("per_camera_cpu_ram")
            lines.append(
                f"- Per-camera CPU/RAM: `{_stringify_markdown_value(per_camera)}`"
            )
            if not per_camera:
                lines.append(
                    "- Resource attribution note: cameras are loaded into a shared component container."
                )
    else:
        lines.append(
            f"- Camera model: `{_stringify_markdown_value(camera_environment.get('camera_model'))}`"
        )
        lines.append(
            f"- ob_sdk_version: `{_stringify_markdown_value(camera_environment.get('ob_sdk_version'))}`"
        )
        lines.append(
            f"- ros_sdk_version: `{_stringify_markdown_value(camera_environment.get('ros_sdk_version'))}`"
        )
        lines.append(
            f"- Firmware version: `{_stringify_markdown_value(camera_environment.get('firmware_version'))}`"
        )
    lines.append("")

    if camera_environments:
        lines.append("## Cameras")
        lines.append("")
        camera_rows: List[List[Any]] = []
        for camera_name, camera_payload in camera_environments.items():
            camera_rows.append(
                [
                    camera_name,
                    camera_payload.get("camera_model", ""),
                    camera_payload.get("serial_number", ""),
                    camera_payload.get("firmware_version", ""),
                    camera_payload.get("ob_sdk_version", ""),
                    camera_payload.get("ros_sdk_version", ""),
                ]
            )
        lines.extend(
            _markdown_table(
                [
                    "Camera",
                    "Model",
                    "Serial Number",
                    "Firmware",
                    "OB SDK",
                    "ROS SDK",
                ],
                camera_rows,
            )
        )
        lines.append("")

    if launch_args:
        lines.append("## Camera Configuration")
        lines.append("")
        for key in sorted(launch_args):
            lines.append(f"- {key}: `{_stringify_markdown_value(launch_args[key])}`")
        lines.append(
            f"- Other parameters: keep the default values defined by the startup launch `{_stringify_markdown_value(result.get('launch_file'))}`"
        )
        lines.append("")

    stream_config = result.get("stream_config", [])
    if stream_config:
        lines.append("## Stream Configuration")
        lines.append("")
        stream_rows: List[List[Any]] = []
        for stream in stream_config:
            stream_rows.append(
                [
                    stream.get("camera", ""),
                    stream.get("label") or stream.get("stream", ""),
                    stream.get("width", ""),
                    stream.get("height", ""),
                    stream.get("fps", ""),
                    stream.get("format", ""),
                ]
            )
        lines.extend(
            _markdown_table(
                ["Camera", "Stream", "Width", "Height", "FPS", "Format"],
                stream_rows,
            )
        )
        lines.append("")

    frame_timestamps = result.get("frame_timestamps", {})
    if frame_timestamps:
        lines.append("## Frame Timestamps")
        lines.append("")
        lines.append(
            f"- Receiver recording: `{_stringify_markdown_value(frame_timestamps.get('enabled'))}`"
        )
        if frame_timestamps.get("enabled"):
            lines.append(
                f"- Receiver output directory: `{_stringify_markdown_value(frame_timestamps.get('output_dir'))}`"
            )
            lines.append(
                f"- Flush every rows: `{_stringify_markdown_value(frame_timestamps.get('flush_every_rows'))}`"
            )
        if frame_timestamps.get("driver_csv"):
            lines.append(
                f"- Driver CSV: `{_stringify_markdown_value(frame_timestamps.get('driver_csv'))}`"
            )
        lines.append("")

    if result.get("transport_receiver") == "gpu":
        lines.extend(["## GPU Transport Latency", ""])
        lines.append(f"- Driver GPU backend: `{result.get('gpu_backend', 'N/A')}`")
        if result.get("duration_seconds") is not None:
            lines.append(f"- Test duration: {result['duration_seconds']:g} s")
        lines.extend(["- Latency basis: Frame header timestamp to subscription callback", ""])
        summary = result.get("gpu_transport_summary", [])
        lines.extend(_transport_latency_table(
            summary, stream_config,
            configured=bool(result.get("transport_camera_config")),
            latency_basis=gpu_latency_basis(result.get("gpu_backend"), summary),
        ))
        lines.append("")
    elif result.get("transport_mode"):
        lines.extend(["## Transport Latency", ""])
        lines.append(f"- Transport: `{result['transport_mode']}`")
        if result.get("transport_reliability"):
            lines.append(f"- Subscription QoS: `{result['transport_reliability']}`, KEEP_LAST(1)")
        if "warmup_frames" in result and "warmup_timeout_sec" in result:
            lines.append(
                f"- Warmup: {result['warmup_frames']} frames per stream, "
                f"timeout {result['warmup_timeout_sec']:g} s"
            )
        lines.append("- Latency basis: frame header timestamp to subscriber callback on the same host")
        lines.append(f"- Driver package: `{_stringify_markdown_value(environment.get('driver_share'))}`")
        for library in environment.get("loaded_sdk", []):
            lines.append(f"- Loaded SDK: `{library['path']}`. SHA-256: `{library['sha256'] or 'N/A'}`")
        lines.append("")
        lines.extend(_transport_latency_table(
            _standard_transport_rows(result), stream_config,
            configured=bool(result.get("transport_camera_config")),
        ))
        lines.append("")
    else:
        lines.append("## Topic FPS")
        lines.append("")
        fps_rows: List[List[Any]] = []
        for topic_name, topic_summary in result.get("fps_summary", {}).items():
            fps_rows.append(
                [
                    topic_name,
                    f"{topic_summary.get('ideal_fps', 0.0):.2f}",
                    f"{topic_summary.get('current_fps', 0.0):.2f}",
                    f"{topic_summary.get('avg_fps', 0.0):.2f}",
                    topic_summary.get("dropped_frames", 0),
                    f"{topic_summary.get('drop_rate', 0.0) * 100.0:.3f}%",
                ]
            )
        if fps_rows:
            lines.extend(
                _markdown_table(
                    ["Topic", "Ideal FPS", "Current FPS", "Average FPS", "Dropped Frames", "Drop Rate"],
                    fps_rows,
                )
            )
        else:
            lines.extend(
                _markdown_table(
                    ["Topic", "Ideal FPS", "Current FPS", "Average FPS", "Dropped Frames", "Drop Rate"],
                    [["N/A", "N/A", "N/A", "N/A", "N/A", "N/A"]],
                )
            )
        lines.append("")

    system = result.get("system_summary", {})
    transport_test = bool(result.get("transport_mode"))
    lines.append("## Test Process Tree Usage" if transport_test else "## Camera Process Tree Usage")
    lines.append("")
    if transport_test and not system:
        lines.append("No process resource samples.")
    elif any(isinstance(value, dict) for value in system.values()):
        system_rows: List[List[Any]] = []
        for scope_name, payload in system.items():
            system_rows.append(
                [
                    scope_name,
                    f"{payload.get('avg_cpu_percent', 0.0):.2f}",
                    f"{payload.get('max_cpu_percent', 0.0):.2f}",
                    f"{payload.get('avg_memory_rss_mb', 0.0):.2f}",
                    f"{payload.get('max_memory_rss_mb', 0.0):.2f}",
                ]
            )
        lines.extend(
            _markdown_table(
                [
                    "Scope",
                    "Avg CPU (%)",
                    "Max CPU (%)",
                    "Avg RAM (MB)",
                    "Max RAM (MB)",
                ],
                system_rows,
            )
        )
    else:
        system_rows = [
            [
                "CPU Usage (%)",
                f"{system.get('avg_cpu_percent', 0.0):.2f}",
                f"{system.get('min_cpu_percent', 0.0):.2f}",
                f"{system.get('max_cpu_percent', 0.0):.2f}",
            ],
            [
                "RAM Usage (MB)",
                f"{system.get('avg_memory_rss_mb', 0.0):.2f}",
                f"{system.get('min_memory_rss_mb', 0.0):.2f}",
                f"{system.get('max_memory_rss_mb', 0.0):.2f}",
            ],
        ]
        gpu_coverage = []
        if transport_test:
            for scope, label, key in (
                ("process", "GPU SM Usage, Test Processes (%)", "gpu_percent"),
                ("device", "GPU Usage, Whole Device (%)", "device_gpu_percent"),
            ):
                if f"avg_{key}" in system:
                    system_rows.append([label, *[f"{system[f'{stat}_{key}']:.2f}" for stat in ("avg", "min", "max")]])
                    if f"{scope}_gpu_sample_count" in system:
                        gpu_coverage.append((scope, system[f"{scope}_gpu_sample_count"]))
            if "avg_gpu_percent" not in system and "avg_device_gpu_percent" not in system:
                system_rows.append(["GPU Usage (%)", "N/A", "N/A", "N/A"])
        lines.extend(_markdown_table(["Metric", "Average", "Minimum", "Maximum"], system_rows))
        if system.get("gpu_poll_count"):
            total = system["gpu_poll_count"]
            coverage = ", ".join(f"{scope} {count}/{total}" for scope, count in gpu_coverage) or f"0/{total}"
            lines.extend(["", f"Valid GPU samples ({coverage})"])
    return lines


def collect_failures(result: Dict[str, Any]) -> List[str]:
    failures: List[str] = []
    if result.get("preflight_error"):
        failures.append(f"preflight: {result['preflight_error']}")
    for scenario in result.get("scenarios", []):
        if scenario.get("status") == "failed" and scenario.get("message"):
            failures.append(
                f"{scenario.get('name', 'scenario')}: {scenario['message']}"
            )
        for item in (
            scenario.get("topics", [])
            + scenario.get("services", [])
            + scenario.get("artifacts", [])
        ):
            if item.get("status") == "failed":
                failures.append(
                    f"{scenario['name']}::{item['name']}: {item.get('message', 'failed')}"
                )
        reboot = scenario.get("reboot", {})
        if reboot.get("status") == "failed":
            failures.append(
                f"{scenario['name']}::reboot: {reboot.get('message', 'failed')}"
            )
    return failures
