# Single-arm and dual-arm layouts

Supported scope is exactly one or two arms. Each arm has six joint channels followed by one gripper channel. This gives seven channels per arm: `[q1,q2,q3,q4,q5,q6,gripper]`. Arbitrary DoF counts are not supported by the built-in normalizer.

Single-arm configuration (7D):

```yaml
robot:
  arms:
    - {name: arm, joint_count: 6, gripper: true}
target:
  arm_order: [arm]
  gripper_unit: m
source:
  arm_order: [arm]
  gripper_unit: mm
```

Dual-arm configuration (14D):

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

The arm names must be unique; custom names such as arm_a/arm_b are supported. `target.arm_order` defaults to the explicitly declared robot.arms list order when omitted. For one arm, source order is unambiguous and can also be omitted. For two arms, supply source.arm_order or use unambiguous existing feature-name detection. ROS `sources` list order must match source.arm_order.

`robot.features` identifies target vector features to normalize and defaults to `[observation.state, action]`. Use it with `key_map` if your reference has different names. The reference must declare each robot feature with shape `[7]` for one arm or `[14]` for two arms. A mismatch is a preflight error before any output directory is created. No zeros or synthetic arm values are added to make a single-arm dataset fit a dual-arm reference. A 7D reference does not itself establish that a particular Kai0 model configuration supports a single-arm robot.

Gripper positions are computed as `[6]` or `[6,13]`. Unit inference/conversion, idle detection and smoothing use these positions. Smoothing excludes grippers in either layout. Joint values are preserved when arm blocks are reordered; only gripper channels are scaled for unit conversion. Configuration with a non-six joint_count, gripper:false, duplicate names, an incompatible arm order or conflicting explicit gripper_indices is rejected.

The complete single-arm example is `configs/single_arm.yaml` (including ROS mappings). The dual-arm examples are `configs/piper_kai0.yaml` and `configs/rosbag_piper_kai0.yaml`. All topics, units and orders are examples to verify against your actual robot. Existing dual-arm configs without robot.arms remain supported via target.arm_order.

```powershell
robodata-prep run C:\data\raw --out C:\data\prepared `
  --reference C:\official\meta\info.json `
  --config configs/single_arm.yaml --dry-run
```

The layout applies uniformly to LeRobot v2.1, LeRobot v3.0, HDF5, ROS1 and ROS2 input. The input adapter and camera mapping remain independent of arm count.
