"""Real serialized ROS1/ROS2 fixtures generated without a ROS installation."""

from pathlib import Path

import numpy as np
import pytest
import yaml

from robodata_prep.adapters.readers import detect, episodes
from robodata_prep.core.pipeline import hashes, run
from robodata_prep.io.video import frames
from tests.synthetic import fixture


def bag_fixture(tmp_path: Path, version: int, storage="sqlite3"):
    """Write sensor_msgs JointState and Image messages in a real bag container."""
    from rosbags.rosbag1 import Writer as Writer1
    from rosbags.rosbag2 import StoragePlugin
    from rosbags.rosbag2 import Writer as Writer2
    from rosbags.typesys import Stores, get_typestore

    source, reference, config = fixture(tmp_path, "hdf5")
    (source / "ep.hdf5").unlink()
    path = source / "episode.bag" if version == 1 else source / "episode"
    store = get_typestore(Stores.ROS1_NOETIC if version == 1 else Stores.ROS2_HUMBLE)
    types = store.types
    writer = (
        Writer1(path)
        if version == 1
        else Writer2(
            path,
            version=9,
            storage_plugin=StoragePlugin.MCAP if storage == "mcap" else StoragePlugin.SQLITE3,
        )
    )
    with writer:
        state = writer.add_connection("/follower", "sensor_msgs/msg/JointState", typestore=store)
        action = writer.add_connection("/leader", "sensor_msgs/msg/JointState", typestore=store)
        camera = writer.add_connection("/camera", "sensor_msgs/msg/Image", typestore=store)
        serialize = store.serialize_ros1 if version == 1 else store.serialize_cdr
        for i in range(60):
            timestamp = 1_000_000_000 + round(i * 1e9 / 30)
            stamp = types["builtin_interfaces/msg/Time"](timestamp // 10**9, timestamp % 10**9)
            header = (
                types["std_msgs/msg/Header"](0, stamp, "cam")
                if version == 1
                else types["std_msgs/msg/Header"](stamp, "cam")
            )
            values = np.full(14, i * 0.01, dtype=np.float64)
            values[7:13] += 2
            values[[6, 13]] = 50
            joint = types["sensor_msgs/msg/JointState"](
                header, [f"j{k}" for k in range(14)], values, np.zeros(14), np.zeros(14)
            )
            # BGR encoding plus padded rows exercises image decoding beyond rgb8.
            pixels = np.zeros((16, 50), dtype=np.uint8)
            pixels[:, :48] = np.tile([10, 20, 30], 16)
            image = types["sensor_msgs/msg/Image"](header, 16, 16, "bgr8", 0, 50, pixels.ravel())
            for connection, message in ((state, joint), (action, joint), (camera, image)):
                writer.write(connection, timestamp, serialize(message, connection.msgtype))
    settings = yaml.safe_load(config.read_text())
    settings.pop("hdf5_map")
    settings["rosbag"] = {
        "timestamp": "header",
        "signals": {
            "observation.state": {
                "topic": "/follower",
                "field": "position",
                "joint_names": [f"j{k}" for k in range(14)],
            },
            "action": {"topic": "/leader", "field": "position"},
        },
        "cameras": {"observation.images.cam_high": {"topic": "/camera"}},
    }
    settings["clean"]["trim_idle"] = False
    config.write_text(yaml.safe_dump(settings))
    return path, reference, config


@pytest.mark.parametrize("version,storage", [(1, "sqlite3"), (2, "sqlite3"), (2, "mcap")])
def test_ros_end_to_end(tmp_path, version, storage):
    """Deserialize both ROS generations, preserve clocks, export and keep inputs intact."""
    path, reference, config = bag_fixture(tmp_path, version, storage)
    assert detect(path) == "rosbag"
    assert detect(path.parent) == "rosbag"
    before = hashes(path)
    settings = yaml.safe_load(config.read_text())
    ep = next(episodes(path, settings))
    assert ep.signals["observation.state"].shape == (60, 14)
    assert np.allclose(ep.times["action"], ep.video_times["observation.images.cam_high"])
    rgb = next(frames(ep.videos["observation.images.cam_high"]))[1]
    assert rgb[0, 0].tolist() == [30, 20, 10]
    result = run(path, tmp_path / "out", reference, config, workers=2)
    assert result["records"][0]["status"] == "accepted"
    assert hashes(path) == before
    preview = run(path, tmp_path / "preview", reference, config, dry_run=True)
    assert preview["records"][0]["status"] == "accepted"
    assert not (tmp_path / "preview").exists()


def test_ros_intervals_and_sources(tmp_path):
    """Split a recording into episodes and concatenate independently mapped arm blocks."""
    path, _, config = bag_fixture(tmp_path, 2)
    settings = yaml.safe_load(config.read_text())
    settings["rosbag"]["episodes"] = [{"start": 0, "stop": 1}, {"start": 1, "stop": 2}]
    settings["rosbag"]["signals"]["observation.state"] = {
        "sources": [
            {"topic": "/follower", "field": "position", "indices": list(range(7))},
            {"topic": "/follower", "field": "position", "indices": list(range(7, 14))},
        ]
    }
    data = list(episodes(path, settings))
    assert [ep.id for ep in data] == [0, 1]
    assert [ep.signals["observation.state"].shape for ep in data] == [(30, 14), (30, 14)]
    assert data[1].times["action"][0] == pytest.approx(1)


def test_missing_topic_and_field(tmp_path):
    """Refuse incorrect YAML mappings rather than guessing robot semantics."""
    path, _, config = bag_fixture(tmp_path, 1)
    settings = yaml.safe_load(config.read_text())
    settings["rosbag"]["signals"]["action"]["topic"] = "/missing"
    with pytest.raises(ValueError, match="Missing ROS topics"):
        next(episodes(path, settings))
    settings["rosbag"]["signals"]["action"] = {"topic": "/leader", "field": "missing"}
    with pytest.raises(ValueError, match="Missing ROS field"):
        next(episodes(path, settings))


def test_compressed_and_unsupported_images():
    """Decode compressed RGB PNG without ROS/OpenCV and reject unknown raw encodings."""
    from types import SimpleNamespace

    import av

    from robodata_prep.adapters.rosbag import image

    rgb = np.full((16, 16, 3), [11, 22, 33], dtype=np.uint8)
    codec = av.CodecContext.create("png", "w")
    codec.width, codec.height, codec.pix_fmt = 16, 16, "rgb24"
    packets = codec.encode(av.VideoFrame.from_ndarray(rgb, format="rgb24"))
    compressed = SimpleNamespace(
        format="png", data=np.frombuffer(bytes(packets[0]), dtype=np.uint8)
    )
    assert np.array_equal(image(compressed), rgb)
    with pytest.raises(ValueError, match="Unsupported ROS image encoding"):
        image(SimpleNamespace(encoding="16UC1"))
