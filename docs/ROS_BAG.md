# ROS bag input

Procyon reads ROS1 `.bag` files and ROS2 bag directories containing `metadata.yaml` (SQLite3 `.db3` or MCAP storage). ROS itself is not required. Install/update the project with `python -m pip install -e '.[dev]'` to install the `rosbags` dependency.

```powershell
# Inspect recorded topics before writing your mapping.
robodata-prep inspect C:\data\episode.bag
robodata-prep inspect C:\data\ros2_episode

robodata-prep run C:\data\episode.bag --out C:\data\prepared `
  --reference C:\official\meta\info.json `
  --config configs/rosbag_piper_kai0.yaml --input-format auto --dry-run
```

A parent directory containing `.bag` files and/or immediate ROS2 bag subdirectories is also supported. Each discovered bag is one episode, sorted by path. ROS2 split storage files belong to their containing bag and are not separate episodes. `--input-format rosbag`, `ros1`, and `ros2` are aliases for the unified adapter. Automatic detection is recommended.

Copy `configs/rosbag_piper_kai0.yaml` and replace its example topics and camera feature names with your own. Target feature names must match the official reference. Confirm the target/source arm orders and gripper units independently; the adapter does not infer action semantics from a topic name.

## Numeric mapping

Each `rosbag.signals` entry defines a common Episode feature. A single source accepts `topic`, dotted `field` (for example `position` or `pose.position.x`), optional `indices`, and optional `scale`/`offset`. A scalar becomes a one-channel vector. `joint_names` plus optional `names_field` (default `name`) selects a named joint order; it takes priority over indices. Missing names, topics and fields raise explicit errors.

```yaml
rosbag:
  timestamp: header
  signals:
    observation.state:
      topic: /follower/joint_states
      field: position
      joint_names: [left_joint_1, left_joint_2, left_joint_3]
    action:
      topic: /leader/command
      field: data
      indices: [0, 1, 2]
  cameras:
    observation.images.cam_high:
      topic: /camera/image_raw
```

For independent left/right topics use `sources: [...]` as in the complete example. Blocks are concatenated in declared list order. Sources are linearly interpolated onto the first source's timestamps within their common interval, then the standard SYNC step aligns features with cameras. This numeric interpolation is appropriate for joint vectors; do not use multi-source concatenation for quaternion interpolation. The mapping and interpolation operation are recorded in provenance.

## Clocks and episode boundaries

`rosbag.timestamp` explicitly selects `bag` (recording timestamp, default) or `header` (`header.stamp`). Individual source/camera entries may override `timestamp`. There is no silent fallback when a header is absent. All selected clocks must share a time domain; Procyon cannot determine offsets between unrelated devices. Integer nanoseconds are offset by the bag's first recording timestamp before conversion to seconds.

Without `rosbag.episodes`, each bag is one episode. To split a continuous bag, supply a list of `{start, stop, instruction}` records. Start/stop are seconds relative to the first recorded message, selected by recording time using half-open intervals `[start, stop)`, even when header timestamps are used for synchronization. The same intervals are applied independently to each discovered bag. Use separate runs/configs if bags need different segmentation. Episode IDs are assigned deterministically and can be used in existing CSV/JSON sidecars.

## Images and message types

Supported messages: `sensor_msgs/Image` in `rgb8`, `bgr8`, `rgba8`, `bgra8`, `mono8`, plus conventional JPEG/PNG `sensor_msgs/CompressedImage`. Raw images honor `step` row padding. Unsupported depth/Bayer encodings fail explicitly. CompressedDepth transport is not supported. Images remain lazy bag references; decoding/encoding retains one frame at a time. Numeric arrays and timestamp arrays are retained per episode.

Embedded message definitions are used by AnyReader. For ROS2 bags missing definitions, set `rosbag.typestore` to a rosbags store such as `ROS2_HUMBLE`. Optional `rosbag.custom_types` maps normalized ROS message names (`package/msg/Type`) to inline `.msg` definition strings. No ROS node, bag playback, roscore, or ROS2 daemon is started.

## Verification

Tests generate real ROS1, ROS2 SQLite3 and ROS2 MCAP recordings, including joint messages and padded BGR images; verify read/convert, clock alignment, interval segmentation, multi-source vectors, process workers, no-write previews, immutable inputs and mapping errors. JPEG/PNG decoding uses PyAV; a lossless PNG decoding test is included. No recorded hardware data is committed.

On Windows, rosbags 0.10 SQLite URI handling can reject paths containing `#` (including some sandbox temp paths). Use a bag/test location without `#`. For this workspace the full test command is `python -m pytest -q --basetemp tmp/all-ros-tests` after creating `tmp/`.
