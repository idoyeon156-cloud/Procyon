"""Reference schema extraction; semantic ambiguities stay explicitly unresolved."""

import json

import yaml

from .layout import arm_names, validate_layout


def make_profile(reference):
    """Extract declared features/fps; never invent physical units or arm semantics."""
    info = json.loads(reference.read_text(encoding="utf-8"))
    if not info.get("features") or not info.get("fps"):
        raise ValueError("Reference requires features and fps")
    return {
        "target": {
            "features": info["features"],
            "fps": info["fps"],
            "codebase_version": info.get("codebase_version"),
            "arm_order": None,
            "gripper_unit": None,
        },
        "source": {"arm_order": None, "gripper_unit": None},
        "steps": ["sync", "validate", "clean", "normalize"],
    }


def load(reference, config):
    """Merge semantic config with authoritative reference features and fps."""
    profile = make_profile(reference)
    settings = yaml.safe_load(config.read_text(encoding="utf-8")) or {}
    declared = settings.pop("target", {})
    for key in ("arm_order", "gripper_unit", "codec"):
        if key in declared:
            profile["target"][key] = declared[key]
    profile.update(settings)
    target = profile["target"]
    if "robot" in profile and target.get("arm_order") is None:
        target["arm_order"] = arm_names(profile)
    missing = [
        f"target.{k}"
        for k in ("arm_order", "gripper_unit", "codebase_version")
        if target.get(k) is None
    ]
    if missing:
        raise ValueError("Unresolved target schema: " + ", ".join(missing))
    validate_layout(profile)
    if target["gripper_unit"] not in ("m", "mm"):
        raise ValueError("target.gripper_unit must be m or mm")
    return profile
