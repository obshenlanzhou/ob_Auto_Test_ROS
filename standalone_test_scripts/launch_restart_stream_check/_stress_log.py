"""Console output for standalone stress runs. Keep event counters per cycle."""

import time
from collections import Counter
from datetime import datetime


class LaunchExitedError(RuntimeError):
    """The launch process exited before a check completed."""


def failure_summary(records):
    """Count each stage or suspected layer at most once per failed record."""
    stages, layers = Counter(), Counter()
    for record in records:
        details = record.get("failure_details", [])
        stages.update({d["stage"] for d in details if d.get("stage")})
        layers.update({d["suspected_layer"] for d in details if d.get("suspected_layer")})
    lines = []
    for label, counts in (("Failure stages", stages), ("Suspected layers", layers)):
        if counts:
            lines.extend(["", f"## {label}", ""])
            lines.extend(f"- {key}: {counts[key]}" for key in sorted(counts))
    return lines


class StatusLogger:
    def __init__(self, events=None):
        self.events = events
        self.begin(None, "SETUP")

    def begin(self, cycle, stage, *, preset=""):
        self.cycle = cycle
        self.stage = stage
        self.camera = ""
        self.preset = preset
        self.started = time.monotonic()
        self.reported = False

    @property
    def context(self):
        fields = [f"Cycle={self.cycle}"] if self.cycle is not None else []
        if self.preset:
            fields.append(f"Preset={self.preset}")
        return " ".join(fields)

    def __call__(self, message, *, event="log", **fields):
        phase = fields.get("phase")
        if phase == "completed-cycle":
            elapsed = time.monotonic() - self.started
            message = f"[PASS] {self.context} Duration={elapsed:.2f}s"
        elif phase == "failed-cycle":
            # The UI counts this event once even if several checks failed.
            if not self.reported:
                self.failure({}, message)
        elif not message.startswith("["):
            message = f"[INFO] {message}"
        if phase != "failed-cycle":
            print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}", flush=True)
        if self.events is not None:
            self.events.emit(event, message, **fields)

    def failure(self, record, reason, details=None):
        if self.reported:
            return
        self.reported = True
        if isinstance(reason, LaunchExitedError):
            self.stage = "LAUNCH_EXIT"
        details = details or [{"reason": str(reason)}]
        record["failure_details"] = details
        for detail in details:
            detail.setdefault("stage", self.stage)
            if self.cycle is not None:
                detail["cycle"] = self.cycle
            if self.preset:
                detail["preset"] = self.preset
            if self.camera:
                detail.setdefault("camera", self.camera)
            parts = ["[FAIL]", self.context, f"Stage={detail['stage']}"]
            for key in ("camera", "target", "topic"):
                if detail.get(key):
                    label = detail.get("kind", "topic") if key == "topic" else key
                    parts.append(f"{label.title()}={detail[key]}")
            if detail.get("resubscribe"):
                parts.append("Resubscribe=FAIL")
            reason_text = " ".join(detail["reason"].split())
            parts.append(f"Error={reason_text}")
            self(" ".join(filter(None, parts)), level="error", **detail)
            if detail.get("evidence"):
                self.evidence(detail)

    def evidence(self, detail):
        def rate(value):
            return f"{value:.2f}" if isinstance(value, (float, int)) else value or "N/A"

        data = detail["evidence"]
        self(f"[DATA] DriverFPS={rate(data['driver_fps'])} "
             f"PublishFPS={rate(data['publish_fps'])} ReceiveFPS={rate(data['receive_fps'])}")
        self(f"[CAUSE] {detail['suspected_layer']} | {detail['hint']}")

    def finish(self, result, records):
        counts = Counter(row["status"] for row in records)
        outcome = {"passed": "PASS", "failed": "FAIL", "interrupted": "INTERRUPTED"}[result["status"]]
        self(f"[INFO] Total={len(records)} Passed={counts['passed']} "
             f"Failed={counts['failed']} Interrupted={counts['interrupted']}")
        self(f"[{outcome}] Test finished | Duration={result['elapsed_seconds']:.2f}s",
             event="completed", status=result["status"])
