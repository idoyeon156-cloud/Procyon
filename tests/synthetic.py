"""Small, runtime-generated robot fixtures; no external datasets are distributed."""

import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from robodata_prep.io.video import encode
from robodata_prep.steps.write_lerobot import dump


def fixture(root, kind="v2.1", defect=None):
    """Build a 14-channel synthetic demonstration with one 16x16 RGB camera."""
    source = root / "raw"
    source.mkdir(parents=True)
    fps, length = 30, 60
    time = np.arange(length) / fps
    trajectory = np.r_[np.zeros(10), np.linspace(0, 1, 40), np.ones(10)]
    state = np.tile(trajectory[:, None], (1, 14))
    state[:, 7:13] += 2
    state[:, [6, 13]] = 50
    action = state.copy()
    if defect == "nan":
        state[20, 0] = np.nan
    if defect == "timing":
        time[20] = time[19]
    features = {
        "observation.state": {"dtype": "float32", "shape": [14], "names": None},
        "action": {"dtype": "float32", "shape": [14], "names": None},
        "observation.images.cam_high": {
            "dtype": "video",
            "shape": [16, 16, 3],
            "names": ["height", "width", "channels"],
        },
    }
    reference = root / "reference.json"
    dump(reference, {"codebase_version": "v2.1", "fps": fps, "features": features})
    settings = {
        "target": {"arm_order": ["left", "right"], "gripper_unit": "m"},
        "source": {"arm_order": ["right", "left"], "gripper_unit": "mm"},
        "clean": {"margin_frames": 0, "min_length": 3},
    }
    images = np.stack([np.full((16, 16, 3), i * 3, np.uint8) for i in range(length)])
    if kind == "hdf5":
        import h5py

        settings["hdf5_map"] = {
            "signals": {"observation.state": "q", "action": "a"},
            "timestamps": {"observation.state": "t", "action": "t"},
            "images": {"observation.images.cam_high": "im"},
            "video_timestamps": {"observation.images.cam_high": "vt"},
        }
        with h5py.File(source / "ep.hdf5", "w") as file:
            for key, value in {
                "q": state,
                "a": action,
                "t": time,
                "im": images,
                "vt": np.arange(length) / fps,
            }.items():
                file[key] = value
    else:
        data_path = (
            "data/chunk-000/episode_000000.parquet"
            if kind == "v2.1"
            else "data/chunk-000/file-000.parquet"
        )
        video_path = (
            "videos/chunk-000/observation.images.cam_high/episode_000000.mp4"
            if kind == "v2.1"
            else "videos/observation.images.cam_high/chunk-000/file-000.mp4"
        )
        path = source / data_path
        path.parent.mkdir(parents=True)
        pq.write_table(
            pa.table(
                {
                    "observation.state": state.tolist(),
                    "action": action.tolist(),
                    "timestamp": time,
                    "episode_index": np.zeros(length, dtype=np.int64),
                }
            ),
            path,
        )
        encode(images, np.arange(length), source / video_path, fps)
        info = {
            "codebase_version": kind,
            "fps": fps,
            "features": features,
            "data_path": data_path,
            "video_path": video_path,
        }
        dump(source / "meta/info.json", info)
        meta = {"episode_index": 0, "length": length}
        if kind == "v2.1":
            (source / "meta/episodes.jsonl").write_text(json.dumps(meta) + "\n")
        else:
            path = source / "meta/episodes/chunk-000/file-000.parquet"
            path.parent.mkdir(parents=True)
            pq.write_table(pa.Table.from_pylist([meta]), path)
    config = root / "config.yaml"
    config.write_text(yaml.safe_dump(settings))
    return source, reference, config
