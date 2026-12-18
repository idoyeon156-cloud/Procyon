"""Lazy input adapters for LeRobot and mapped ACT/ALOHA HDF5."""

import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from ..core.episode import ADAPTERS, Episode, HDF5Video, Video, register
from . import rosbag as _rosbag  # noqa: F401


def jsonlines(path):
    """Iterate optional JSONL metadata records."""
    if path.exists():
        with path.open(encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    yield json.loads(line)


def detect(root):
    """Detect a supported version from its authoritative manifest."""
    if _rosbag.discover(root):
        return "rosbag"
    if (root / "meta/info.json").exists():
        version = json.loads((root / "meta/info.json").read_text())["codebase_version"]
        if version not in ("v2.1", "v3.0"):
            raise ValueError(f"Unsupported LeRobot version: {version}")
        return version
    if list(root.glob("*.hdf5")) or list(root.glob("*.h5")):
        return "hdf5"
    raise ValueError("No supported input dataset found")


@register(ADAPTERS, "v2.1")
@register(ADAPTERS, "v3.0")
def lerobot(root, config):
    """Yield one episode at a time; shared v3 tables use predicate filtering."""
    info = json.loads((root / "meta/info.json").read_text())
    v3 = info["codebase_version"] == "v3.0"
    task_names = {}
    if v3 and (root / "meta/tasks.parquet").exists():
        for row in pq.read_table(root / "meta/tasks.parquet").to_pylist():
            task_names[int(row["task_index"])] = row.get(
                "task", row.get("__index_level_0__", "unspecified task")
            )
    elif not v3:
        task_names = {
            int(row["task_index"]): row["task"] for row in jsonlines(root / "meta/tasks.jsonl")
        }

    if v3:

        def records():
            for path in sorted((root / "meta/episodes").rglob("*.parquet")):
                for batch in pq.ParquetFile(path).iter_batches(batch_size=1):
                    yield batch.to_pylist()[0]

        metadata = records()
    else:
        metadata = jsonlines(root / "meta/episodes.jsonl")
    for meta in metadata:
        eid = int(meta["episode_index"])
        chunk = eid // info.get("chunks_size", 1000)
        values = {
            "episode_index": eid,
            "episode_chunk": chunk,
            "chunk_index": meta.get("data/chunk_index", chunk),
            "file_index": meta.get("data/file_index", 0),
        }
        path = root / info.get(
            "data_path", "data/chunk-{episode_chunk:03d}/episode_{episode_index:06d}.parquet"
        ).format(**values)
        table = pq.read_table(path, filters=[("episode_index", "=", eid)])
        signals = {}
        for key, feature in info["features"].items():
            if (
                feature["dtype"] not in ("video", "image", "string")
                and key in table.column_names
                and key not in ("timestamp", "episode_index", "frame_index", "index", "task_index")
            ):
                signals[key] = np.asarray(table[key].to_pylist())
        time = np.asarray(table["timestamp"].to_pylist(), dtype=float)
        videos = {}
        for key, feature in info["features"].items():
            if feature["dtype"] == "video":
                video_values = {
                    **values,
                    "video_key": key,
                    "chunk_index": meta.get(f"videos/{key}/chunk_index", chunk),
                    "file_index": meta.get(f"videos/{key}/file_index", 0),
                }
                vp = root / info["video_path"].format(**video_values)
                videos[key] = Video(
                    vp,
                    meta.get(f"videos/{key}/from_timestamp", 0),
                    meta.get(f"videos/{key}/to_timestamp"),
                )
        if "instruction" not in meta:
            if meta.get("tasks"):
                meta["instruction"] = meta["tasks"][0]
            elif "task_index" in table.column_names and len(table):
                meta["instruction"] = task_names.get(
                    int(table["task_index"][0].as_py()), "unspecified task"
                )
        names = {key: spec.get("names") for key, spec in info["features"].items()}
        yield Episode(
            eid,
            signals,
            {k: time.copy() for k in signals},
            videos,
            {**meta, "feature_names": names, "source_fps": info["fps"]},
        )


@register(ADAPTERS, "hdf5")
def hdf5(root, config):
    """Read one mapped HDF5 episode; no data paths are hardcoded."""
    import h5py

    mapping = config.get("hdf5_map")
    if not mapping or not mapping.get("signals"):
        raise ValueError("HDF5 requires hdf5_map.signals and timestamps")
    for eid, path in enumerate(sorted([*root.glob("*.hdf5"), *root.glob("*.h5")])):
        with h5py.File(path, "r") as file:
            signals = {k: np.asarray(file[v]) for k, v in mapping["signals"].items()}
            times = {k: np.asarray(file[mapping["timestamps"][k]]) for k in signals}
            videos = {k: HDF5Video(path, v) for k, v in mapping.get("images", {}).items()}
            vt = {k: np.asarray(file[v]) for k, v in mapping.get("video_timestamps", {}).items()}
            if set(videos) != set(vt):
                raise ValueError("Every HDF5 image stream requires video_timestamps")
            yield Episode(eid, signals, times, videos, {}, vt)


def episodes(root, config, input_format="auto"):
    """Dispatch an input adapter and merge optional user sidecar records."""
    kind = detect(root) if input_format in ("auto", "lerobot") else input_format
    sidecar = config.get("sidecar")
    records = {}
    if sidecar:
        path = Path(sidecar)
        if path.suffix == ".csv":
            import csv

            with path.open(encoding="utf-8") as file:
                records = {int(r["episode_index"]): r for r in csv.DictReader(file)}
        else:
            records = {int(r["episode_index"]): r for r in json.loads(path.read_text())}
    if kind not in ADAPTERS:
        raise ValueError(f"Unsupported input format: {kind}")
    for episode in ADAPTERS[kind](root, config):
        episode.metadata.update(records.get(episode.id, {}))
        episode.metadata["sidecar_defaulted"] = episode.id not in records
        yield episode
