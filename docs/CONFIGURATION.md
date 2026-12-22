# Configuration guide

[Back to README](../README.md)

`--reference` and `--config` are both required for `run` and `validate`. `config.yaml` is a user-chosen filename, not a special built-in file. Paths are interpreted relative to the working directory unless absolute.

## Reference schema and robot layout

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

## ROS topics, clocks, and episodes

- `field` supports dotted message fields. Select vector channels with `indices` or with `joint_names` and optional `names_field` (default: `name`). Named selection takes priority over indices. Optional `scale` and `offset` apply to extracted numeric values.
- Independent numeric `sources` are concatenated in declared order after linear interpolation to the first source's clock within common overlap. Use this for joint vectors, not multi-source quaternion interpolation.
- `timestamp: bag` uses recording time; `header` uses `header.stamp`. Each source/camera can override the default. Header mode has no silent fallback. Selected device clocks must already share a time domain.
- By default, one bag is one episode. Optional `rosbag.episodes` entries `{start: 2.0, stop: 18.0, instruction: "Pick up the object"}` select half-open recording-time intervals relative to the bag's first message. They use recording time even in header-clock mode. The same intervals apply to every discovered bag.
- Accepted images: raw `rgb8`, `bgr8`, `rgba8`, `bgra8`, `mono8`, and conventional JPEG/PNG `CompressedImage`. Depth, Bayer and compressedDepth transports are unsupported.
- ROS2 fallback definitions use `rosbag.typestore`; embedded definitions are read by AnyReader. Optional `rosbag.custom_types` maps normalized message names to inline `.msg` definitions.

A parent input directory discovers immediate `.bag` files and immediate ROS2 child directories containing `metadata.yaml`. Storage files inside a split ROS2 bag remain one recording. Discovery is not recursively applied to an arbitrary directory tree.

See [ROS bag details](ROS_BAG.md) and the existing [dual-arm ROS configuration](../configs/rosbag_piper_kai0.yaml).

## HDF5 and LeRobot mappings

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
