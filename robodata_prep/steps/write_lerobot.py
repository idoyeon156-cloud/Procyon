"""Incremental LeRobot v2.1 writer and metadata aggregation."""

import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ..io.video import encode


def dump(path, value):
    """Write canonical UTF-8 JSON with stable ordering and no NaN values."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False), encoding="utf-8"
    )
    temporary.replace(path)


def write_episode(ep, root, config, output_id, offset, task_index):
    """Write one episode and return metadata plus per-feature descriptive statistics."""
    target = config["target"]
    length = len(next(iter(ep.signals.values())))
    columns = {
        key: pa.array(a.tolist(), type=pa.list_(pa.from_numpy_dtype(a.dtype), a.shape[1]))
        for key, a in ep.signals.items()
    }
    for key, value in {
        "timestamp": np.arange(length, dtype=np.float32) / target["fps"],
        "frame_index": np.arange(length, dtype=np.int64),
        "episode_index": np.full(length, output_id, dtype=np.int64),
        "index": np.arange(offset, offset + length, dtype=np.int64),
        "task_index": np.full(length, task_index, dtype=np.int64),
    }.items():
        columns[key] = pa.array(value)
    chunk = output_id // 1000
    path = root / f"data/chunk-{chunk:03d}/episode_{output_id:06d}.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table(columns), path)
    for key, spec in target["features"].items():
        if spec["dtype"] != "video":
            continue
        encode(
            ep.videos[key],
            ep.selections[key],
            root / f"videos/chunk-{chunk:03d}/{key}/episode_{output_id:06d}.mp4",
            target["fps"],
            target.get("codec", "libx264"),
        )
    stats = {
        key: {
            "min": a.min(axis=0).tolist(),
            "max": a.max(axis=0).tolist(),
            "mean": a.mean(axis=0).tolist(),
            "std": a.std(axis=0).tolist(),
            "count": [length],
        }
        for key, a in ep.signals.items()
    }
    return {
        "episode_index": output_id,
        "tasks": [ep.metadata.get("instruction", "unspecified task")],
        "length": length,
    }, {"episode_index": output_id, "stats": stats}


def finalize(root, config, records, tasks):
    """Rebuild deterministic metadata from committed per-episode records."""
    meta = root / "meta"
    meta.mkdir(parents=True, exist_ok=True)
    for filename, values in (
        ("episodes.jsonl", [r["episode"] for r in records]),
        ("episodes_stats.jsonl", [r["stats"] for r in records]),
        ("tasks.jsonl", [{"task_index": i, "task": t} for i, t in enumerate(tasks)]),
    ):
        (meta / filename).write_text(
            "".join(json.dumps(v, sort_keys=True) + "\n" for v in values), encoding="utf-8"
        )
    features = dict(config["target"]["features"])
    for key, dtype in (
        ("timestamp", "float32"),
        ("frame_index", "int64"),
        ("episode_index", "int64"),
        ("index", "int64"),
        ("task_index", "int64"),
    ):
        features[key] = {"dtype": dtype, "shape": [1], "names": None}
    dump(
        meta / "info.json",
        {
            "codebase_version": "v2.1",
            "robot_type": config.get("robot_type", "unknown"),
            "fps": config["target"]["fps"],
            "features": features,
            "total_episodes": len(records),
            "total_frames": sum(r["episode"]["length"] for r in records),
            "total_tasks": len(tasks),
            "total_videos": len(records) * sum(v["dtype"] == "video" for v in features.values()),
            "total_chunks": (len(records) + 999) // 1000,
            "chunks_size": 1000,
            "splits": {"train": f"0:{len(records)}"},
            "data_path": "data/chunk-{episode_chunk:03d}/episode_{episode_index:06d}.parquet",
            "video_path": "videos/chunk-{episode_chunk:03d}/{video_key}/episode_{episode_index:06d}.mp4",
        },
    )
