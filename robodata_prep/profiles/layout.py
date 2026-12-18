"""Configuration-driven layouts for one or two six-joint arms with grippers."""


def arm_names(config: dict) -> list[str]:
    """Return explicitly declared arm names; legacy configs use target arm_order."""
    robot = config.get("robot")
    if robot is None:
        return config.get("target", {}).get("arm_order") or []
    if not isinstance(robot, dict):
        raise ValueError("robot must be a mapping with robot.arms")
    arms = robot.get("arms")
    if not isinstance(arms, list) or len(arms) not in (1, 2):
        raise ValueError("robot.arms must declare one or two arms")
    names = []
    for arm in arms:
        if not isinstance(arm, dict) or not isinstance(arm.get("name"), str) or not arm["name"]:
            raise ValueError("Each robot.arms entry requires a nonempty name")
        if arm.get("joint_count", 6) != 6 or arm.get("gripper", True) is not True:
            raise ValueError("Each arm must have joint_count: 6 and gripper: true")
        names.append(arm["name"])
    if len(set(names)) != len(names):
        raise ValueError("robot.arms names must be unique")
    return names


def robot_features(config: dict) -> list[str]:
    """Return target features that contain arm blocks (N,7) or (N,14)."""
    return config.get("robot", {}).get("features", ["observation.state", "action"])


def gripper_indices(config: dict, width: int) -> list[int]:
    """Locate the seventh channel of each arm; retain explicit legacy overrides."""
    names = arm_names(config)
    indices = [7 * i + 6 for i in range(len(names))] if names else list(range(6, width, 7))
    if "robot" not in config and "gripper_indices" in config:
        indices = config["gripper_indices"]
    return [i for i in indices if 0 <= i < width]


def validate_layout(config: dict) -> None:
    """Reject inconsistent arm orders/reference widths before output is created."""
    names = arm_names(config)
    if len(names) not in (1, 2) or len(set(names)) != len(names):
        raise ValueError("target.arm_order must contain one or two unique arm names")
    target_order = config["target"]["arm_order"]
    if not isinstance(target_order, list) or sorted(target_order) != sorted(names):
        raise ValueError("target.arm_order must contain exactly the declared robot arms")
    source_order = config.get("source", {}).get("arm_order")
    if source_order is not None and (
        not isinstance(source_order, list) or sorted(source_order) != sorted(names)
    ):
        raise ValueError("source.arm_order must contain exactly the declared robot arms")
    expected = [7 * i + 6 for i in range(len(names))]
    if "robot" in config and "gripper_indices" in config and config["gripper_indices"] != expected:
        raise ValueError(f"gripper_indices conflicts with robot.arms; expected {expected}")
    features = robot_features(config)
    if not isinstance(features, list) or not features or len(set(features)) != len(features):
        raise ValueError("robot.features must be a nonempty list of target feature names")
    for key in features:
        spec = config["target"]["features"].get(key)
        if (
            spec is None
            or spec.get("shape") != [7 * len(names)]
            or spec.get("dtype") in ("video", "image", "string")
        ):
            raise ValueError(
                f"Robot/reference dimension mismatch for {key}: expected [{7 * len(names)}], got {None if spec is None else spec.get('shape')}"
            )
