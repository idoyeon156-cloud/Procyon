"""Self-contained synthetic demonstration available in installed packages."""

import json
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from .core.pipeline import run
from .io.video import encode
from .steps.write_lerobot import dump


def demo(out: Path) -> dict:
    """Generate three 14-channel episodes and process them without external data.

    Episodes include idle padding, one sparse joint spike, and a NaN exclusion.
    All assets are generated locally; the reference is illustrative, not Kai0 data.
    """
    out = out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError("Demo output must be a new or empty directory")
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    fps, length = 30, 180
    time = np.arange(length) / fps
    phase = np.clip((np.arange(length) - 30) / 119, 0, 1)
    motion = 0.5 * (1 - np.cos(np.pi * phase))
    features = {
        key: {"dtype": "float32", "shape": [14], "names": None}
        for key in ("observation.state", "action")
    }
    camera = "observation.images.cam_high"
    features[camera] = {
        "dtype": "video",
        "shape": [96, 160, 3],
        "names": ["height", "width", "channels"],
    }
    info = {
        "codebase_version": "v2.1",
        "fps": fps,
        "features": features,
        "data_path": "data/chunk-{episode_chunk:03d}/episode_{episode_index:06d}.parquet",
        "video_path": "videos/chunk-{episode_chunk:03d}/{video_key}/episode_{episode_index:06d}.mp4",
    }
    dump(raw / "meta/info.json", info)
    reference = out / "reference.json"
    dump(reference, info)
    records = []
    for eid in range(3):
        state = np.column_stack([motion * (0.3 + 0.02 * j) for j in range(14)])
        state[:, 7:13] += 0.2
        state[:, [6, 13]] = 50.0
        action = state.copy()
        if eid == 1:
            state[85, 0] += 1.5
        if eid == 2:
            state[70, 0] = np.nan
        path = raw / info["data_path"].format(episode_chunk=0, episode_index=eid)
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(
            pa.table(
                {
                    "observation.state": state.tolist(),
                    "action": action.tolist(),
                    "timestamp": time,
                    "episode_index": np.full(length, eid, dtype=np.int64),
                }
            ),
            path,
        )
        # Generate one frame at a time through a compact array (small demo only).
        images = np.zeros((length, 96, 160, 3), dtype=np.uint8)
        images[:] = [17, 28, 48]
        for index in range(length):
            x = int(15 + motion[index] * 120)
            images[index, 35:61, x : x + 12] = [59, 210, 177]
        encode(
            images,
            range(length),
            raw / info["video_path"].format(episode_chunk=0, episode_index=eid, video_key=camera),
            fps,
        )
        records.append(
            {"episode_index": eid, "length": length, "instruction": "Synthetic reach demonstration"}
        )
    (raw / "meta/episodes.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8"
    )
    settings = {
        "robot": {"arms": [{"name": "left"}, {"name": "right"}]},
        "target": {"arm_order": ["left", "right"], "gripper_unit": "m"},
        "source": {"arm_order": ["right", "left"], "gripper_unit": "mm"},
        "checks": {"physical": {"max_velocity": 10, "max_spike_frames": 2, "on_fail": "fix"}},
        "clean": {"min_length": 10, "margin_frames": 2, "smoothing": {"enabled": False}},
    }
    config = out / "config.yaml"
    config.write_text(yaml.safe_dump(settings), encoding="utf-8")
    return run(raw, out / "prepared", reference, config)
