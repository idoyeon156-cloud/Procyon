# Development and tests

[Back to README](../README.md)

The repository contains generated-data tests for maintainers; users do not need them to process their own recordings. No recorded hardware dataset is distributed. Generated demo folders are user output; keep them outside source control. Wheel packaging selects `robodata_prep*`; the built wheel contains runtime code and package metadata/license, not `tests/`, `configs/` or research data. YAML is user configuration, not a runtime dependency on the test suite.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check robodata_prep tests
```

**Previously recorded verification (carried over from the README):** 34 tests passed on the local Windows/Python 3.14 environment; Ruff passed. [GitHub Actions](../.github/workflows/tests.yml) configures Ubuntu with Python 3.10/3.11/3.12. Automatic GitHub Actions execution is currently disabled by the maintainer; tests remain available to run locally. Previous local test results do not establish that every CI environment passes.

The suite covers LeRobot v2.1/v3.0 shared files, HDF5, real serialized synthetic ROS1/ROS2 SQLite3/MCAP bags, single/dual layouts, padded RGB conversion and PNG decoding, 200 Hz to 30 Hz alignment, idle trimming, unit conversion, arm permutation, five-frame lag, sparse spike repair, gripper-preserving smoothing, invalid configuration, exclusions, workers, dry-run, input immutability and repeat-run determinism.

Windows sandbox paths containing `#` can trigger rosbags 0.10 SQLite URI errors. Use a test/bag path without `#`. The local verification used a workspace test directory:

```bash
python -c "from pathlib import Path; Path('tmp').mkdir(exist_ok=True)"
python -m pytest -q --basetemp tmp/readme-verification
```

The installed-package demo described in [Quickstart](../README.md#quickstart) replaces the previous test-fixture smoke command. For maintainer checks, `python -m pytest -q` still generates independent regression fixtures at runtime.

## Source Structure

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

See [assumptions](ASSUMPTIONS.md), [robot layouts](ROBOT_LAYOUTS.md), [ROS bag mapping](ROS_BAG.md), and the [implementation plan](PLAN.md).
