"""Single/dual arm layout regression and reference compatibility tests."""

import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from robodata_prep.core.episode import Episode
from robodata_prep.core.pipeline import hashes, run
from robodata_prep.profiles.loader import load
from robodata_prep.steps.processing import clean, idle, infer_unit
from tests.synthetic import fixture
from tests.test_rosbag import bag_fixture


def configure(path, names):
    """Declare explicit 6DoF+gripper arms while keeping reference authoritative."""
    settings = yaml.safe_load(path.read_text())
    settings["robot"] = {"arms": [{"name": n, "joint_count": 6, "gripper": True} for n in names]}
    settings["target"]["arm_order"] = names
    settings["source"]["arm_order"] = list(reversed(names))
    path.write_text(yaml.safe_dump(settings))
    return settings


@pytest.mark.parametrize("kind", ["v2.1", "v3.0", "hdf5"])
def test_single_arm_export(tmp_path, kind):
    """Seven-channel inputs convert gripper mm to m across all table adapters."""
    source, reference, config = fixture(tmp_path, kind)
    configure(config, ["arm"])
    info = json.loads(reference.read_text())
    for key in ("observation.state", "action"):
        info["features"][key]["shape"] = [7]
    reference.write_text(json.dumps(info))
    if kind == "hdf5":
        import h5py

        with h5py.File(source / "ep.hdf5", "a") as file:
            for key in ("q", "a"):
                data = file[key][:, :7]
                del file[key]
                file[key] = data
    else:
        path = next((source / "data").rglob("*.parquet"))
        table = pq.read_table(path).to_pydict()
        for key in ("observation.state", "action"):
            table[key] = [row[:7] for row in table[key]]
        pq.write_table(pa.table(table), path)
    before = hashes(source)
    result = run(source, tmp_path / "out", reference, config)
    assert result["records"][0]["status"] == "accepted"
    table = pq.read_table(next((tmp_path / "out/dataset/data").rglob("*.parquet")))
    a = np.array(table["action"].to_pylist())
    assert a.shape[1] == 7
    assert np.allclose(a[:, 6], 0.05)
    assert a[0, 0] == pytest.approx(0)
    assert hashes(source) == before


def test_dual_layout_reorders_named_blocks(tmp_path):
    """Custom arm names reorder two seven-channel blocks without joint value changes."""
    source, reference, config = fixture(tmp_path)
    configure(config, ["arm_a", "arm_b"])
    result = run(source, tmp_path / "out", reference, config)
    assert result["records"][0]["status"] == "accepted"
    table = pq.read_table(next((tmp_path / "out/dataset/data").rglob("*.parquet")))
    a = np.array(table["action"].to_pylist())
    assert a[0, 0] == pytest.approx(2)
    assert a[0, 7] == pytest.approx(0)
    assert np.allclose(a[:, [6, 13]], 0.05)


def test_layout_reference_mismatch_no_output(tmp_path):
    """Refuse single-arm configuration against a dual-arm reference before writing."""
    source, reference, config = fixture(tmp_path)
    configure(config, ["arm"])
    with pytest.raises(ValueError, match="dimension mismatch"):
        run(source, tmp_path / "out", reference, config)
    assert not (tmp_path / "out").exists()


def test_single_gripper_excluded_from_idle_and_smoothing():
    """Moving grippers do not count as arm motion or get smoothed on seven-channel input."""
    config = {
        "robot": {"arms": [{"name": "arm"}]},
        "target": {"arm_order": ["arm"], "fps": 30},
        "clean": {"trim_idle": False, "smoothing": {"enabled": True, "cutoff_hz": 3}},
    }
    a = np.zeros((80, 7))
    a[:, 6] = np.arange(80) % 2 * 50
    ep = Episode(0, {"observation.state": a.copy()}, {"observation.state": np.arange(80) / 30}, {})
    assert infer_unit(ep, config)[0] == "mm"
    assert idle(ep, config)[1]["moving_interval"] == [0, 0]
    clean(ep, config)
    assert np.array_equal(ep.signals["observation.state"][:, 6], a[:, 6])


@pytest.mark.parametrize("version", [1, 2])
def test_single_arm_ros(tmp_path, version):
    """Map one ROS arm to seven channels through the same layout-driven pipeline."""
    source, reference, config = bag_fixture(tmp_path, version)
    settings = configure(config, ["arm"])
    for spec in settings["rosbag"]["signals"].values():
        spec.pop("joint_names", None)
        spec["indices"] = list(range(7))
    config.write_text(yaml.safe_dump(settings))
    info = json.loads(reference.read_text())
    for key in ("observation.state", "action"):
        info["features"][key]["shape"] = [7]
    reference.write_text(json.dumps(info))
    result = run(source, tmp_path / "out", reference, config)
    assert result["records"][0]["status"] == "accepted"
    table = pq.read_table(next((tmp_path / "out/dataset/data").rglob("*.parquet")))
    assert len(table["action"][0].as_py()) == 7


@pytest.mark.parametrize(
    "arms",
    [
        [{"name": "arm", "joint_count": 5}],
        [{"name": "arm", "gripper": False}],
        [{"name": "arm"}, {"name": "arm"}],
        [],
    ],
)
def test_invalid_robot_layout(tmp_path, arms):
    """Reject inconsistent layouts rather than guessing missing joints/grippers."""
    _, reference, config = fixture(tmp_path)
    settings = yaml.safe_load(config.read_text())
    settings["robot"] = {"arms": arms}
    config.write_text(yaml.safe_dump(settings))
    with pytest.raises(ValueError):
        load(reference, config)


def test_declared_single_arm_resolves_unambiguous_orders(tmp_path):
    """A single named arm supplies both orders without guessing another robot layout."""
    from robodata_prep.steps.processing import normalize

    _, reference, config = fixture(tmp_path)
    settings = configure(config, ["arm"])
    settings["target"].pop("arm_order")
    settings["source"].pop("arm_order")
    config.write_text(yaml.safe_dump(settings))
    info = json.loads(reference.read_text())
    for key in ("observation.state", "action"):
        info["features"][key]["shape"] = [7]
    reference.write_text(json.dumps(info))
    loaded = load(reference, config)
    assert loaded["target"]["arm_order"] == ["arm"]
    a = np.tile(np.array([1, 2, 3, 4, 5, 6, 50.0]), (3, 1))
    ep = Episode(
        0,
        {"observation.state": a.copy(), "action": a.copy()},
        {},
        {"observation.images.cam_high": np.zeros((3, 16, 16, 3), np.uint8)},
    )
    normalize(ep, loaded)
    assert np.array_equal(ep.signals["action"][:, :6], a[:, :6])
    assert np.allclose(ep.signals["action"][:, 6], 0.05)


@pytest.mark.parametrize("change", ["gripper_indices", "source_order", "three_arms"])
def test_conflicting_layout_config(tmp_path, change):
    """Reject conflicting gripper positions/orders and unsupported arm counts."""
    _, reference, config = fixture(tmp_path)
    settings = configure(config, ["left", "right"])
    if change == "gripper_indices":
        settings["gripper_indices"] = [5, 12]
    elif change == "source_order":
        settings["source"]["arm_order"] = ["left", "left"]
    else:
        settings["robot"]["arms"].append({"name": "third"})
    config.write_text(yaml.safe_dump(settings))
    with pytest.raises(ValueError):
        load(reference, config)
