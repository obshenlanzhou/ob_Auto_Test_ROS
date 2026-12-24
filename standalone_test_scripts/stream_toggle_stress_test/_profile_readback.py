"""Discover the active image profile source per camera after baseline frames arrive."""

from dataclasses import dataclass, replace


FIELDS = ("width", "height", "fps", "format")
PROFILE_CONSTRAINT = "Managed by set_stream_profile."


class ProfileReadbackError(RuntimeError):
    pass


@dataclass(frozen=True)
class ActiveProfile:
    width: int
    height: int
    fps: int
    format: str
    source: str
    aligned: bool


def canonical_format(value):
    value = value.upper()
    return {"MJPEG": "MJPG", "RGB888": "RGB"}.get(value, value)


def bind_depth_topics(specs, targets):
    """A registered depth output and its native counterpart share toggle_depth."""
    selected = {t.topic for t in targets}
    bound = []
    seen = set()
    for spec in specs:
        if spec.stream == "depth" and spec.topic not in selected:
            other = next((t for t in targets if t.camera_namespace == spec.camera_namespace
                          and t.stream == "depth"), None)
            if other:
                spec = replace(spec, topic=other.topic)
        key = (spec.camera_namespace, spec.stream)
        if key in seen:
            raise ValueError(f"duplicate physical stream in profile: {spec.topic}")
        seen.add(key)
        bound.append(spec)
    return bound


def parameter_endpoint(node, namespace):
    # Containers and unrelated nodes may also offer get_parameters in this namespace.
    owners = []
    for name, ns in node.get_node_names_and_namespaces():
        if ns != namespace:
            continue
        services = dict(node.get_service_names_and_types_by_node(name, ns))
        if f"{namespace}/set_stream_profile" in services:
            owners.extend(path.rsplit("/", 1)[0] for path in services
                          if path.endswith("/get_parameters"))
    if len(owners) > 1:
        raise ProfileReadbackError(f"{namespace}: ambiguous camera parameter services")
    return owners[0] if owners else None


def parameter_names(specs):
    return [f"{spec.stream}_{field}" for spec in specs for field in FIELDS]


class ProfileReader:
    def __init__(self, harness, timeout, emit):
        self.harness = harness
        self.timeout = timeout
        self.emit = emit
        self.sources = {}

    def _query(self, path, **kwargs):
        return self.harness.query_profile_service(path, self.services[path], self.timeout, **kwargs)

    def configure(self, specs, launch_args):
        if self.harness.ros_version != "2":
            return
        self.services = self.harness.get_service_names_and_types()
        for namespace in sorted({s.camera_namespace for s in specs}):
            group = [s for s in specs if s.camera_namespace == namespace]
            try:
                source, endpoint, aligned = self._discover(namespace, group, launch_args)
            except Exception as exc:
                raise ProfileReadbackError(f"{namespace}: cannot determine profile source: {exc}") from exc
            self.sources[namespace] = (source, endpoint, aligned)
            self.emit(f"[INFO] Camera={namespace} ProfileSource={source} D2C={aligned}")

    def _discover(self, ns, specs, launch_args):
        runtime = ns + "/get_runtime_config"
        if runtime in self.services:
            return "get_runtime_config", runtime, "runtime"
        aligned = launch_args.get("depth_registration", "").lower() in ("true", "on", "1")
        if ns + "/get_device_config" in self.services:
            config = self._query(ns + "/get_device_config")
            aligned = config.depth_registration and config.align_target_stream == "COLOR"
        aligned = aligned or any(s.topic.endswith("/depth_registered/image_raw") for s in specs)
        endpoint = parameter_endpoint(self.harness.node, ns)
        if endpoint and endpoint + "/describe_parameters" in self.services:
            names = parameter_names(specs)
            descriptors = self._query(endpoint + "/describe_parameters", names=names).descriptors
            if len(descriptors) == len(names) and all(
                d.name == name and not d.read_only and
                PROFILE_CONSTRAINT in d.additional_constraints.splitlines()
                for name, d in zip(names, descriptors)
            ):
                return "ROS_PARAMETERS", endpoint + "/get_parameters", aligned
        if aligned and any(s.stream == "depth" for s in specs):
            raise ProfileReadbackError(
                "D2C depth requires active profile readback. Upgrade the driver or disable D2C."
            )
        return "IMAGE", None, aligned

    def read(self, specs):
        profiles = {}
        for ns, (source, path, aligned) in self.sources.items():
            group = [s for s in specs if s.camera_namespace == ns]
            if not group or source == "IMAGE":
                continue
            try:
                if source == "get_runtime_config":
                    state = self._query(path).state
                    streams = {s.name: s for s in state.streams if s.enabled}
                    for spec in group:
                        stream = streams[spec.stream]
                        registered = spec.topic.endswith("/depth_registered/image_raw")
                        profiles[spec.topic] = ActiveProfile(
                            stream.width, stream.height, stream.fps, stream.format, source, registered
                        )
                else:
                    names = parameter_names(group)
                    values = self._query(path, names=names).values
                    if len(values) != len(names):
                        raise ValueError("incomplete parameter response")
                    for index, spec in enumerate(group):
                        w, h, fps, fmt = values[index * 4:index * 4 + 4]
                        profiles[spec.topic] = ActiveProfile(
                            w.integer_value, h.integer_value, fps.integer_value, fmt.string_value,
                            source, aligned and spec.stream == "depth",
                        )
                for spec in group:
                    p = profiles[spec.topic]
                    if min(p.width, p.height, p.fps) <= 0 or p.format.upper() in ("", "ANY", "UNKNOWN"):
                        raise ValueError(f"invalid active profile for {spec.stream}: {p}")
                    self.emit(f"[INFO] Topic={spec.topic} Active={p.width}x{p.height}@{p.fps}:{p.format}")
            except Exception as exc:
                raise ProfileReadbackError(f"{path}: cannot read active profile: {exc}") from exc
        return profiles
