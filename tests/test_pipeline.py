"""Milestone and acceptance tests using generated, disposable input data."""

import numpy as np
import pyarrow.parquet as pq
import pytest
import yaml

from robodata_prep.adapters.readers import episodes
from robodata_prep.core.episode import Episode, Video
from robodata_prep.core.pipeline import hashes, run
from robodata_prep.io.video import timestamps
from robodata_prep.steps.processing import sync, teleop
from tests.synthetic import fixture


@pytest.mark.parametrize("kind", ["v2.1", "v3.0", "hdf5"])
def test_end_to_end(tmp_path, kind):
    """M1-M6: preserve input, reorder/convert, trim, align, report and resume."""
    source, reference, config = fixture(tmp_path, kind)
    before = hashes(source)
    output = tmp_path / "out"
    result = run(source, output, reference, config)
    assert result["records"][0]["status"] == "accepted"
    table = pq.read_table(next((output / "dataset/data").rglob("*.parquet")))
    values = np.array(table["observation.state"].to_pylist())
    assert values[0, 0] == pytest.approx(2)
    assert values[0, 7] == pytest.approx(0)
    assert values[0, 6] == pytest.approx(0.05)
    assert 3 < len(values) < 60
    vp = next((output / "dataset/videos").rglob("*.mp4"))
    assert len(timestamps(Video(vp))) == len(values)
    first = hashes(output)
    run(source, output, reference, config)
    assert hashes(output) == first
    assert hashes(source) == before
    assert len(list(episodes(output / "dataset", {}))) == 1
    assert "data:image/png;base64" in (output / "report.html").read_text()


@pytest.mark.parametrize("defect", ["nan", "timing"])
def test_bad_episode(tmp_path, defect):
    """M3: invalid episodes produce explicit exclusion reasons."""
    source, reference, config = fixture(tmp_path, defect=defect)
    result = run(source, tmp_path / "out", reference, config)
    assert result["records"][0]["status"] == "dropped"
    assert (tmp_path / "out/dropped_episodes.csv").read_text().count("\n") == 2


def test_missing_target_and_dry_run(tmp_path):
    """M4/M5: unresolved targets and dry runs never create output files."""
    source, reference, config = fixture(tmp_path)
    run(source, tmp_path / "dry", reference, config, dry_run=True)
    assert not (tmp_path / "dry").exists()
    settings = yaml.safe_load(config.read_text())
    settings["target"]["arm_order"] = None
    config.write_text(yaml.safe_dump(settings))
    with pytest.raises(ValueError, match="target.arm_order"):
        run(source, tmp_path / "out", reference, config)
    assert not (tmp_path / "out").exists()


def test_resampling_and_lag():
    """M2: align 200 Hz signals to 30 Hz cameras; M3: detect five-frame lag."""
    t = np.arange(401) / 200
    vt = np.arange(60) / 30
    ep = Episode(
        0,
        {"q": t[:, None]},
        {"q": t},
        {"cam": np.zeros((60, 2, 2, 3), np.uint8)},
        video_times={"cam": vt},
    )
    sync(ep, {"target": {"fps": 30}})
    assert len(ep.signals["q"]) == len(ep.selections["cam"]) == 60
    assert np.allclose(ep.signals["q"][:, 0], vt)
    rng = np.random.default_rng(2)
    action = rng.normal(size=(150, 14))
    state = np.vstack([np.zeros((5, 14)), action[:-5]])
    ep = Episode(0, {"action": action, "observation.state": state}, {}, {})
    _, evidence = teleop(ep, {"target": {"fps": 30}})
    assert evidence["median_lag_ms"] == pytest.approx(5000 / 30)


def test_parallel_and_fresh_determinism(tmp_path):
    """M5: process workers and fresh runs produce identical dataset bytes."""
    source, reference, config = fixture(tmp_path)
    run(source, tmp_path / "one", reference, config, workers=1)
    run(source, tmp_path / "two", reference, config, workers=2)
    left, right = hashes(tmp_path / "one"), hashes(tmp_path / "two")
    diagnostics = {}
    if left != right:
        import hashlib

        import av

        for name in left:
            if left[name] == right.get(name) or not name.endswith(".mp4"):
                continue
            details = []
            for folder in ("one", "two"):
                path = tmp_path / folder / name
                with av.open(str(path)) as video:
                    packets = [
                        hashlib.sha256(bytes(p)).hexdigest() for p in video.demux(video=0) if p.size
                    ]
                    metadata = dict(video.metadata)
                with av.open(str(path)) as video:
                    pixels = hashlib.sha256(
                        b"".join(
                            f.to_ndarray(format="rgb24").tobytes() for f in video.decode(video=0)
                        )
                    ).hexdigest()
                details.append(
                    {"packet_hashes": packets, "metadata": metadata, "pixel_hash": pixels}
                )
            diagnostics[name] = details
    if diagnostics:
        import json
        import os
        import shutil
        from pathlib import Path

        for name, details in diagnostics.items():
            print(
                json.dumps(
                    {
                        "video": name,
                        "packets_equal": details[0]["packet_hashes"] == details[1]["packet_hashes"],
                        "pixels_equal": details[0]["pixel_hash"] == details[1]["pixel_hash"],
                        "metadata": [d["metadata"] for d in details],
                    }
                )
            )
            if os.environ.get("RUNNER_TEMP"):
                destination = Path(os.environ["RUNNER_TEMP"]) / "procyon-video-debug"
                destination.mkdir(exist_ok=True)
                for folder in ("one", "two"):
                    shutil.copyfile(tmp_path / folder / name, destination / (folder + ".mp4"))
    assert left == right, diagnostics


def test_spike_policy_and_smoothing():
    """M3/M4: interpolate sparse spikes and never smooth gripper channels."""
    from robodata_prep.steps.processing import clean, validate

    t = np.arange(80) / 30
    state = np.tile((np.arange(80) * 0.01)[:, None], (1, 14))
    state[:, [6, 13]] = np.arange(80)[:, None] % 2
    state[40, 0] += 10
    ep = Episode(0, {"observation.state": state.copy()}, {"observation.state": t}, {})
    config = {
        "target": {"fps": 30, "features": {}},
        "gripper_indices": [6, 13],
        "checks": {"physical": {"max_velocity": 100, "on_fail": "fix", "max_spike_frames": 2}},
        "clean": {"trim_idle": False, "smoothing": {"enabled": True, "cutoff_hz": 3}},
    }
    validate(ep, config)
    clean(ep, config)
    assert ep.signals["observation.state"][40, 0] == pytest.approx(0.4, abs=0.01)
    assert np.array_equal(ep.signals["observation.state"][:, [6, 13]], state[:, [6, 13]])
    assert "smoothing_before" in ep.metadata


def test_cli(tmp_path):
    """Installed-equivalent CLI supports profile extraction and no-write preview."""
    from typer.testing import CliRunner

    from robodata_prep.cli import app

    source, reference, config = fixture(tmp_path)
    runner = CliRunner()
    result = runner.invoke(
        app, ["make-profile", "--reference", str(reference), "--out", str(tmp_path / "p.yaml")]
    )
    assert result.exit_code == 0, result.output
    assert yaml.safe_load((tmp_path / "p.yaml").read_text())["target"]["arm_order"] is None
    result = runner.invoke(
        app,
        [
            "run",
            str(source),
            "--out",
            str(tmp_path / "preview"),
            "--reference",
            str(reference),
            "--config",
            str(config),
            "--dry-run",
        ],
    )
    assert result.exit_code == 0, result.output
    assert not (tmp_path / "preview").exists()


def test_v3_shared_files(tmp_path):
    """M6: split multiple episodes in one table and shared video by metadata bounds."""
    import pyarrow as pa

    from robodata_prep.io.video import encode

    source, reference, config = fixture(tmp_path, "v3.0")
    data = next((source / "data").rglob("*.parquet"))
    first = pq.read_table(data).to_pydict()
    second = {**first, "episode_index": [1] * 60}
    pq.write_table(pa.concat_tables([pa.table(first), pa.table(second)]), data)
    video = next((source / "videos").rglob("*.mp4"))
    encode(np.zeros((120, 16, 16, 3), np.uint8), range(120), video, 30)
    meta = next((source / "meta/episodes").rglob("*.parquet"))
    key = "videos/observation.images.cam_high/"
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "episode_index": 0,
                    "length": 60,
                    key + "from_timestamp": 0.0,
                    key + "to_timestamp": 2.0,
                },
                {
                    "episode_index": 1,
                    "length": 60,
                    key + "from_timestamp": 2.0,
                    key + "to_timestamp": 4.0,
                },
            ]
        ),
        meta,
    )
    result = run(source, tmp_path / "out", reference, config)
    assert [r["status"] for r in result["records"]] == ["accepted", "accepted"]
    assert len(list((tmp_path / "out/dataset/data").rglob("*.parquet"))) == 2
