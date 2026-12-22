# Using your own recordings

[Back to README](../README.md)

## Requirements

Python **>=3.10**. Runtime dependencies declared in `pyproject.toml` are NumPy, pandas, PyArrow, SciPy, PyYAML, Typer, Rich, Jinja2, Matplotlib, PyAV, h5py, and `rosbags>=0.10.11,<0.11`. The `lerobot` Python package is not required. Processing uses local files and needs no network service after installation.
## End-to-End Execution Flow

1. **Install the environment.** Use Python **3.10+** in a virtual environment and run `python -m pip install -e ".[dev]"` from the repository root. The package is named `procyon-robodata`; its primary command is `procyon`. The previous `robodata-prep` command remains a compatibility alias with the same subcommands/options. Reinstall after updating to register the new console entry point. Use `procyon --help` to check installation. The `dev` extra adds pytest and Ruff; runtime-only installation is `python -m pip install -e .`.

2. **Identify the input and prepare a small trial recording.** Run `procyon inspect /path/to/input`. Start with one short, representative real demonstration before processing a collection. For ROS, inspect topic names, message types, and counts; check message fields, joint order, and units against your collection code. For LeRobot, inspect the manifest. No real dataset is shipped. Optional generated test data is described under [Development and Tests](DEVELOPMENT.md).

3. **Write `config.yaml`.** Declare one or two arms, source/target gripper units and block order, and input-specific mappings. Use the [configuration guide](CONFIGURATION.md). Provide an official `meta/info.json` whose vector dimensions and camera schema match the intended training configuration. Feature names, shapes, dtypes and fps come from this reference; unknown physical semantics must be supplied explicitly.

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
