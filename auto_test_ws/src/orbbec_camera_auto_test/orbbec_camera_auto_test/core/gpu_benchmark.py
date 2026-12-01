"""Driver capabilities and result fields for the GPU transport test."""

import math
import re
import subprocess
from pathlib import Path


GPU_BACKENDS = {"NITROS_GXF", "NITROS_BUFFER", "CUDA_BUFFER"}
GPU_STREAMS = {
    "color": "enable_color",
    "depth": "enable_depth",
    "left_ir": "enable_left_ir",
    "right_ir": "enable_right_ir",
    "points": "enable_point_cloud",
    "colored_points": "enable_colored_point_cloud",
}
GPU_PROGRESS_FILE = "gpu_transport_progress.json"
FRAME_TO_CALLBACK = "frame_to_callback"
PUBLISH_TO_GPU = "publish_to_gpu"


def camera_launch_options(launch_file, env):
    command = ["ros2", "launch"]
    if isinstance(launch_file, Path):
        command.append(str(launch_file))
    else:
        command.extend(("orbbec_camera", launch_file))
    process = subprocess.run(
        [*command, "--show-args"],
        env=env, capture_output=True, text=True, timeout=10,
    )
    if process.returncode:
        raise ValueError(f"Could not read arguments for {launch_file}")
    blocks = re.split(r"(?m)^ +['\"]([\w]+)['\"]:\s*$", process.stdout)
    defaults = {}
    for name, description in zip(blocks[1::2], blocks[2::2]):
        value = re.search(r"\(default: ['\"](.*?)['\"]\)", description)
        defaults[name] = value[1] if value else None
    return defaults


def driver_gpu_backend(camera_share):
    resources = camera_share.parent / "ament_index" / "resource_index"
    marker = resources / "orbbec_gpu_backend" / "orbbec_camera"
    return marker.read_text(encoding="utf-8").strip() if marker.is_file() else "NONE"


def gpu_launch_problem(backend, arguments):
    if backend not in GPU_BACKENDS:
        return f"The selected driver has no supported GPU backend ({backend})"
    if "enable_gpu_transport" not in arguments:
        return "The selected camera launch does not expose enable_gpu_transport"
    if not {"component_container_name", "use_intra_process_comms"} <= arguments.keys():
        return f"{backend} requires a camera launch with component_container_name and use_intra_process_comms"
    return ""


def number(value):
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def gpu_sampling_complete(row):
    if (not row.get("complete") or row.get("latency_basis") != FRAME_TO_CALLBACK
            or row.get("latency_ms") is None or row.get("latency_p95_ms") is None
            or row.get("read_errors") or row.get("cpu_fallback_frames")
            or row.get("delivery_mismatches")):
        return False
    fps, gap = row.get("fps"), row.get("longest_gap_sec")
    frames = row["samples"]
    latency_samples = frames - row.get("invalid_stamps", 0)
    return (fps is not None and fps >= 1.0 and gap is not None and gap <= 2.0
            and latency_samples >= max(2, 0.95 * frames))


def gpu_latency_basis(backend, rows):
    basis = next((row["latency_basis"] for row in rows if row.get("latency_basis")), None)
    if basis:
        return basis
    if backend in ("NITROS_GXF", "NITROS_BUFFER"):
        return FRAME_TO_CALLBACK
    return PUBLISH_TO_GPU if rows and backend == "CUDA_BUFFER" else None


def group_gpu_rows(rows):
    streams = {}
    for row in rows:
        streams.setdefault((row.get("camera_name"), row["stream"]), []).append(row)
    return [row for stream_rows in streams.values() for row in stream_rows]
