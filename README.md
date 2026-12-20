# Procyon

[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue)](pyproject.toml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)


[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
![Input](https://img.shields.io/badge/input-ROS%201%20%7C%20ROS%202%20%7C%20HDF5%20%7C%20LeRobot-informational)
![Output](https://img.shields.io/badge/output-LeRobot%20v2.1-orange)
![Target](https://img.shields.io/badge/target-Kai0%20(unofficial)-lightgrey)
![Status](https://img.shields.io/badge/status-alpha-yellow)

**Prepare robot teleoperation recordings as a reference-driven LeRobot v2.1 dataset, with an audit trail of changes and exclusions.**

Procyon is a Python CLI and library for synchronizing, checking, cleaning, and normalizing demonstrations before model training. It reads LeRobot, mapped HDF5, and ROS 1/ROS 2 recordings. Its built-in robot layout supports one or two arms, each with **six joint channels and one gripper channel**.

## What is Procyon?

**Procyon is an open-source data preparation tool that converts robot teleoperation recordings into cleaned LeRobot datasets for imitation learning.**

It synchronizes camera and joint recordings, trims idle periods, detects faulty demonstrations, and standardizes feature names, arm order, gripper units, and data types against a reference schema. It produces a LeRobot v2.1 dataset alongside a report documenting every transformation and exclusion.

Procyon accepts ROS 1/ROS 2 bags, mapped HDF5 files, and LeRobot datasets. It supports single-arm and dual-arm configurations, with six joints and one gripper per arm, and is designed to prepare data for Kai0/openpi training workflows.

## Real-data synchronization example

![Actual episode_002 ROS bag timestamps aligned to 30 FPS, with numeric interpolation and nearest-image selection](docs/img/episode-002-sync.gif)

An actual public ROS 1 recording, `corner/episode_002`, synchronized to **30 FPS** with Procyon. The slowed excerpt shows numeric interpolation and nearest-camera-frame selection; orange marks reused source images.

**Data credit:** [renbin1 / Piper Active Vision 100](https://huggingface.co/datasets/renbin1/piper-active-vision-100), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). The recordings were collected and published by the dataset contributor, not by the Procyon maintainers. This GIF adapts the data through resampling, excerpting, overlays, and slowed playback. Its dataset-derived content remains subject to the noncommercial source license, separately from Procyon's Apache-2.0 software license. See [source and attribution details](docs/img/episode-002-sync.NOTICE.md).

## Requirements

Python **>=3.10**. Runtime dependencies declared in `pyproject.toml` are NumPy, pandas, PyArrow, SciPy, PyYAML, Typer, Rich, Jinja2, Matplotlib, PyAV, h5py, and `rosbags>=0.10.11,<0.11`. The `lerobot` Python package is not required. Processing uses local files and needs no network service after installation.

## Compatibility Matrix

### Arm Configuration

| Configuration | Built-in support | Vector layout | What you must configure |
| --- | --- | --- | --- |
| Single-arm, 6 joint DoF + 1 gripper | Supported through YAML | 7 channels per state/action vector | One `robot.arms` entry; reference shape `[7]`; source mappings and units |
| Bimanual / dual-arm, 6 joint DoF + 1 gripper per arm | Supported through YAML | 14 channels: two consecutive 7-channel blocks | Two arm entries; reference shape `[14]`; source/target block order |
| Arm with 7 joint DoF + gripper, another DoF count, or no gripper | Not supported by the built-in normalizer | Not covered | Custom normalization/layout implementation required |
| More than two arms | Not supported | Not covered | Custom layout implementation required |

“7 channels” means **6 joint DoF + gripper**, not a 7-DoF arm. AgileX PiPER-style single/dual layouts fit this representation when recorded accordingly. Names such as SO-100 or ALOHA do not establish compatibility: check the actual joint count, command semantics, units, and recording format. There are no bundled hardware drivers or brand-specific hardware certification tests.

### Data Format / Middleware

| Input | Status | Accepted input and requirements | Additional adapter needed? |
| --- | --- | --- | --- |
| LeRobot v2.1 | Supported | Dataset root with `meta/info.json`, per-episode parquet and referenced videos | No, for the implemented layout |
| LeRobot v3.0 | Supported | Dataset root with shared parquet/video files and episode metadata | No; shared multi-episode files are tested |
| ACT/ALOHA-style HDF5 | Supported with YAML mapping | Directory of `.hdf5`/`.h5` episodes; explicit signal/image paths and timestamps; NHWC image arrays | No for this layout; other HDF5 encodings require an adapter |
| ROS 1 | Supported | A `.bag` file or a parent directory containing `.bag` files | No; configure topics and fields |
| ROS 2, SQLite3 (`.db3`) | Supported | **Bag directory containing `metadata.yaml`** and storage files | No; configure topics and fields |
| ROS 2, MCAP (`.mcap`) | Supported | **Bag directory containing `metadata.yaml`** and storage files | No; configure topics and fields |
| Standalone ROS 2 `.db3` or `.mcap` file without bag metadata | Not accepted by current discovery | Supply a complete metadata-bearing bag directory | Discovery/adapter extension required for direct standalone input |
| Other recording formats | Not implemented | Custom reader yielding common `Episode` objects | Adapter required |

ROS input uses `rosbags`; a ROS installation, `roscore`, bag playback, and a ROS 2 daemon are not required. Output is **LeRobot v2.1**, including when the input or reference is v3.0.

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

For your own recordings, continue with the execution flow below. The demo reference is synthetic, not an official Kai0 schema.

<details>
<summary>View the actual demo report screenshot</summary>

![Generated demo report: accepted episodes, exclusions and transformations](docs/img/report.png)

</details>

## End-to-End Execution Flow

1. **Install the environment.** Use Python **3.10+** in a virtual environment and run `python -m pip install -e ".[dev]"` from the repository root. The package is named `procyon-robodata`; its primary command is `procyon`. The previous `robodata-prep` command remains a compatibility alias with the same subcommands/options. Reinstall after updating to register the new console entry point. Use `procyon --help` to check installation. The `dev` extra adds pytest and Ruff; runtime-only installation is `python -m pip install -e .`.

2. **Identify the input and prepare a small trial recording.** Run `procyon inspect /path/to/input`. Start with one short, representative real demonstration before processing a collection. For ROS, inspect topic names, message types, and counts; check message fields, joint order, and units against your collection code. For LeRobot, inspect the manifest. No real dataset is shipped. Optional generated test data is described under [Development and Tests](#development-and-tests).

3. **Write `config.yaml`.** Declare one or two arms, source/target gripper units and block order, and input-specific mappings. Use the [configuration section](#configuration) below. Provide an official `meta/info.json` whose vector dimensions and camera schema match the intended training configuration. Feature names, shapes, dtypes and fps come from this reference; unknown physical semantics must be supplied explicitly.

4. **Preview or validate.** To exercise synchronization, cleaning, and normalization without creating output files:

   ```bash
   procyon run /path/to/input --out /path/to/prepared --reference /path/to/official/meta/info.json --config config.yaml --dry-run
   ```

   For checks on adapter-read episode signals without pipeline transformations instead:

   ```bash
   procyon validate /path/to/input --reference /path/to/official/meta/info.json --config config.yaml
   ```

   `validate` prints JSON results without running the pipeline SYNC, CLEAN or NORMALIZE steps. An input adapter may still assemble independently sampled source blocks while reading (for example, ROS `sources`). It does not replace an end-to-end dry run. Resolve mapping/schema errors and review exclusions before proceeding.

5. **Run preprocessing.** Remove `--dry-run`; optionally select the number of worker processes:

   ```bash
   procyon run /path/to/input --out /path/to/prepared --reference /path/to/official/meta/info.json --config config.yaml --workers 2
   ```

   Use a fresh output directory when changing inputs or configuration. An identical rerun resumes from recorded episodes automatically; there is no `--resume` flag.

6. **Review the dataset and quality report.** Inspect `/path/to/prepared/dataset`, open `report.html`, read `dropped_episodes.csv`, and verify exported videos against the trajectories. Accepted episodes have aligned rows and selected video frames. Check `dataset/meta/`, `dataset/data/`, and `dataset/videos/` before connecting the dataset to your training loader. Follow [Kai0/openpi Handoff](#kai0openpi-handoff) for the remaining training preparation.

## Configuration

`--reference` and `--config` are both required for `run` and `validate`. `config.yaml` is a user-chosen filename, not a special built-in file. Paths are interpreted relative to the working directory unless absolute.

### Reference schema and robot layout

The reference supplies `features`, `fps`, and its declared `codebase_version`. Configuration may supply target arm order, gripper unit, and codec; overriding reference feature shapes or fps through YAML is not implemented. `make-profile` extracts the reference and leaves ambiguous semantics unresolved:

```bash
procyon make-profile --reference /path/to/official/meta/info.json --out profile.yaml
```

Complete those semantics and add your adapter mappings before using the extracted profile. `info.json` does not establish arm order or physical units by itself.

The following `config.yaml` illustrates a **single-arm ROS recording**. Topic names, units, and the camera feature name are illustrative: replace them with verified values. The reference must declare `[7]` state/action features and the matching camera key/resolution.

```yaml
robot_type: single_arm_6dof
robot:
  arms:
    - {name: arm, joint_count: 6, gripper: true}
  features: [observation.state, action]

target:
  arm_order: [arm]
  gripper_unit: m
source:
  arm_order: [arm]
  gripper_unit: mm

steps: [sync, validate, clean, normalize]
rosbag:
  typestore: ROS2_HUMBLE
  timestamp: bag
  instruction: "Pick up the object"
  signals:
    observation.state:
      topic: /follower/joint_states
      field: position
      indices: [0, 1, 2, 3, 4, 5, 6]
    action:
      topic: /leader/joint_states
      field: position
      indices: [0, 1, 2, 3, 4, 5, 6]
  cameras:
    observation.images.cam_high:
      topic: /camera/image_raw

sync:
  max_gap_seconds: 0.2
clean:
  trim_idle: true
  margin_frames: 2
  min_length: 10
  smoothing:
    enabled: false
```

Each arm block must be `[q1, q2, q3, q4, q5, q6, gripper]`. Gripper indices are computed as `[6]` or `[6, 13]`. Units supported for gripper conversion are `m` and `mm`; rotary joint angles are not automatically converted from degrees to radians. Explicit source gripper units take priority over magnitude inference; disagreement produces a check warning.

For **dual-arm** data, replace the layout/order declarations with:

```yaml
robot:
  arms:
    - {name: left, joint_count: 6, gripper: true}
    - {name: right, joint_count: 6, gripper: true}
target:
  arm_order: [left, right]
  gripper_unit: m
source:
  arm_order: [right, left]
  gripper_unit: mm
```

This fragment is a replacement for those sections, not a second full configuration. Supply 14-channel input features and a `[14]` reference. If ROS arms are on independent topics, use an ordered `sources` list for each feature:

```yaml
# Under rosbag.signals; this list matches source.arm_order: [right, left].
observation.state:
  sources:
    - {topic: /follower/right/joint_states, field: position, indices: [0, 1, 2, 3, 4, 5, 6]}
    - {topic: /follower/left/joint_states, field: position, indices: [0, 1, 2, 3, 4, 5, 6]}
```

Map `action` independently to the appropriate leader/command sources. If grippers are separate topics, append their scalar fields in the correct block positions. The adapter never decides which topic represents the intended action target.

An explicit `robot.arms` list supplies the target order when `target.arm_order` is omitted. A single declared arm also makes source order unambiguous. For two arms, specify source order or provide unambiguous feature names. Reference/layout dimension mismatches fail before output creation; no synthetic arm channels are padded in.

### ROS topics, clocks, and episodes

- `field` supports dotted message fields. Select vector channels with `indices` or with `joint_names` and optional `names_field` (default: `name`). Named selection takes priority over indices. Optional `scale` and `offset` apply to extracted numeric values.
- Independent numeric `sources` are concatenated in declared order after linear interpolation to the first source's clock within common overlap. Use this for joint vectors, not multi-source quaternion interpolation.
- `timestamp: bag` uses recording time; `header` uses `header.stamp`. Each source/camera can override the default. Header mode has no silent fallback. Selected device clocks must already share a time domain.
- By default, one bag is one episode. Optional `rosbag.episodes` entries `{start: 2.0, stop: 18.0, instruction: "Pick up the object"}` select half-open recording-time intervals relative to the bag's first message. They use recording time even in header-clock mode. The same intervals apply to every discovered bag.
- Accepted images: raw `rgb8`, `bgr8`, `rgba8`, `bgra8`, `mono8`, and conventional JPEG/PNG `CompressedImage`. Depth, Bayer and compressedDepth transports are unsupported.
- ROS2 fallback definitions use `rosbag.typestore`; embedded definitions are read by AnyReader. Optional `rosbag.custom_types` maps normalized message names to inline `.msg` definitions.

A parent input directory discovers immediate `.bag` files and immediate ROS2 child directories containing `metadata.yaml`. Storage files inside a split ROS2 bag remain one recording. Discovery is not recursively applied to an arbitrary directory tree.

See [ROS bag details](docs/ROS_BAG.md) and the existing [dual-arm ROS configuration](configs/rosbag_piper_kai0.yaml).

### HDF5 and LeRobot mappings

For HDF5, replace the ROS section with explicit dataset paths. Every signal and image stream needs timestamps in seconds:

```yaml
hdf5_map:
  signals:
    observation.state: /observations/qpos
    action: /action
  timestamps:
    observation.state: /joint_timestamps
    action: /action_timestamps
  images:
    observation.images.cam_high: /observations/images/cam_high
  video_timestamps:
    observation.images.cam_high: /camera_timestamps
```

Images must be NHWC arrays. HDF5 signal arrays are loaded per episode; image frames are read lazily. LeRobot uses its manifest paths and feature names. Optional `key_map` maps **target feature name to source feature name**. If target robot feature names differ, update `robot.features` as well. The built-in idle and teleop checks have their own configurable `state_key` / `action_key` settings; adjust them when using nonstandard source names.

Optional `sidecar: /path/to/episodes.json` accepts a JSON array or CSV keyed by `episode_index`. It can supply instruction, success, tags, and stage metadata. `success: false` excludes an episode. Missing sidecar entries are recorded as defaulted. Stage boundaries are retained in source coordinates in provenance, alongside trim offsets; automatic stage relabeling is not implemented.

## Processing and Failure Policies

The runner requires registered `sync`, `validate`, `clean`, and `normalize` steps in that order; additional registered steps may be inserted. Reading, writing and reporting are orchestrated around them.

| Stage | Current behavior |
| --- | --- |
| Read | Adapter produces an episode with numeric streams, clocks and lazy video references |
| Sync | Common overlap, first camera phase anchor, reference fps; linear numeric interpolation and nearest-frame selection; configured quaternion groups use SLERP |
| Validate | Schema, timing, physical values/velocities/optional joint limits, gripper units, teleop lag and idle checks |
| Clean | Failure-policy handling, sparse spike interpolation, success filtering, idle head/tail trimming, minimum length, optional joint smoothing |
| Normalize | Configured arm block permutation, gripper unit conversion, feature renaming and dtype casting; optional numeric axis permutation |
| Write | Incremental v2.1 parquet, MP4 and metadata export |
| Report | Per-episode checks/changes, exclusions and embedded plots |

Per-check settings live under `checks.<name>` and accept `on_fail: drop_episode | fix | warn_only`. Unsupported repairs fail instead of silently changing data. Synchronization rejects nonfinite values, invalid clocks, disjoint streams and excessive gaps before checks; `warn_only` cannot override these prerequisites. ROS mapping/reader errors stop input reading rather than silently synthesizing missing values.

Physical velocity thresholds operate on synchronized **source units**. Defaults do not provide robot-specific safety limits: configure `checks.physical.max_velocity` and optional `joint_limits` for your collection. Teleop lag is estimated and reported, not automatically compensated. Idle thresholds and margins require review on actual demonstrations.

Smoothing is off by default. Enable it with `clean.smoothing.enabled: true` and `cutoff_hz`; it uses zero-phase Butterworth filtering and excludes grippers. Reports include a first-channel trajectory plot per feature, a before/after cleaning comparison on the original synchronized time axis for the selected source state key, before/after overlays when smoothing is enabled, and a velocity distribution. This is not a plot of every joint or a complete automated dataset-quality certification.

Output videos default to H.264 MP4 (`yuv420p`). Untouched standalone H.264 videos with matching clocks/selections may be copied; other selections are decoded and encoded sequentially. Reference image dimensions/axes must already match RGB HWC input: automatic image resizing is not implemented.

## CLI Reference

| Command | Required arguments/options | Optional options |
| --- | --- | --- |
| `demo` | No external input/reference/config required | `--out procyon-demo` |
| `run INPUT` | `--out PATH --reference INFO_JSON --config YAML` | `--input-format auto`, `--dry-run`, `--workers 1` |
| `inspect INPUT` | Input path | No adapter configuration option |
| `validate INPUT` | `--reference INFO_JSON --config YAML` | `--input-format auto` |
| `make-profile` | `--reference INFO_JSON --out YAML` | None |
| `report OUT_DIR` | Existing output root containing `provenance.json` | None |

`--input-format` accepts `auto`, `lerobot`, `v2.1`, `v3.0`, `hdf5`, `rosbag`, `ros1`, and `ros2`. The `lerobot` spelling invokes automatic detection; `ros1` and `ros2` are aliases of the unified bag adapter, not strict version filters. Prefer `auto`. `INPUT` can be a ROS1 file despite the internal CLI argument name `input_dir`.

`run --dry-run` creates no output files and prints proposed results. There is no built-in upload, hardware recording, training, interactive mapping wizard or ROS playback command. `report` regenerates HTML from existing provenance; it does not rerun preprocessing.

## Output Layout

```text
prepared/
  dataset/
    data/chunk-000/episode_000000.parquet
    videos/chunk-000/<camera_key>/episode_000000.mp4
    meta/
      info.json
      episodes.jsonl
      tasks.jsonl
      episodes_stats.jsonl
  report.html
  validation.json
  provenance.json
  dropped_episodes.csv
  next_steps.md
```

`dataset/` is the training-data root. Accepted episodes receive contiguous output indices; provenance retains their source IDs. `episodes_stats.jsonl` contains descriptive numeric feature statistics, not model training normalization assets. The self-contained HTML embeds its plots and does not require a web service.

Inputs are read only. Work is bounded by episodes/batches rather than the whole dataset; numeric arrays, timestamp indices and report records still occupy memory. `--workers N` processes bounded batches in separate processes while the parent writes results in source order. This is not constant-memory processing of arbitrarily long individual episodes.

Resume compares input hashes, sidecar content, resolved configuration and tool version against provenance. It skips previously recorded episode processing but can still read inputs while iterating the adapter. It does not verify or repair corrupted/deleted committed output files. Use a new output location for changed inputs/configuration or damaged output. Determinism and repeat-run byte equality are tested on synthetic fixtures, not guaranteed across different dependency/platform versions.

## Kai0/openpi Handoff

1. Review accepted episodes and exported videos before training.
2. Configure your Kai0/openpi checkout to load the exported `dataset/` root and map its state, action, task text and camera features correctly.
3. Confirm the policy/data transforms support the robot's dimensions and semantics. A 7-channel export does not make an existing dual-arm policy compatible with a single-arm robot.
4. Compute training normalization statistics using that checkout's own tools, then verify data loading and a small training run before full training.

`next_steps.md` repeats the handoff guidance. See the [Kai0 repository](https://github.com/OpenDriveLab/kai0) for model-specific setup. Stage Advantage labels, AWBC preparation, deployment control and model arithmetic are outside Procyon's implemented preprocessing flow.

## Development and Tests

The repository contains generated-data tests for maintainers; users do not need them to process their own recordings. No recorded hardware dataset is distributed. Generated demo folders are user output; keep them outside source control. Wheel packaging selects `robodata_prep*`; the built wheel contains runtime code and package metadata/license, not `tests/`, `configs/` or research data. YAML is user configuration, not a runtime dependency on the test suite.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check robodata_prep tests
```

**Verification for this README revision:** 34 tests passed on the local Windows/Python 3.14 environment; Ruff passed. [GitHub Actions](.github/workflows/tests.yml) configures Ubuntu with Python 3.10/3.11/3.12. Automatic GitHub Actions execution is currently disabled by the maintainer; tests remain available to run locally. Previous local test results do not establish that every CI environment passes.

The suite covers LeRobot v2.1/v3.0 shared files, HDF5, real serialized synthetic ROS1/ROS2 SQLite3/MCAP bags, single/dual layouts, padded RGB conversion and PNG decoding, 200 Hz to 30 Hz alignment, idle trimming, unit conversion, arm permutation, five-frame lag, sparse spike repair, gripper-preserving smoothing, invalid configuration, exclusions, workers, dry-run, input immutability and repeat-run determinism.

Windows sandbox paths containing `#` can trigger rosbags 0.10 SQLite URI errors. Use a test/bag path without `#`. The local verification used a workspace test directory:

```bash
python -c "from pathlib import Path; Path('tmp').mkdir(exist_ok=True)"
python -m pytest -q --basetemp tmp/readme-verification
```

The installed-package demo described in [Quickstart](#quickstart) replaces the previous test-fixture smoke command. For maintainer checks, `python -m pytest -q` still generates independent regression fixtures at runtime.

### Source Structure

```text
robodata_prep/
  cli.py                     # Typer commands (procyon and robodata-prep alias)
  demo.py                    # Offline synthetic demo, no test-suite dependency
  core/episode.py            # Episode and plugin registries
  core/pipeline.py           # Execution, hashing and resume
  adapters/readers.py        # LeRobot/HDF5 readers and dispatch
  adapters/rosbag.py         # ROS1/ROS2 mapping and lazy images
  profiles/loader.py         # Reference extraction and configuration loading
  profiles/layout.py         # Single/dual 6DoF + gripper layouts
  steps/processing.py        # Registered steps and checks
  steps/write_lerobot.py     # v2.1 export
  io/video.py                # Streaming frame selection and encoding
  report/html.py             # Embedded plots and HTML
configs/                     # Editable configuration examples
tests/                      # Runtime-generated fixtures and regression tests
docs/                       # Assumptions and input/layout details
```

Python extensions register callables through `ADAPTERS`, `STEPS`, or `CHECKS` in `core/episode.py`. Steps and checks currently share `steps/processing.py`; there are no separate check-module packages or external plugin auto-discovery mechanism.

See [assumptions](docs/ASSUMPTIONS.md), [robot layouts](docs/ROBOT_LAYOUTS.md), [ROS bag mapping](docs/ROS_BAG.md), and the [implementation plan](docs/PLAN.md).

## License

Procyon is licensed under [Apache-2.0](LICENSE). Input datasets and model assets retain their own licenses; no rights to third-party robot recordings or Kai0 data are granted by this software license.
