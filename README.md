# Procyon

[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue)](pyproject.toml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)


[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
![Input](https://img.shields.io/badge/input-ROS%201%20%7C%20ROS%202%20%7C%20HDF5%20%7C%20LeRobot-informational)
![Output](https://img.shields.io/badge/output-LeRobot%20v2.1-orange)
![Target](https://img.shields.io/badge/target-Kai0%20(unofficial)-lightgrey)
![Status](https://img.shields.io/badge/status-alpha-yellow)

Robot demonstrations can contain mismatched timestamps, idle segments, and invalid values that are easy to miss before training. **Procyon aligns, checks, and cleans these recordings into a reference-driven LeRobot dataset, recording changes and exclusions for review.**

Procyon is a Python CLI and library that reads LeRobot, mapped HDF5, and ROS 1/ROS 2 recordings and exports **LeRobot v2.1**. It synchronizes numeric streams and camera frames, repairs supported sparse spikes, trims idle head/tail segments, and normalizes configured arm order and gripper units. An HTML report and provenance records let you review the result before training.

## Real-data synchronization example

![Actual episode_002 ROS bag timestamps aligned to 30 FPS, with numeric interpolation and nearest-image selection](docs/img/episode-002-sync.gif)

An actual public ROS 1 recording, `corner/episode_002`, synchronized to **30 FPS** with Procyon. The slowed excerpt shows numeric interpolation and nearest-camera-frame selection; orange marks reused source images.

**Data credit:** [renbin1 / Piper Active Vision 100](https://huggingface.co/datasets/renbin1/piper-active-vision-100), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). The recordings were collected and published by the dataset contributor, not by the Procyon maintainers. This GIF adapts the data through resampling, excerpting, overlays, and slowed playback. Its dataset-derived content remains subject to the noncommercial source license, separately from Procyon's Apache-2.0 software license. See [source and attribution details](docs/img/episode-002-sync.NOTICE.md).

## Quickstart

Try the entire pipeline without robot hardware or downloads:

1. Install from a source checkout:

   ```bash
   python -m pip install -e .
   ```

2. Generate synthetic recordings and process them:

   ```bash
   procyon demo
   ```

3. Open `procyon-demo/prepared/report.html` in your browser:

   ```bash
   python -c "import webbrowser; from pathlib import Path; webbrowser.open(Path('procyon-demo/prepared/report.html').resolve().as_uri())"
   ```

The demo creates idle padding, a sparse joint spike, and an episode containing NaN. Two episodes are accepted and one is excluded. It writes raw recordings, an illustrative reference/configuration, the processed dataset, and the real report locally. No dataset/model download or `tests/` import is needed. Use `procyon demo --out /path/to/new-demo` to choose a location. Existing nonempty directories are refused.

![Before and after cleaning the same synthetic episode](docs/img/before-after.png)

*Actual demo output: same episode, source channel and original synchronized timeline. Gray spans show trimmed idle; the orange spike is interpolated in the green cleaned trajectory. Joint units remain source units in this comparison. Arm permutation and gripper conversion are recorded separately in provenance.*

For your own recordings, follow the [guide to using your own recordings](docs/GETTING_STARTED.md). The demo reference is synthetic, not an official Kai0 schema.

## Compatibility

Python **>=3.10** is required. Processing uses local files and needs no network service after installation. Neither a ROS installation nor the `lerobot` Python package is required.

| Input or layout | Support |
| --- | --- |
| LeRobot v2.1 / v3.0 | Supported; output is always v2.1 |
| ACT/ALOHA-style HDF5 | Explicit YAML signal/image paths and timestamps; NHWC images |
| ROS 1 | `.bag` file or parent directory of bags; configure topics and fields |
| ROS 2 SQLite3 / MCAP | Bag directory with `metadata.yaml`; configure topics and fields |
| Single arm | Six joint channels + one gripper; 7-channel state/action vectors |
| Dual arm | Six joint channels + one gripper per arm; 14-channel state/action vectors |

Seven channels means **six joint DoF plus a gripper**, not a 7-DoF arm. Other joint counts and more than two arms require a custom layout implementation. Standalone ROS 2 storage files without bag metadata are not accepted. See the [detailed compatibility tables](docs/COMPATIBILITY.md) for discovery rules, adapter requirements, and hardware caveats.

## Use your own recordings

Start with one short demonstration, inspect its signals, and configure source mappings, units, and arm order. Both `--reference` and `--config` are required: the reference `meta/info.json` supplies the target features, shapes, dtypes, and fps.

```bash
procyon inspect /path/to/input
procyon run /path/to/input --out /path/to/prepared --reference /path/to/official/meta/info.json --config config.yaml --dry-run
```

Follow the [execution guide](docs/GETTING_STARTED.md) to configure and preview the pipeline, write the dataset, and review `report.html`, `provenance.json`, and `dropped_episodes.csv`. Remove `--dry-run` to write output. The exported training-data root is `prepared/dataset/`.

The project targets Kai0/openpi data preparation. **Integration with a real official Kai0 training checkout has not been verified**; exported format compatibility is covered by synthetic tests. Procyon does not train models or compute training normalization statistics. Review the [training handoff](docs/GETTING_STARTED.md#kai0openpi-handoff) before connecting the export to your training loader.

Checks and repairs have defined limits: teleop lag is reported without automatic compensation, smoothing is off by default, and physical thresholds need values appropriate to your robot and source units. See [processing and failure policies](docs/PROCESSING.md) before processing a collection.

## Documentation

| Guide | Contents |
| --- | --- |
| [Using your own recordings](docs/GETTING_STARTED.md) | Installation, end-to-end workflow, CLI reference, output layout, resume, and training handoff |
| [Configuration](docs/CONFIGURATION.md) | Reference schema, single/dual-arm YAML, ROS clocks/topics, HDF5 mappings, and sidecars |
| [Processing and failure policies](docs/PROCESSING.md) | Synchronization, validation, repairs, exclusions, normalization, and video export |
| [Detailed compatibility](docs/COMPATIBILITY.md) | Supported layouts, formats, and adapter requirements |
| [ROS bag details](docs/ROS_BAG.md) | Numeric/image mappings, timestamps, custom messages, and episodes |
| [Robot layouts](docs/ROBOT_LAYOUTS.md) | Arm ordering and gripper conversion |
| [Development and tests](docs/DEVELOPMENT.md) | Test coverage, packaging, source structure, and extension registries |

See also [assumptions](docs/ASSUMPTIONS.md), [release checks](docs/RELEASE_CHECKS.md), and the [implementation plan](docs/PLAN.md). Editable examples are in [`configs/`](configs/).

## Development

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check robodata_prep tests
```

See the [development guide](docs/DEVELOPMENT.md) for coverage, platform notes, and the recorded verification environment.

## License

Procyon is licensed under [Apache-2.0](LICENSE). Input datasets and model assets retain their own licenses; no rights to third-party robot recordings or Kai0 data are granted by this software license.
