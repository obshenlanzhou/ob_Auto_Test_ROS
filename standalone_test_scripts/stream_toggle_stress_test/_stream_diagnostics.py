"""Optional, read-only evidence for image stream failures."""

import math
import re
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import NamedTuple


WINDOW_SECONDS = 5.0
MAX_SAMPLE_AGE = 2.5
# Do not scan an entire multi-hour launch log on each failure.
MAX_LOG_BYTES = 8 * 1024 * 1024
ANSI = re.compile(r"\x1b\[[0-9;]*m")
FPS = re.compile(
    r"\[(?:DEBUG|INFO)\]\s*\[(\d+(?:\.\d+)?)\]\s*\[([^\]]+)\]:\s*"
    r"(Depth|Color|Left Color|Right Color|Left Ir|Right Ir) FPS (\d+(?:\.\d+)?)\s*$"
)


def format_rate(value):
    return f"{value:.2f}" if isinstance(value, (float, int)) else value or "N/A"


class StreamDiagnostics:
    """Correlate ROS2 camera logs and per-topic status within one verification attempt."""

    def __init__(self, log_path: Path, targets):
        self.log_path = log_path
        self.keys = {t.topic: (t.camera_namespace, t.stream) for t in targets}
        self.namespaces = {ns for ns, _ in self.keys.values()}
        self.baseline = {}
        self._lock = threading.Lock()
        self._status = defaultdict(lambda: deque(maxlen=32))
        self.begin_window()

    def subscribe(self, harness):
        if harness.ros_version != "2":
            return
        try:
            from orbbec_camera_msgs.msg import DeviceStatus
        except (ImportError, AttributeError, OSError):
            return
        for namespace in sorted(self.namespaces):
            try:
                # Volatile avoids replaying a latched status from a previous cycle.
                sub = harness.node.create_subscription(
                    DeviceStatus, namespace + "/device_status",
                    lambda msg, ns=namespace: self.record_status(ns, msg), 5,
                )
                harness.subscriptions.append(sub)
            except Exception:
                # Older installations may lack compatible ROS typesupport.
                continue

    def begin_window(self):
        self.started = time.time()
        try:
            self.offset = self.log_path.stat().st_size
        except OSError:
            self.offset = None

    def record_status(self, namespace, message):
        if not hasattr(message, "streams") or not hasattr(message, "device_online"):
            return
        stamp = getattr(getattr(message, "header", None), "stamp", None)
        if stamp is None:
            return
        timestamp = stamp.sec + stamp.nanosec * 1e-9
        if not timestamp:
            return
        streams = {}
        for row in message.streams:
            topic = row.topic_name
            if not topic.startswith("/"):
                topic = namespace + "/" + topic
            if topic not in self.keys or self.keys[topic][0] != namespace:
                continue
            rate = getattr(row, "publish_rate_hz", math.nan)
            if math.isfinite(rate) and rate >= 0:
                streams[topic] = (rate, getattr(row, "has_subscribers", None))
        with self._lock:
            self._status[namespace].append((timestamp, message.device_online, streams))

    def _driver_samples(self, end):
        samples = defaultdict(list)
        if self.offset is None:
            return samples, False
        try:
            with self.log_path.open("rb") as log:
                size = log.seek(0, 2)
                if size < self.offset:
                    return samples, False
                start = max(self.offset, size - MAX_LOG_BYTES)
                log.seek(start)
                data = log.read(size - start)
        except OSError:
            return samples, False
        for line in data.splitlines():
            if b" FPS " not in line:
                continue
            match = FPS.search(ANSI.sub("", line.decode("utf-8", errors="replace")))
            if not match:
                continue
            timestamp, logger, stream, rate = match.groups()
            timestamp, rate = float(timestamp), float(rate)
            if not self.started <= timestamp <= end or not math.isfinite(rate):
                continue
            # rclcpp logger names are namespace.node, including nested namespaces.
            namespace = "/" + logger.rpartition(".")[0].replace(".", "/")
            if namespace in self.namespaces:
                samples[namespace, stream.lower().replace(" ", "_")].append((timestamp, rate))
        return samples, start == self.offset

    def capture_baseline(self):
        samples, _ = self._driver_samples(time.time())
        for topic, key in self.keys.items():
            # The first tick may include time spent waiting for the camera to start.
            rates = [value for _, value in samples[key][1:] if value > 0]
            if rates:
                self.baseline[topic] = sum(rates) / len(rates)
        return dict(self.baseline)

    def evidence(self, topics, end):
        samples, complete = self._driver_samples(end)
        start = max(self.started, end - WINDOW_SECONDS)
        with self._lock:
            statuses = {ns: list(history) for ns, history in self._status.items()}
        result = {}
        for topic in topics:
            if topic not in self.keys:
                continue
            namespace, stream = self.keys[topic]
            # Ignore the first rate interval crossing the toggle boundary.
            ticks = samples[namespace, stream]
            rates = [v for t, v in ticks[1:] if t >= start]
            driver = None
            if rates and end - ticks[-1][0] <= MAX_SAMPLE_AGE:
                driver = sum(rates) / len(rates)
            elif (complete and topic in self.baseline and end - self.started >= WINDOW_SECONDS
                  and not any(t >= start for t, _ in ticks)):
                driver = "NO_OUTPUT"

            history = sorted(
                (s for s in statuses.get(namespace, []) if self.started <= s[0] <= end),
                key=lambda s: s[0],
            )
            online = subscribed = published = None
            measurements = []
            if history and end - history[-1][0] <= MAX_SAMPLE_AGE:
                online = history[-1][1]
                # Never substitute a different depth output or a missing topic for 0 Hz.
                if topic in history[-1][2]:
                    subscribed = history[-1][2][topic][1]
                    # Only use consecutive intervals with the same subscriber state.
                    for t, active, rows in reversed(history[1:]):
                        if t < start or not active or topic not in rows or rows[topic][1] != subscribed:
                            break
                        measurements.append(rows[topic][0])
                    measurements.reverse()
                    if measurements:
                        published = sum(measurements) / len(measurements)
            result[topic] = {
                "driver_fps": driver, "publish_fps": published,
                "driver_samples": rates, "publish_samples": measurements,
                "baseline_fps": self.baseline.get(topic),
                "has_subscribers": subscribed, "device_online": online,
                "window_start": start, "window_end": end,
            }
        return result


def diagnose_missing_frames(data):
    """Return a suspected layer only when the signals support it."""
    driver, publish = data["driver_fps"], data["publish_fps"]
    if data["device_online"] is False:
        return "DEVICE_CONNECTION", "Device reported offline."
    if data["receive_fps"] != 0 or data["device_online"] is not True:
        return "UNKNOWN", "No stable image stream. Insufficient evidence."
    if data["has_subscribers"] is False:
        return "SUBSCRIPTION", "Driver reports no subscribers for this topic."
    if data["has_subscribers"] and len(data["publish_samples"]) >= 2:
        if driver == "NO_OUTPUT" and publish == 0:
            return "DEVICE_OR_SDK", "Driver FPS output stopped. Check device, SDK and driver input."
        if isinstance(driver, (int, float)) and driver > 0 and len(data["driver_samples"]) >= 2:
            if publish == 0:
                return "ROS_DRIVER", "Driver received frames but no publishing activity was detected."
            if all(rate > 0 for rate in data["publish_samples"]):
                return "TRANSPORT_OR_RECEIVER", "Publish activity detected but no frames received."
    return "UNKNOWN", "No frames received. Insufficient evidence to isolate the fault."


class _ImageTarget(NamedTuple):
    topic: str
    camera_namespace: str
    stream: str


class LaunchDiagnostics:
    """Reuse status subscriptions across launches, but isolate each camera and log."""

    def __init__(self, harness):
        self.harness = harness
        self.sources = {}

    def begin(self, topics, logs):
        groups = defaultdict(list)
        for topic in topics:
            parts = topic.rsplit("/", 2)
            if len(parts) != 3 or parts[-1] not in ("image_raw", "image_unaligned"):
                continue
            namespace, stream, _ = parts
            if stream == "depth_registered":
                stream = "depth"
            groups[namespace].append(_ImageTarget(topic, namespace, stream))
        for namespace, targets in groups.items():
            path = logs.get(namespace.lstrip("/"))
            if path is None and len(logs) == 1:
                path = next(iter(logs.values()))
            if path is None:
                continue
            source = self.sources.get(namespace)
            if source is None:
                source = StreamDiagnostics(path, targets)
                source.subscribe(self.harness)
                self.sources[namespace] = source
            else:
                source.log_path = path
                source.begin_window()

    def capture_baseline(self, topics):
        for source in self.sources.values():
            if any(t in source.keys and t not in source.baseline for t in topics):
                source.capture_baseline()

    def explain(self, details, missing, retried=()):
        """Only a verified zero count is evidence of a missing stream."""
        end = time.time()
        evidence = {}
        for source in self.sources.values():
            topics = set(missing).intersection(source.keys)
            if topics:
                evidence.update(source.evidence(topics, end))
        for detail in details:
            topic = detail.get("topic")
            if topic in retried and topic in missing:
                detail["resubscribe"] = "failed"
            data = evidence.get(topic)
            if data is None:
                continue
            data["receive_fps"] = 0.0
            layer, hint = diagnose_missing_frames(data)
            detail.update(evidence=data, suspected_layer=layer, hint=hint)

    def begin_topic(self, topic):
        source = self.sources.get(topic.rsplit("/", 2)[0])
        if source:
            source.begin_window()

    def explain_timeout(self, row):
        # The CLI topic probe runs in a subprocess. Process queued status
        # samples on this node when it returns, without waiting for new data.
        if self.harness.ros_version == "2":
            for _ in range(16):
                self.harness.spin_once(0.0)
        self.explain([row], [row["topic"]])
