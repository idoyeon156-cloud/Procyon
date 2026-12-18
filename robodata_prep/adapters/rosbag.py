"""ROS-independent ROS1/ROS2 bag adapters with explicit topic semantics."""

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import av
import numpy as np

from ..core.episode import ADAPTERS, Episode, register


@dataclass
class BagVideo:
    """Lazy image topic restricted to a half-open bag-recording time interval."""

    path: Path
    topic: str
    start_ns: int
    stop_ns: int
    origin_ns: int
    mapping: dict


def reader(path: Path, mapping: dict):
    """Create an AnyReader with a configured fallback store and custom definitions."""
    from rosbags.highlevel import AnyReader
    from rosbags.typesys import Stores, get_types_from_msg, get_typestore

    try:
        store = get_typestore(Stores[mapping.get("typestore", "ROS2_HUMBLE")])
    except KeyError as error:
        raise ValueError("Unknown rosbag.typestore") from error
    for name, definition in mapping.get("custom_types", {}).items():
        store.register(get_types_from_msg(definition, name))
    return AnyReader([path], default_typestore=store)


def field(message: Any, path: str) -> Any:
    """Read a dotted ROS message field without evaluating user-supplied code."""
    for part in path.split("."):
        if not part or part.startswith("_") or not hasattr(message, part):
            raise ValueError(f"Missing ROS field: {path}")
        message = getattr(message, part)
    return message


def clock(message: Any, recorded: int, mode: str) -> int:
    """Return integer nanoseconds from explicitly selected bag or header clock."""
    if mode == "bag":
        return recorded
    if mode != "header":
        raise ValueError("ROS timestamp must be bag or header")
    stamp = field(message, "header.stamp")
    return int(stamp.sec) * 1_000_000_000 + int(stamp.nanosec)


def vector(message: Any, spec: dict) -> np.ndarray:
    """Extract a scalar/vector (D,), optionally selecting named or indexed joints."""
    value = np.asarray(field(message, spec["field"]), dtype=float).reshape(-1)
    if "joint_names" in spec:
        names = list(field(message, spec.get("names_field", "name")))
        requested = spec["joint_names"]
        if len(set(names)) != len(names) or any(name not in names for name in requested):
            raise ValueError(f"Missing or duplicate joint names for {spec['topic']}")
        value = value[[names.index(name) for name in requested]]
    elif "indices" in spec:
        try:
            value = value[spec["indices"]]
        except IndexError as error:
            raise ValueError(f"Invalid indices for {spec['topic']}") from error
    return value * spec.get("scale", 1.0) + spec.get("offset", 0.0)


def discover(root: Path) -> list[Path]:
    """Discover bag episodes without treating split ROS2 storage files as episodes."""
    if root.is_file() and root.suffix == ".bag":
        return [root]
    if (root / "metadata.yaml").exists():
        return [root]
    return sorted([*root.glob("*.bag"), *(p.parent for p in root.glob("*/metadata.yaml"))])


def image(message: Any) -> np.ndarray:
    """Decode sensor_msgs Image/CompressedImage into RGB HWC, honoring row padding."""
    if hasattr(message, "format"):
        data = np.asarray(message.data, dtype=np.uint8)
        with av.open(io.BytesIO(data.tobytes())) as container:
            return next(container.decode(video=0)).to_ndarray(format="rgb24")
    encodings = {"rgb8": 3, "bgr8": 3, "rgba8": 4, "bgra8": 4, "mono8": 1}
    if message.encoding not in encodings:
        raise ValueError(f"Unsupported ROS image encoding: {message.encoding}")
    channels = encodings[message.encoding]
    height, width, step = int(message.height), int(message.width), int(message.step)
    if step < width * channels:
        raise ValueError("ROS image step smaller than row width")
    pixels = np.asarray(message.data, dtype=np.uint8).reshape(height, step)
    pixels = pixels[:, : width * channels].reshape(height, width, channels)
    if channels == 1:
        return np.repeat(pixels, 3, axis=2)
    if message.encoding in ("bgr8", "bgra8"):
        return pixels[:, :, [2, 1, 0]].copy()
    return pixels[:, :, :3].copy()


def video_frames(video: BagVideo) -> Iterator[tuple[float, np.ndarray]]:
    """Stream and decode only one selected image topic, one frame at a time."""
    with reader(video.path, video.mapping) as bag:
        connections = [c for c in bag.connections if c.topic == video.topic]
        for connection, recorded, raw in bag.messages(
            connections, start=video.start_ns, stop=video.stop_ns
        ):
            message = bag.deserialize(raw, connection.msgtype)
            yield (recorded - video.origin_ns) / 1e9, image(message)


@register(ADAPTERS, "rosbag")
@register(ADAPTERS, "ros1")
@register(ADAPTERS, "ros2")
def rosbag(root: Path, config: dict) -> Iterator[Episode]:
    """Yield bags or configured recording-time intervals as independent episodes.

    Numeric streams are held per episode; images remain lazy references. Multiple
    sources of a feature are interpolated onto the first source's common clock.
    """
    mapping = config.get("rosbag", {})
    signals, cameras = mapping.get("signals", {}), mapping.get("cameras", {})
    if not signals or not cameras:
        raise ValueError("ROS bag requires rosbag.signals and rosbag.cameras mappings")
    paths = discover(root)
    if not paths:
        raise ValueError("No ROS1 .bag or ROS2 metadata.yaml bag found")
    eid = 0
    for path in paths:
        with reader(path, mapping) as bag:
            origin = bag.start_time
            intervals = mapping.get(
                "episodes", [{"start": 0, "stop": (bag.end_time - origin) / 1e9}]
            )
            for interval in intervals:
                start = origin + round(float(interval["start"]) * 1e9)
                stop = origin + round(float(interval["stop"]) * 1e9)
                if stop <= start:
                    raise ValueError("ROS episode stop must be greater than start")
                specs = {}
                for key, spec in signals.items():
                    parts = spec.get("sources", [spec])
                    if not parts:
                        raise ValueError(f"Empty sources for {key}")
                    for index, part in enumerate(parts):
                        if not part.get("topic") or not part.get("field"):
                            raise ValueError(f"ROS signal {key} requires topic and field")
                        specs[(key, index)] = part
                topics = {spec["topic"] for spec in specs.values()} | {
                    s["topic"] for s in cameras.values()
                }
                connections = [c for c in bag.connections if c.topic in topics]
                missing = topics - {c.topic for c in connections}
                if missing:
                    raise ValueError(f"Missing ROS topics: {sorted(missing)}")
                values = {key: [] for key in specs}
                times = {key: [] for key in specs}
                camera_times = {key: [] for key in cameras}
                for connection, recorded, raw in bag.messages(connections, start=start, stop=stop):
                    message = bag.deserialize(raw, connection.msgtype)
                    for key, spec in specs.items():
                        if spec["topic"] == connection.topic:
                            values[key].append(vector(message, spec))
                            time = clock(
                                message,
                                recorded,
                                spec.get("timestamp", mapping.get("timestamp", "bag")),
                            )
                            times[key].append((time - origin) / 1e9)
                    for key, spec in cameras.items():
                        if spec["topic"] == connection.topic:
                            time = clock(
                                message,
                                recorded,
                                spec.get("timestamp", mapping.get("timestamp", "bag")),
                            )
                            camera_times[key].append((time - origin) / 1e9)
                arrays, clocks = {}, {}
                for key in signals:
                    parts = [k for k in specs if k[0] == key]
                    for part in parts:
                        t = np.asarray(times[part])
                        if len(t) < 2 or np.any(np.diff(t) <= 0):
                            raise ValueError(
                                f"ROS signal {part}: insufficient/nonmonotonic timestamps"
                            )
                    common = np.asarray(times[parts[0]])
                    begin = max(times[p][0] for p in parts)
                    end = min(times[p][-1] for p in parts)
                    common = common[(common >= begin) & (common <= end)]
                    if len(common) < 2:
                        raise ValueError(f"ROS sources for {key} do not overlap")
                    blocks = []
                    for part in parts:
                        a = np.asarray(values[part])
                        blocks.append(
                            np.column_stack(
                                [np.interp(common, times[part], a[:, i]) for i in range(a.shape[1])]
                            )
                        )
                    arrays[key] = np.concatenate(blocks, axis=1)
                    clocks[key] = common
                if any(len(t) < 2 for t in camera_times.values()):
                    raise ValueError("ROS camera topic has fewer than two frames in episode")
                videos = {
                    key: BagVideo(path, spec["topic"], start, stop, origin, mapping)
                    for key, spec in cameras.items()
                }
                ep = Episode(
                    eid,
                    arrays,
                    clocks,
                    videos,
                    {
                        "rosbag_path": str(path),
                        "recording_interval_seconds": interval,
                        "instruction": interval.get(
                            "instruction", mapping.get("instruction", "unspecified task")
                        ),
                    },
                    {key: np.asarray(t) for key, t in camera_times.items()},
                )
                ep.record(
                    "rosbag_read",
                    topic_mapping=mapping,
                    interval=interval,
                    timestamp_origin_ns=origin,
                    source_interpolation="linear to first source within common overlap",
                )
                yield ep
                eid += 1
