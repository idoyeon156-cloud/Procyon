# Assumptions and boundaries

- The official reference is supplied by the user; no Kai0 schema is bundled or inferred from the paper.
- Arm order and gripper units require explicit target configuration. An explicit robot.arms declaration supplies target order when target.arm_order is omitted; a single declared arm also uniquely determines source order. Source units may be inferred only with unambiguous magnitude evidence.
- Camera timestamps are decoded presentation timestamps, offset by dataset metadata for shared v3 videos.
- Input files are read only. Output must not overlap input. Dry runs do not create output files.
- Dataset statistics describe the exported data only; they are not model normalization statistics.
- Unknown feature layouts and missing timestamps fail explicitly instead of guessing.
- Dataset manifests and per-episode arrays are processed sequentially; video decoding is streaming.

## Implementation details and verified scope

- Built-in normalization supports one or two arms, each with exactly six joint channels followed by one gripper channel (7 or 14 dimensions). YAML robot.arms declares names; target/source arm_order declares block order. Other DoF counts, missing grippers and more than two arms are rejected. Legacy configs without robot.arms use their explicit target.arm_order.
- Output is always v2.1; reference codebase_version is recorded, not copied as the export version.
- Camera arrays use RGB HWC. Resolution mismatches are rejected; implicit resizing is deliberately unsupported.
- The synchronizer uses the first camera as phase anchor and restricts output to common stream overlap. max_gap_seconds is configurable.
- NaN/Inf and nonmonotonic clocks are fatal for the episode regardless of repair policy because interpolation cannot safely recover their semantics.
- Smoothing excludes configured gripper indices. Sparse velocity repair acts only on offending channels.
- Successful source metadata, tags and original stage boundaries are retained in provenance. Stage boundaries remain in source coordinates; trim start/stop records provide the conversion.
- Existing complete H.264 video streams are copied when selections and fps are unchanged; otherwise selected frames are encoded sequentially.
- Resume is per committed episode. It does not recover corrupted or manually deleted output files; use a new output directory in that case.
- The reference fixture tests do not establish compatibility with a real official Kai0 checkout. No official reference dataset was provided in this workspace.
- Local tests ran on Python 3.14; Python 3.10/3.11/3.12 are configured in CI but have not been run locally.

## ROS bag adapter extension

- ROS1 files and ROS2 metadata-bearing bag directories are read with rosbags 0.10.11; ROS is not installed or started.
- One bag is one episode by default. Explicit recording-time intervals may split each bag. Input directories discover only immediate ROS2 children and immediate ROS1 files.
- Camera timestamps and numeric streams are indexed per episode; image payloads are decoded lazily. Header timestamps are used only when explicitly requested.
- Independently sampled numeric source blocks are interpolated to the first block clock in their common overlap. The declared source order defines the concatenation order.
- ROS message/topic/field errors stop input reading with a clear error. They do not silently substitute zeros or guess action semantics.
- Raw depth/Bayer and compressedDepth image transports are unsupported; conventional RGB/mono and JPEG/PNG images are supported.
