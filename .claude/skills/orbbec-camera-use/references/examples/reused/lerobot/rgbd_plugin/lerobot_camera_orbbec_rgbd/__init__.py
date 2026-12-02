"""Example RGB-D camera adapter for Orbbec cameras on LeRobot.

This module is an *example adapter maintained in this repository*. It is not a
vendor-official Orbbec plugin and is not published as one.

It implements the real LeRobot ``Camera`` interface (LeRobot 0.6.1 and the
frozen 0.6.2 snapshot) and, on 0.6.2 where the structural ``DepthCamera``
protocol exists, the protocol members ``use_depth`` and ``read_latest_depth``.

Camera instances are normally created by the official
``lerobot.cameras.utils.make_cameras_from_configs`` through
``make_device_from_device_class``: the config class is registered under the
choice name ``orbbec_rgbd`` and the device class derives from the config class
name (``OrbbecRGBDCameraConfig`` -> ``OrbbecRGBDCamera``).

Public surface
--------------
- ``OrbbecRGBDCameraConfig``: explicit transport (``usb``/``ethernet``),
  serial, expected model, width/height/fps, and for Ethernet ``ip_address``.
  There are no default profiles.
- ``OrbbecRGBDCamera``:
  - ``read()`` / ``async_read(timeout_ms)``: return the latest unconsumed RGB
    frame, ``uint8`` array of shape ``(H, W, 3)``.
  - ``read_depth()``: return the latest unconsumed millimeter depth, ``uint16``
    array of shape ``(H, W, 1)`` (0 = invalid).
  - ``read_latest()`` / ``read_latest_depth(max_age_ms=500)``: peek at the
    most recent unmodified pair without consuming it; TimeoutError if older
    than ``max_age_ms``.
  - ``snapshot(max_age_ms=500)``: atomically return a dict bound to one frame
    set:
      ``rgb`` (HxWx3 uint8),
      ``depth_mm`` (HxWx1 uint16, aligned when D2C is enabled),
      ``raw_depth`` (HxW uint16 native SDK depth units, unchanged by the SDK),
      ``depth_scale_mm`` (float, depth units -> millimeters of the pre-alignment
      native depth; millimetres = value * scale),
      ``aligned_depth_raw`` (only when D2C is enabled: HxW uint16 in output
      depth units, i.e. after the SDK alignment step),
      ``metadata`` (nested dict),
      ``calibration`` (nested dict with intrin/extrin read from the SDK once
      per session; ``None`` if the SDK failed to provide it, with
      ``metadata['calibration_error']`` set).
    All arrays and nested metadata are deep copies; mutating them does not
    affect the cache.
  - ``identity`` after ``connect``: device info read back from the SDK.
  - ``statistics``: counters (received/published pairs, invalid/mm overflow,
    alignment failures, dropped frame sets, callback errors).

Safety and honesty notes
------------------------
- ``pyorbbecsdk`` is imported lazily, only inside ``connect()`` and
  ``find_cameras()`` (device operations). Importing this module, constructing
  the config or camera, or using the official factory never imports the SDK.
- Ethernet requires an explicit, valid ``ip_address``; it is compared to the
  IP reported by the connected device. The loopback address and the unspecified
  address are rejected. Network discovery retries within an explicit timeout.
- USB always calls ``Context.enable_net_device_enumeration(False)`` before any
  query, so no network discovery happens for USB. The connected device's
  connection type must be USB.
- The serial number, exact model name, connection type
  and (Ethernet) IP must all match. There is no hard-coded model and no
  "first enumerated device" fallback.
- The requested width/height/fps are looked up in the SDK's public stream
  profile lists (explicit color transport format, ``DEPTH_SENSOR`` + ``Y16``).
  RGB is the output format; native BGR and supported YUV/MJPG profiles are
  converted without silently changing the requested dimensions or frame rate.
  Unsupported combinations are rejected before the stream starts.
- Overflows when converting to millimetres (result > 65535) become 0 and are
  counted; values are never saturated to a fake valid distance. NaN/Inf,
  non-finite or non-positive depth scale, and native raw 0 are invalid.
- D2C alignment uses ``AlignFilter(COLOR_STREAM)``,
  ``set_match_target_resolution(True)`` and
  ``set_config_value('TargetDistortion', 1.0)``. It is an SDK calibration
  projection, not an image resize.
- Timestamps are per-device SDK timestamps. No cross-device synchronization is
  implied.
- ``__del__`` intentionally does not disconnect. Stopping an SDK stream from a
  garbage-collection context races with the SDK callback thread. Call
  ``disconnect()`` or use the camera as a context manager.

Requires: LeRobot with ``lerobot.cameras.camera``/``configs`` (0.6.1 or the
0.6.2 snapshot), NumPy, and Orbbec SDK Python bindings (``pyorbbecsdk``) at
connect time.
"""

from __future__ import annotations

import dataclasses
import ipaddress
import math
import threading
import time
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

__all__ = ["OrbbecRGBDCameraConfig", "OrbbecRGBDCamera", "OrbbecCameraError", "OrbbecNotSupportedError"]

# Both 0.6.1 and the frozen 0.6.2 snapshot provide these modules.
from lerobot.cameras.camera import Camera
from lerobot.cameras.configs import CameraConfig

DEPTH_SENSOR_PROFILE = "COLOR+DEPTH"

_ERROR_BUFFER_LIMIT = 8


class OrbbecCameraError(RuntimeError):
    """Raised for device/transport/stream errors."""


class OrbbecNotSupportedError(OrbbecCameraError):
    """Raised when the requested transport/profile is not supported by the device/SDK."""


def _import_sdk():
    """Import pyorbbecsdk lazily; only call from real device operations."""
    import pyorbbecsdk  # noqa: PLC0415 - intentional lazy import

    return pyorbbecsdk


def _public_identity(identity: dict[str, Any]) -> dict[str, Any]:
    return {k: identity.get(k) for k in ("serial", "name", "connection_type", "ip_address")}


def _parse_ipv4(value: str) -> ipaddress.IPv4Address:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("ip_address must be a non-empty string")
    text = value
    if text != text.strip():
        raise ValueError("ip_address must not contain surrounding whitespace")
    if "/" in text:
        raise ValueError("ip_address must not contain a prefix length")
    try:
        addr = ipaddress.IPv4Address(text)
    except ValueError as exc:
        raise ValueError(f"ip_address is not a valid IPv4 address: {value!r}") from exc
    if addr.is_loopback or addr.is_unspecified or addr.is_multicast or addr.is_reserved:
        raise ValueError(f"ip_address must be a unicast device address, got {addr}")
    return addr


@CameraConfig.register_subclass("orbbec_rgbd")
@dataclass(kw_only=True)
class OrbbecRGBDCameraConfig(CameraConfig):
    """Explicit configuration for the example Orbbec RGB-D adapter.

    Fields inherited from ``CameraConfig``: ``width``, ``height``, ``fps``.
    All of them are required here (no default profile).
    """

    transport: Literal["usb", "ethernet"]
    serial: str
    expected_model: str
    width: int
    height: int
    fps: int
    color_format: str = "RGB"
    ip_address: str | None = None
    enumeration_timeout_ms: int = 8000
    enable_d2c: bool = False
    """Depth-to-color alignment (AlignFilter to COLOR_STREAM)."""

    def __post_init__(self) -> None:
        if self.color_format not in ("RGB", "BGR", "MJPG", "YUYV", "UYVY", "I420", "NV12", "NV21"):
            raise ValueError("unsupported color transport format")
        if self.transport not in ("usb", "ethernet"):
            raise ValueError(f"transport must be 'usb' or 'ethernet', got {self.transport!r}")
        if not isinstance(self.serial, str) or not self.serial.strip():
            raise ValueError("serial must be a non-empty string")
        if not isinstance(self.expected_model, str) or not self.expected_model.strip():
            raise ValueError("expected_model must be a non-empty string")
        for name in ("width", "height", "fps"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive int without a default, got {value!r}")
        if type(self.enumeration_timeout_ms) is not int or self.enumeration_timeout_ms < 0:
            raise ValueError("enumeration_timeout_ms must be a non-negative integer")
        if not isinstance(self.enable_d2c, bool):
            raise ValueError("enable_d2c must be a bool")
        if self.transport == "ethernet":
            if self.ip_address is None:
                raise ValueError("transport='ethernet' requires an explicit ip_address")
            _parse_ipv4(self.ip_address)
        elif self.ip_address is not None:
            raise ValueError("ip_address is only valid with transport='ethernet'")


@dataclass(frozen=True)
class _Profile:
    width: int
    height: int
    fps: int
    format_name: str
    profile: Any

    def describe(self) -> dict[str, Any]:
        return {"width": self.width, "height": self.height, "fps": self.fps, "format": self.format_name}


class OrbbecRGBDCamera(Camera):
    """Synchronized RGB + Y16 depth camera for Orbbec devices via pyorbbecsdk."""

    use_depth: bool = True

    def __init__(self, config: OrbbecRGBDCameraConfig):
        if not isinstance(config, OrbbecRGBDCameraConfig):
            raise TypeError(f"expected OrbbecRGBDCameraConfig, got {type(config).__name__}")
        super().__init__(config)
        self.config = config
        self._lock = threading.Condition()
        self._closed = threading.Event()  # set on disconnect; wakes all waiters
        self._pipeline = None
        self._device = None
        self._context = None
        self._align_filter = None
        self._color_converter = None
        self._color_profile: _Profile | None = None
        self._depth_profile: _Profile | None = None
        self._session = 0  # bumped for every connect attempt; stale callbacks are rejected
        self._latest: dict[str, Any] | None = None
        self._sequence = 0
        self._consumed_rgb = 0
        self._consumed_depth = 0
        self._last_error: str | None = None
        self._identity: dict[str, Any] | None = None
        self._calibration_lock = threading.Lock()
        self.identity: dict[str, Any] | None = None
        self.statistics: dict[str, int] = self._fresh_statistics()
        self._reset_session_state()

    # ------------------------------------------------------------------ state
    @staticmethod
    def _fresh_statistics() -> dict[str, int]:
        return {
            "received_framesets": 0,
            "published_framesets": 0,
            "incomplete_framesets": 0,
            "alignment_failures": 0,
            "callback_errors": 0,
            "invalid_depth_samples": 0,
            "depth_mm_overflow_samples": 0,
            "dropped": 0,
        }

    def _reset_session_state(self) -> None:
        self._latest = None
        self._cached_snapshot = None  # pre-deep-copied snapshot of _latest
        self._sequence = 0
        self._consumed_rgb = 0
        self._consumed_depth = 0
        self._last_error = None
        self._identity = None
        self._calibration = None
        self.identity = None
        self._color_profile = None
        self._depth_profile = None

    @property
    def is_connected(self) -> bool:
        return self._pipeline is not None

    def _require_connected(self) -> None:
        if not self.is_connected:
            raise OrbbecCameraError("Orbbec camera is not connected")

    # ----------------------------------------------------------- discovery
    @staticmethod
    def find_cameras(*, enable_net_device_enumeration: bool = False) -> list[dict[str, Any]]:
        """List devices through the SDK.

        Network enumeration is disabled unless explicitly requested, so this
        call does not probe the network by default.
        """
        ob = _import_sdk()
        ctx = ob.Context()
        ctx.enable_net_device_enumeration(bool(enable_net_device_enumeration))
        devices = ctx.query_devices()
        found = []
        for i in range(devices.get_count()):
            found.append(OrbbecRGBDCamera._listed_identity(devices, i))
        return found

    @staticmethod
    def _listed_identity(devices, index: int) -> dict[str, Any]:
        """Read discovery metadata without opening any camera handle."""
        connection = devices.get_device_connection_type_by_index(index)
        return {
            "serial": devices.get_device_serial_number_by_index(index),
            "name": devices.get_device_name_by_index(index),
            "connection_type": connection,
            # The SDK IP accessor is not defined for USB entries on all versions.
            "ip_address": (devices.get_device_ip_address_by_index(index)
                           if (connection or "").upper() == "ETHERNET" else ""),
        }

    # ----------------------------------------------------------- lifecycle
    def connect(self, warmup: bool = True) -> None:
        if self.is_connected:
            raise OrbbecCameraError("Orbbec camera is already connected")
        with self._lock:
            self._session += 1
            session = self._session
            self._reset_session_state()
            self.statistics = self._fresh_statistics()
            self._closed.clear()
        try:
            self._open(session)
            if warmup:
                self.async_read(timeout_ms=5000)
        except BaseException as original:
            try:
                self._teardown()
            except Exception as cleanup_error:
                original.add_note(f"Cleanup also failed: {cleanup_error}")
            with self._lock:
                if self._last_error is None:
                    self._last_error = "connect failed"
            with self._lock:
                self._latest = None
                self._cached_snapshot = None
                self._identity = None
                self.identity = None
                self._closed.set()
                self._lock.notify_all()
            raise

    def _open(self, session: int) -> None:
        ob = _import_sdk()
        cfg = self.config
        ctx = ob.Context()
        self._context = ctx
        if cfg.transport == "usb":
            # Explicitly no network device discovery for USB.
            ctx.enable_net_device_enumeration(False)
        else:
            ctx.enable_net_device_enumeration(True)
        device = None
        deadline = time.monotonic() + cfg.enumeration_timeout_ms / 1000
        while True:
            devices = ctx.query_devices()
            for i in range(devices.get_count()):
                listed = self._listed_identity(devices, i)
                if not self._matches(listed):
                    continue
                candidate = devices.get_device_by_index(i)
                identity = self._read_identity(candidate.get_device_info(), ob)
                if self._matches(identity):
                    device = candidate
                    self._identity = identity
                    break
            if device is not None or cfg.transport == "usb" or time.monotonic() >= deadline:
                break
            time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))
        if device is None:
            raise OrbbecCameraError(
                f"no {cfg.transport} device matching model {cfg.expected_model!r} and serial {cfg.serial!r}"
                + (f" at {cfg.ip_address}" if cfg.transport == "ethernet" else "")
            )
        self.identity = dict(self._identity)
        self._device = device
        self._check_sdk_version(ob, self.identity)

        pipeline = ob.Pipeline(device)
        color_format = getattr(ob.OBFormat, cfg.color_format)
        color = self._select_profile(ob, pipeline, ob.OBSensorType.COLOR_SENSOR, color_format)
        depth = self._select_profile(ob, pipeline, ob.OBSensorType.DEPTH_SENSOR, ob.OBFormat.Y16)
        sdk_cfg = ob.Config()
        sdk_cfg.enable_stream(color.profile)
        sdk_cfg.enable_stream(depth.profile)
        sdk_cfg.set_frame_aggregate_output_mode(ob.OBFrameAggregateOutputMode.FULL_FRAME_REQUIRE)
        self._color_converter = None
        if cfg.color_format not in ("RGB", "BGR"):
            self._color_converter = ob.FormatConvertFilter()
            self._color_converter.set_format_convert_format(getattr(ob.OBConvertFormat, cfg.color_format + "_TO_RGB888"))
        align = None
        if cfg.enable_d2c:
            align = ob.AlignFilter(ob.OBStreamType.COLOR_STREAM)
            align.set_match_target_resolution(True)
            align.set_config_value("TargetDistortion", 1.0)
        self._align_filter = align
        self._color_profile = color
        self._depth_profile = depth
        # Register before starting: if start() fails part-way, teardown still stops it.
        self._pipeline = pipeline
        pipeline.enable_frame_sync()
        pipeline.start(sdk_cfg, lambda frames: self._on_framesets(session, frames))

    def _read_identity(self, info, ob) -> dict[str, Any]:
        get = lambda name: getattr(info, name, lambda: "")()  # noqa: E731
        try:
            sdk_version = ob.get_version()
        except Exception:  # pragma: no cover - version helper is optional
            sdk_version = ""
        return {
            "serial": get("get_serial_number"),
            "name": get("get_name"),
            "firmware": get("get_firmware_version"),
            "hardware": get("get_hardware_version"),
            "connection_type": get("get_connection_type"),
            "ip_address": (get("get_device_ip_address")
                           if (get("get_connection_type") or "").upper() == "ETHERNET" else ""),
            "sdk_version": sdk_version,
        }

    def _matches(self, identity: dict[str, Any]) -> bool:
        cfg = self.config
        if identity.get("serial") != cfg.serial:
            return False
        if cfg.expected_model != (identity.get("name") or "").strip():
            return False
        conn = identity.get("connection_type") or ""
        if cfg.transport == "usb":
            if not conn.upper().startswith("USB"):
                return False
        else:
            if conn.upper() != "ETHERNET":
                return False
            if str(identity.get("ip_address") or "").strip() != _parse_ipv4(cfg.ip_address).compressed:
                return False
        return True

    @staticmethod
    def _check_sdk_version(ob, identity: dict[str, Any]) -> None:
        """Best-effort guard: the device's minimum SDK must not exceed the SDK in use."""
        minimum = identity.get("minimum_sdk_version")
        current = identity.get("sdk_version")
        if not minimum or not current:
            return
        try:
            parse = lambda v: tuple(int(p) for p in str(v).split(".")[:3])  # noqa: E731
            if parse(minimum) > parse(current):
                raise OrbbecCameraError(
                    f"device requires SDK >= {minimum}, installed {current}"
                )
        except ValueError:
            return

    def _select_profile(self, ob, pipeline, sensor_type, fmt) -> _Profile:
        cfg = self.config
        try:
            profiles = pipeline.get_stream_profile_list(sensor_type)
        except Exception as exc:
            raise OrbbecNotSupportedError(f"cannot list profiles for sensor {sensor_type}: {exc}") from exc
        try:
            profile = profiles.get_video_stream_profile(cfg.width, cfg.height, fmt, cfg.fps)
        except Exception as exc:  # malformed list from a mock/driver
            raise OrbbecNotSupportedError(str(exc)) from exc
        if profile is None:
            available = []
            for i in range(profiles.get_count()):
                try:
                    v = profiles.get_stream_profile_by_index(i).as_video_stream_profile()
                    available.append(
                        f"{v.get_width()}x{v.get_height()}@{v.get_fps()}:{v.get_format()}"
                    )
                except Exception:  # pragma: no cover - non-video entries
                    continue
            raise OrbbecNotSupportedError(
                f"profile {cfg.width}x{cfg.height}@{cfg.fps} {getattr(fmt, 'name', fmt)} not supported "
                f"by sensor {getattr(sensor_type, 'name', sensor_type)}; available: {available}"
            )
        video = profile.as_video_stream_profile() if hasattr(profile, "as_video_stream_profile") else profile
        actual = (video.get_width(), video.get_height(), video.get_fps(), video.get_format())
        expected_fmt = fmt
        if actual[0] != cfg.width or actual[1] != cfg.height or actual[2] != cfg.fps or actual[3] != expected_fmt:
            raise OrbbecNotSupportedError(f"SDK returned profile {actual} that differs from the request")
        format_name = getattr(video.get_format(), "name", str(video.get_format()))
        return _Profile(cfg.width, cfg.height, cfg.fps, format_name, video)

    def disconnect(self) -> None:
        try:
            self._teardown()
        finally:
            with self._lock:
                self._latest = None
                self._cached_snapshot = None
                self._closed.set()
                self._lock.notify_all()

    def _teardown(self) -> None:
        pipeline = self._pipeline
        self._pipeline = None
        self._device = None
        self._context = None
        self._align_filter = None
        self._color_converter = None
        try:
            if pipeline is not None:
                pipeline.stop()
        finally:
            # Wake any thread blocked in read()/async_read() immediately.
            with self._lock:
                self._closed.set()
                self._lock.notify_all()

    # ------------------------------------------------------------ callback
    def _on_framesets(self, session: int, framesets) -> None:
        with self._lock:
            if session != self._session or self._closed.is_set() or self._pipeline is None:
                return  # stale callback from an older session
            self.statistics["received_framesets"] += 1
        split = getattr(framesets, "get_frame_sets", None)
        items = list(split()) if split is not None else [framesets]
        for frameset in items:
            try:
                self._process_frameset(session, frameset)
            except BaseException as exc:  # noqa: BLE001 - report and wake readers
                self._fail(session, f"{type(exc).__name__}: {exc}")
                return

    def _fail(self, session: int, message: str) -> None:
        with self._lock:
            if session != self._session:
                return
            self.statistics["callback_errors"] += 1
            self._last_error = message
            # Never keep a previous frame readable as if it were a new success.
            self._latest = None
            self._cached_snapshot = None
            self._closed.set()
            self._lock.notify_all()

    def _process_frameset(self, session: int, frameset) -> None:
        color = frameset.get_color_frame()
        depth = frameset.get_depth_frame()
        if color is None or depth is None:
            with self._lock:
                if session != self._session:
                    return
                self.statistics["incomplete_framesets"] += 1
            raise OrbbecCameraError(
                "frame set missing color or depth frame; no RGB-D pair published"
                f" (incomplete: {self.statistics['incomplete_framesets']})"
            )
        rgb = self._decode_rgb(color)
        raw_depth, native_scale = self._decode_depth(depth)
        output_raw = raw_depth
        output_scale = native_scale
        input_index = depth.get_index()
        if self._align_filter is not None:
            aligned_frame = self._align_filter.process(frameset)
            aligned_set = aligned_frame.as_frame_set() if aligned_frame is not None else None
            aligned_depth = aligned_set.get_depth_frame() if aligned_set is not None else None
            if aligned_depth is None:
                with self._lock:
                    if session != self._session:
                        return
                    self.statistics["alignment_failures"] += 1
                raise OrbbecCameraError("SDK alignment produced no depth frame; frame set dropped")
            output_raw, output_scale = self._decode_depth(aligned_depth)
            if output_raw.shape != raw_depth.shape:
                raise OrbbecCameraError(
                    f"aligned depth shape {output_raw.shape} differs from native {raw_depth.shape}"
                )
            if aligned_depth.get_index() != input_index:
                raise OrbbecCameraError("aligned depth index differs from input depth frame")
        depth_mm, invalid, overflow = self._to_mm(output_raw, output_scale)
        calibration, calibration_error = self._calibration_or_error(
            color, depth, aligned_depth if self._align_filter else None
        )
        if calibration is None:
            with self._lock:
                if session != self._session:
                    return
                self.statistics["callback_errors"] += 1
                self._last_error = calibration_error
                self._latest = None
                self._cached_snapshot = None
                self._closed.set()
                self._lock.notify_all()
            return
        d2c_on = self._align_filter is not None
        metadata = {
            "sequence": 0,  # assigned under the lock
            "color_timestamp_us": int(color.get_timestamp_us()),
            "depth_timestamp_us": int(depth.get_timestamp_us()),
            "color_frame_index": int(color.get_index()),
            "depth_frame_index": int(input_index),
            "host_monotonic_s": time.monotonic(),
            "streams": [self._color_profile.describe(), self._depth_profile.describe()],
            "depth_scale_mm": float(native_scale),
            "output_depth_scale_mm": float(output_scale),
            "depth_units": "raw SDK depth units; millimetres = value * scale",
            "unit": "mm",
            "d2c": {
                "enabled": d2c_on,
                "target": "COLOR_STREAM" if d2c_on else None,
                "match_target_resolution": True if d2c_on else None,
                "target_distortion": 1.0 if d2c_on else None,
                "depth_frame": "native device depth (unaligned)" if not d2c_on else "SDK AlignFilter color optical frame",
            },
            "timestamps": "per-device SDK timestamps; no cross-device synchronization is implied",
            "invalid_samples": invalid,
            "depth_mm_overflow_samples": overflow,
            "calibration_error": calibration_error,
            "calibration_id": {
                "color": self._stream_calibration(color),
                "native_depth": self._stream_calibration(depth),
                "depth2color_extrinsic": calibration.get("depth_to_color"),
            },
        }
        payload = {
            "rgb": rgb,
            "depth_mm": depth_mm[..., None],
            "raw_depth": raw_depth,
            "depth_scale_mm": float(native_scale),
            "metadata": metadata,
            "calibration": calibration,
        }
        if self._align_filter is not None:
            payload["aligned_depth_raw"] = output_raw
        with self._lock:
            if session != self._session or self._closed.is_set() or self._pipeline is None:
                return
            self._sequence += 1
            metadata["sequence"] = self._sequence
            self.statistics["published_framesets"] += 1
            self.statistics["invalid_depth_samples"] += invalid
            self.statistics["depth_mm_overflow_samples"] += overflow
            self._latest = payload
            self._cached_snapshot = self._copy_snapshot(payload)
            self._lock.notify_all()

    # ------------------------------------------------------------ decoding
    def _decode_rgb(self, frame) -> np.ndarray:
        ob = _import_sdk()
        h, w = int(frame.get_height()), int(frame.get_width())
        if (w, h) != (self._color_profile.width, self._color_profile.height):
            raise OrbbecCameraError(f"color frame {w}x{h} does not match selected profile {self._color_profile.width}x{self._color_profile.height}")
        if frame.get_format() != getattr(ob.OBFormat, self.config.color_format):
            raise OrbbecCameraError("color frame format differs from selected transport profile")
        if frame.get_stream_profile().as_video_stream_profile().get_fps() != self.config.fps:
            raise OrbbecCameraError("color frame profile FPS differs from request")
        if self._color_converter is not None:
            converted = self._color_converter.process(frame)
            if converted is None:
                raise OrbbecCameraError("SDK color conversion returned no frame")
            frame = converted.as_video_frame()
            if frame.get_format() != ob.OBFormat.RGB or (frame.get_width(), frame.get_height()) != (w, h):
                raise OrbbecCameraError("SDK color conversion returned an invalid RGB frame")
        buf = frame.get_data()
        data = np.frombuffer(buf, dtype=np.uint8)
        expected = w * h * 3
        if data.size != expected:
            raise OrbbecCameraError(f"color frame has {data.size} bytes, expected tightly packed {expected} (HxWx3)")
        rgb = data.reshape(h, w, 3)
        if self.config.color_format == "BGR":
            rgb = rgb[:, :, ::-1]
        return rgb.copy()

    def _decode_depth(self, frame) -> tuple[np.ndarray, float]:
        ob = _import_sdk()
        h, w = int(frame.get_height()), int(frame.get_width())
        ref = self._depth_profile
        if (w, h) != (ref.width, ref.height):
            raise OrbbecCameraError(f"depth frame {w}x{h} does not match selected profile {ref.width}x{ref.height}")
        fmt = frame.get_format()
        if fmt != ob.OBFormat.Y16:
            raise OrbbecCameraError(f"depth frame format {fmt} is not Y16")
        if frame.get_stream_profile().as_video_stream_profile().get_fps() != self.config.fps:
            raise OrbbecCameraError("depth frame profile FPS differs from request")
        data = np.frombuffer(frame.get_data(), dtype=np.uint16)
        expected = w * h
        if data.size != expected:
            raise OrbbecCameraError(f"depth frame has {data.size} samples, expected tightly packed {expected} (HxW)")
        scale = self._valid_scale(frame.get_depth_scale())
        return data.reshape(h, w).copy(), scale

    @staticmethod
    def _valid_scale(scale: Any) -> float:
        if isinstance(scale, (bool, np.bool_)):
            raise OrbbecCameraError("depth scale cannot be boolean")
        try:
            value = float(scale)
        except (TypeError, ValueError) as exc:
            raise OrbbecCameraError(f"depth scale is not a number: {scale!r}") from exc
        if not math.isfinite(value) or value <= 0:
            raise OrbbecCameraError(f"depth scale must be a finite positive number, got {value!r}")
        return value

    @staticmethod
    def _to_mm(raw: np.ndarray, scale: float) -> tuple[np.ndarray, int, int]:
        """Raw SDK units -> uint16 millimetres. Overflow -> 0 (never saturated). 0 -> invalid."""
        scale = OrbbecRGBDCamera._valid_scale(scale)
        unrounded_mm = raw.astype(np.float64) * scale
        millimeters = np.rint(unrounded_mm)
        finite = np.isfinite(unrounded_mm)
        valid_unit = (raw != 0) & finite
        overflow = valid_unit & (unrounded_mm > 65535.0)
        invalid = (~valid_unit | overflow)
        out = np.zeros(raw.shape, dtype=np.uint16)
        keep = valid_unit & ~overflow & (millimeters >= 1.0)
        millimeters = np.where(np.isfinite(millimeters), millimeters, 0.0)
        out[keep] = millimeters[keep].astype(np.uint16)
        invalid |= valid_unit & ~keep  # positive values that round to 0 mm are not valid distances
        return out, int(invalid.sum()), int(overflow.sum())

    def _calibration_or_error(self, color, depth, aligned_depth):
        """Return (calibration, None) or (None, error message). Cached per session."""
        with self._calibration_lock:
            if self._calibration is not None:
                return self._calibration, None
            try:
                calib = self._read_calibration(color, depth, aligned_depth)
            except Exception as exc:  # noqa: BLE001 - report via metadata and reader error
                return None, f"calibration unavailable: {type(exc).__name__}: {exc}"
            self._calibration = _deep_copy(calib)
            return self._calibration, None

    @staticmethod
    def _stream_calibration(frame) -> dict[str, Any]:
        profile = frame.get_stream_profile()
        video = profile.as_video_stream_profile() if hasattr(profile, "as_video_stream_profile") else profile
        intr = video.get_intrinsic()
        dist = video.get_distortion()
        return {
            "intrinsic": {k: float(getattr(intr, k)) for k in ("fx", "fy", "cx", "cy", "width", "height")},
            "distortion": {k: float(getattr(dist, k)) for k in ("k1", "k2", "k3", "k4", "k5", "k6", "p1", "p2")},
        }

    def _read_calibration(self, color, depth, aligned_depth) -> dict[str, Any]:
        color_cal = self._stream_calibration(color)
        depth_cal = self._stream_calibration(depth)
        result: dict[str, Any] = {"color": color_cal, "native_depth": depth_cal}
        if aligned_depth is not None:
            result["aligned_depth"] = self._stream_calibration(aligned_depth)
        try:
            ext = depth.get_stream_profile().get_extrinsic_to(color.get_stream_profile())
            result["depth_to_color"] = {
                "rotation": np.asarray(ext.rot, dtype=np.float64).reshape(3, 3).tolist(),
                "translation_mm": np.asarray(ext.transform, dtype=np.float64).reshape(3).tolist(),
            }
        except Exception as exc:  # noqa: BLE001
            result["depth_to_color"] = None
            result["extrinsic_error"] = f"{type(exc).__name__}: {exc}"
        result["units"] = {
            "intrinsic": "pixels",
            "translation": "millimetres (SDK extrinsic convention)",
            "note": "read from the SDK for the selected profiles; this is not a recalibration",
        }
        return result

    # -------------------------------------------------------------- reading
    def _copy_snapshot(self, snap: dict[str, Any]) -> dict[str, Any]:
        out = {}
        for key, value in snap.items():
            if isinstance(value, np.ndarray):
                out[key] = value.copy()
            else:
                out[key] = _deep_copy(value)
        return out

    def snapshot(self, max_age_ms: float = 500) -> dict[str, Any]:
        """Atomically return RGB, depth, raw depth and metadata of one frame set."""
        with self._lock:
            self._raise_if_unusable()
            if self._latest is None:
                raise OrbbecCameraError("no frame set has been published in this session")
            age_ms = (time.monotonic() - self._latest["metadata"]["host_monotonic_s"]) * 1000.0
            if age_ms > max_age_ms:
                raise TimeoutError(f"latest frame set is {age_ms:.1f} ms old (limit {max_age_ms} ms)")
            return self._copy_snapshot(self._cached_snapshot)

    def _raise_if_unusable(self) -> None:
        if not self.is_connected:
            raise OrbbecCameraError("Orbbec camera is not connected")
        if self._last_error is not None:
            raise OrbbecCameraError(f"Orbbec camera stream error: {self._last_error}")

    def _wait(self, timeout_ms: float, channel: str) -> dict[str, Any]:
        self._require_connected()
        deadline = time.monotonic() + max(0.0, float(timeout_ms)) / 1000.0
        with self._lock:
            while True:
                self._raise_if_unusable()
                consumed = self._consumed_rgb if channel == "rgb" else self._consumed_depth
                if self._latest is not None and self._sequence > consumed:
                    if channel == "rgb":
                        self._consumed_rgb = self._sequence
                    else:
                        self._consumed_depth = self._sequence
                    return self._copy_snapshot(self._cached_snapshot)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"no new frame set within {timeout_ms} ms")
                self._lock.wait(remaining)

    def read(self) -> np.ndarray:
        return self._wait(2000, "rgb")["rgb"]

    def async_read(self, timeout_ms: float = 200) -> np.ndarray:
        return self._wait(timeout_ms, "rgb")["rgb"]

    def read_depth(self) -> np.ndarray:
        return self._wait(2000, "depth")["depth_mm"]

    def async_read_depth(self, timeout_ms: float = 200) -> np.ndarray:
        return self._wait(timeout_ms, "depth")["depth_mm"]

    def read_latest(self, max_age_ms: int = 500) -> np.ndarray:
        return self.snapshot(max_age_ms)["rgb"]

    def read_latest_depth(self, max_age_ms: int = 500) -> np.ndarray:
        return self.snapshot(max_age_ms)["depth_mm"]

    def read_latest_raw_depth(self, max_age_ms: int = 500) -> np.ndarray:
        return self.snapshot(max_age_ms)["raw_depth"]

    def __del__(self) -> None:
        # Deliberately does not stop the SDK pipeline from GC (see module docstring).
        pass


def _deep_copy(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _deep_copy(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_deep_copy(v) for v in value]
    if isinstance(value, np.ndarray):
        return value.copy()
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _deep_copy(dataclasses.asdict(value))
    return value
