# Detailed compatibility

[Back to README](../README.md)

## Arm Configuration

| Configuration | Built-in support | Vector layout | What you must configure |
| --- | --- | --- | --- |
| Single-arm, 6 joint DoF + 1 gripper | Supported through YAML | 7 channels per state/action vector | One `robot.arms` entry; reference shape `[7]`; source mappings and units |
| Bimanual / dual-arm, 6 joint DoF + 1 gripper per arm | Supported through YAML | 14 channels: two consecutive 7-channel blocks | Two arm entries; reference shape `[14]`; source/target block order |
| Arm with 7 joint DoF + gripper, another DoF count, or no gripper | Not supported by the built-in normalizer | Not covered | Custom normalization/layout implementation required |
| More than two arms | Not supported | Not covered | Custom layout implementation required |

“7 channels” means **6 joint DoF + gripper**, not a 7-DoF arm. AgileX PiPER-style single/dual layouts fit this representation when recorded accordingly. Names such as SO-100 or ALOHA do not establish compatibility: check the actual joint count, command semantics, units, and recording format. There are no bundled hardware drivers or brand-specific hardware certification tests.

## Data Format / Middleware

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
