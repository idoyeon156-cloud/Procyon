# Processing and failure policies

[Back to README](../README.md)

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
