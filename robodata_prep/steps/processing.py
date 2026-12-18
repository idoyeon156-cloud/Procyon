"""Pluggable synchronization, validation, cleaning and normalization steps."""

import numpy as np
from scipy.signal import butter, sosfiltfilt
from scipy.spatial.transform import Rotation, Slerp

from ..core.episode import CHECKS, STEPS, Result, register
from ..io.video import frames, timestamps
from ..profiles.layout import arm_names, gripper_indices, robot_features


def nearest(source, target):
    """Return nearest source indices (T,), with deterministic earlier-frame ties."""
    right = np.clip(np.searchsorted(source, target), 0, len(source) - 1)
    left = np.maximum(right - 1, 0)
    return np.where(abs(source[left] - target) <= abs(source[right] - target), left, right)


@register(STEPS, "sync")
def sync(ep, config):
    """Resample signals (N,D) onto the common camera-clock interval (T,D)."""
    for key, video in ep.videos.items():
        if key not in ep.video_times:
            ep.video_times[key] = timestamps(video)
    clocks = [*ep.times.values(), *ep.video_times.values()]
    if not clocks or any(
        len(t) < 2 or not np.isfinite(t).all() or np.any(np.diff(t) <= 0) for t in clocks
    ):
        raise ValueError("timing: nonmonotonic, nonfinite or insufficient timestamps")
    if any(not np.isfinite(v).all() for v in ep.signals.values()):
        raise ValueError("physical: NaN/Inf")
    start, end = max(t[0] for t in clocks), min(t[-1] for t in clocks)
    fps = config["target"]["fps"]
    if end <= start:
        raise ValueError("timing: streams do not overlap")
    anchor = next(iter(ep.video_times.values()), next(iter(ep.times.values())))
    origin = anchor[np.searchsorted(anchor, start)]
    target = origin + np.arange(int(np.floor((end - origin) * fps + 1e-6)) + 1) / fps
    tolerance = config.get("sync", {}).get("max_gap_seconds", 0.2)
    if any(np.max(np.diff(t)) > tolerance for t in clocks):
        raise ValueError("timing: stream gap exceeds max_gap_seconds")
    for key, array in ep.signals.items():
        time = ep.times[key]
        array = np.asarray(array)
        if array.ndim == 1:
            array = array[:, None]
        interpolated = np.column_stack(
            [np.interp(target, time, array[:, i]) for i in range(array.shape[1])]
        )
        # Quaternion channels are configured explicitly as [x,y,z,w] indices.
        for indices in config.get("quaternions", {}).get(key, []):
            interpolated[:, indices] = Slerp(time, Rotation.from_quat(array[:, indices]))(
                target
            ).as_quat()
        ep.signals[key] = interpolated
        ep.times[key] = target - origin
    for key, time in ep.video_times.items():
        ep.selections[key] = nearest(time, target)
    ep.record("sync", frames=len(target), fps=fps, origin_seconds=float(origin))


def options(config, name):
    """Resolve per-check settings and failure policy."""
    return config.get("checks", {}).get(name, {})


@register(CHECKS, "schema")
def schema(ep, config):
    """Check mapped feature dimensions and required cameras against the reference."""
    missing = []
    for key, spec in config["target"]["features"].items():
        source = config.get("key_map", {}).get(key, key)
        if spec["dtype"] == "video":
            if source not in ep.videos:
                missing.append(key)
        elif key not in ("timestamp", "frame_index", "episode_index", "index", "task_index"):
            if source not in ep.signals or list(ep.signals[source].shape[1:]) != spec["shape"]:
                missing.append(key)
    return "FAIL" if missing else "PASS", {"missing_or_wrong_shape": missing}


@register(CHECKS, "timing")
def timing(ep, config):
    """Check monotonic clocks with numeric dt evidence."""
    bad = [k for k, t in ep.times.items() if np.any(np.diff(t) <= 0)]
    return "FAIL" if bad else "PASS", {
        "nonmonotonic": bad,
        "dt_median": {k: float(np.median(np.diff(t))) for k, t in ep.times.items()},
    }


@register(CHECKS, "physical")
def physical(ep, config):
    """Check finite values, velocity spikes and optional channel-wise joint limits."""
    opt = options(config, "physical")
    counts, invalid, limits = {}, [], []
    for key, value in ep.signals.items():
        if not np.isfinite(value).all():
            invalid.append(key)
        velocity = np.abs(np.diff(value, axis=0)) / np.diff(ep.times[key])[:, None]
        counts[key] = int(
            np.count_nonzero(np.any(velocity > opt.get("max_velocity", float("inf")), axis=1))
        )
        bounds = opt.get("joint_limits", {}).get(key)
        if bounds and np.any(
            (value < np.asarray(bounds)[:, 0]) | (value > np.asarray(bounds)[:, 1])
        ):
            limits.append(key)
    fail = bool(invalid or limits or any(counts.values()))
    return "FAIL" if fail else "PASS", {
        "nonfinite": invalid,
        "spikes": counts,
        "joint_limit_violations": limits,
    }


def infer_unit(ep, config):
    """Infer units only outside the ambiguous magnitude interval (0.2,5)."""
    values = [
        np.max(np.abs(a[:, gripper_indices(config, a.shape[1])]))
        for a in ep.signals.values()
        if a.ndim == 2 and gripper_indices(config, a.shape[1])
    ]
    maximum = float(max(values)) if values else None
    if maximum is None:
        return None, None
    return ("m" if maximum <= 0.2 else "mm" if maximum >= 5 else None), maximum


@register(CHECKS, "gripper")
def gripper(ep, config):
    """Report inferred versus declared unit and observed range."""
    inferred, maximum = infer_unit(ep, config)
    declared = config.get("source", {}).get("gripper_unit")
    return ("WARN" if inferred is None or declared and declared != inferred else "PASS"), {
        "inferred_unit": inferred,
        "declared_unit": declared,
        "absolute_max": maximum,
    }


@register(CHECKS, "teleop")
def teleop(ep, config):
    """Estimate per-joint leader-to-follower lag from overlap-normalized correlations."""
    opt = options(config, "teleop")
    state = ep.signals.get(opt.get("state_key", "observation.state"))
    action = ep.signals.get(opt.get("action_key", "action"))
    if state is None or action is None or state.shape != action.shape:
        return "WARN", {"reason": "compatible state/action absent"}
    limit = min(opt.get("max_lag_frames", 15), len(state) // 3)
    lags = []
    for joint in range(state.shape[1]):
        scores = []
        for lag in range(-limit, limit + 1):
            a = action[: len(action) - lag or None, joint] if lag >= 0 else action[-lag:, joint]
            s = state[lag:, joint] if lag >= 0 else state[:lag, joint]
            scores.append(
                float(np.corrcoef(a, s)[0, 1]) if np.std(a) > 1e-9 and np.std(s) > 1e-9 else -1.0
            )
        if max(scores) > 0:
            lags.append(int(np.argmax(scores)) - limit)
    milliseconds = float(np.median(lags) * 1000 / config["target"]["fps"]) if lags else 0.0
    threshold = opt.get("max_lag_ms", 200)
    return "FAIL" if abs(milliseconds) > threshold else "PASS", {
        "joint_lag_frames": lags,
        "median_lag_ms": milliseconds,
    }


@register(CHECKS, "idle")
def idle(ep, config):
    """Measure moving interval using joint-only velocity, excluding grippers."""
    key = options(config, "idle").get("state_key", "observation.state")
    a = ep.signals.get(key, next(iter(ep.signals.values())))
    joints = [i for i in range(a.shape[1]) if i not in gripper_indices(config, a.shape[1])]
    speed = np.max(np.abs(np.diff(a[:, joints], axis=0)), axis=1) * config["target"]["fps"]
    moving = np.flatnonzero(speed > options(config, "idle").get("velocity_threshold", 0.01))
    start, end = (int(moving[0]), int(moving[-1]) + 2) if len(moving) else (0, 0)
    ep.metadata["moving_interval"] = [start, end]
    return "PASS", {
        "head_frames": start,
        "tail_frames": len(a) - end,
        "moving_interval": [start, end],
    }


@register(STEPS, "validate")
def validate(ep, config):
    """Run read-only checks and retain results; policy application happens separately."""
    results = []
    for name, function in CHECKS.items():
        status, evidence = function(ep, config)
        policy = options(config, name).get(
            "on_fail", "warn_only" if name in ("teleop", "gripper") else "drop_episode"
        )
        if policy not in ("drop_episode", "fix", "warn_only"):
            raise ValueError(f"Invalid on_fail policy: {policy}")
        results.append(Result(name, status, evidence, policy).__dict__)
    ep.metadata["validation"] = results
    return results


@register(STEPS, "clean")
def clean(ep, config):
    """Apply safe repairs, trim all aligned streams, optionally smooth joint channels."""
    # Keep compact first-channel traces to compare cleaning on the source clock/units.
    key = options(config, "idle").get("state_key", "observation.state")
    if key in ep.signals:
        ep.metadata["cleaning_comparison"] = {
            "key": key,
            "before": ep.signals[key][:, 0].tolist(),
            "fps": config["target"]["fps"],
        }
    for result in ep.metadata.get("validation", []):
        if result["status"] != "FAIL":
            continue
        if result["on_fail"] == "drop_episode":
            raise ValueError(f"{result['check']}: {result['evidence']}")
        if result["on_fail"] == "fix":
            if result["check"] == "schema":
                continue  # Shape/key repairs are enforced by normalization.
            if (
                result["check"] != "physical"
                or result["evidence"]["nonfinite"]
                or result["evidence"]["joint_limit_violations"]
            ):
                raise ValueError(f"No safe repair for {result['check']}")
            opt = options(config, "physical")
            for key, a in ep.signals.items():
                bad = (
                    np.flatnonzero(
                        np.any(
                            np.abs(np.diff(a, axis=0)) * config["target"]["fps"]
                            > opt.get("max_velocity", float("inf")),
                            axis=1,
                        )
                    )
                    + 1
                )
                if len(bad) > opt.get("max_spike_frames", 2) or len(a) - len(bad) < 2:
                    raise ValueError("physical: too many spike frames")
                for channel in range(a.shape[1]):
                    channel_bad = (
                        np.flatnonzero(
                            np.abs(np.diff(a[:, channel])) * config["target"]["fps"]
                            > opt.get("max_velocity", float("inf"))
                        )
                        + 1
                    )
                    channel_good = np.setdiff1d(np.arange(len(a)), channel_bad)
                    a[channel_bad, channel] = np.interp(
                        channel_bad, channel_good, a[channel_good, channel]
                    )
                ep.record("spike_interpolation", key=key, frames=bad.tolist())
    if str(ep.metadata.get("success", True)).lower() == "false":
        raise ValueError("success filter: false")
    length = len(next(iter(ep.signals.values())))
    margin = config.get("clean", {}).get("margin_frames", 2)
    start, end = ep.metadata.get("moving_interval", [0, length])
    if not config.get("clean", {}).get("trim_idle", True):
        start, end = 0, length
    start, end = max(0, start - margin), min(length, end + margin)
    if end - start < config.get("clean", {}).get("min_length", 2):
        raise ValueError("clean: episode below min_length")
    for key in ep.signals:
        ep.signals[key] = ep.signals[key][start:end].copy()
        ep.times[key] = np.arange(end - start) / config["target"]["fps"]
    for key in ep.selections:
        ep.selections[key] = ep.selections[key][start:end]
    ep.record(
        "trim", original_frames=length, start=start, stop=end, changed_frames=length - (end - start)
    )
    smoothing = config.get("clean", {}).get("smoothing", {})
    if smoothing.get("enabled", False):
        sos = butter(
            smoothing.get("order", 2),
            smoothing["cutoff_hz"],
            fs=config["target"]["fps"],
            output="sos",
        )
        ep.metadata["smoothing_before"] = {}
        for key, a in ep.signals.items():
            joints = [i for i in range(a.shape[1]) if i not in gripper_indices(config, a.shape[1])]
            ep.metadata["smoothing_before"][key] = a.tolist()
            a[:, joints] = sosfiltfilt(sos, a[:, joints], axis=0)
        ep.record("smoothing", **smoothing)
    if "cleaning_comparison" in ep.metadata:
        ep.metadata["cleaning_comparison"].update(
            after=ep.signals[ep.metadata["cleaning_comparison"]["key"]][:, 0].tolist(),
            start=start,
            stop=end,
        )


@register(STEPS, "normalize")
def normalize(ep, config):
    """Reorder explicitly described arm blocks, convert units, rename and cast."""
    source = config.get("source", {})
    names_declared = arm_names(config)
    order = source.get("arm_order")
    if order is None and len(names_declared) == 1:
        order = names_declared.copy()
    if order is None:
        names = ep.metadata.get("feature_names", {}).get("observation.state")
        if isinstance(names, list) and names and isinstance(names[0], str):
            order = (
                ["left", "right"]
                if "left" in names[0].lower()
                else ["right", "left"]
                if "right" in names[0].lower()
                else None
            )
    if not isinstance(order, list) or sorted(order) != sorted(names_declared):
        raise ValueError("WARN: unresolved source.arm_order; NORMALIZE refused")
    inferred, _ = infer_unit(ep, config)
    unit = source.get("gripper_unit") or inferred
    if unit not in ("m", "mm"):
        raise ValueError("Unresolved source.gripper_unit")
    output = {}
    for key, spec in config["target"]["features"].items():
        old = config.get("key_map", {}).get(key, key)
        if spec["dtype"] == "video":
            if old not in ep.videos:
                raise ValueError(f"Missing camera: {old}")
            if old != key:
                ep.videos[key] = ep.videos.pop(old)
                ep.selections[key] = ep.selections.pop(old)
            rgb = next(frames(ep.videos[key]))[1]
            if list(rgb.shape) != spec["shape"]:
                raise ValueError(
                    f"Camera resolution/axes mismatch for {key}: {rgb.shape} != {spec['shape']}"
                )
            continue
        if key in ("timestamp", "frame_index", "episode_index", "index", "task_index"):
            continue
        if old not in ep.signals:
            raise ValueError(f"Missing feature: {old}")
        a = ep.signals[old].copy()
        if key in robot_features(config):
            if a.ndim != 2 or a.shape[1] != 7 * len(order):
                raise ValueError(f"Robot feature {old} must have {7 * len(order)} channels")
            if order != config["target"]["arm_order"]:
                permutation = [
                    i
                    for name in config["target"]["arm_order"]
                    for i in range(7 * order.index(name), 7 * (order.index(name) + 1))
                ]
                a = a[:, permutation]
                ep.record(
                    "arm_reorder", key=key, source=order, target=config["target"]["arm_order"]
                )
            if unit != config["target"]["gripper_unit"]:
                factor = 0.001 if unit == "mm" else 1000.0
                a[:, gripper_indices(config, a.shape[1])] *= factor
                ep.record(
                    "gripper_unit",
                    key=key,
                    source=unit,
                    target=config["target"]["gripper_unit"],
                    factor=factor,
                )
        axes = config.get("axis_order", {}).get(key)
        if axes:
            a = np.transpose(a, axes)
        if list(a.shape[1:]) != spec["shape"]:
            raise ValueError(f"Shape mismatch for {key}: {a.shape[1:]} != {spec['shape']}")
        output[key] = a.astype(spec["dtype"])
        ep.record("normalize", source_key=old, target_key=key, dtype=spec["dtype"])
    ep.signals = output
