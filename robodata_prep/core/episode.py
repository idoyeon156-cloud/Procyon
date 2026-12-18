"""Shared episode and plugin contracts."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class Video:
    """Lazy video location and optional interval in a shared container, in seconds."""

    path: Path
    start: float = 0.0
    end: float | None = None


@dataclass
class HDF5Video:
    """Lazy NHWC image dataset inside a local HDF5 file."""

    path: Path
    key: str


@dataclass
class Episode:
    """One episode: signals (N,D), per-signal times (N,), lazy videos and metadata."""

    id: int
    signals: dict[str, np.ndarray]
    times: dict[str, np.ndarray]
    videos: dict[str, Video | np.ndarray]
    metadata: dict[str, Any] = field(default_factory=dict)
    video_times: dict[str, np.ndarray] = field(default_factory=dict)
    selections: dict[str, np.ndarray] = field(default_factory=dict)
    changes: list[dict] = field(default_factory=list)

    def record(self, operation: str, **parameters: Any) -> None:
        """Append an auditable transformation with explicit parameters."""
        self.changes.append({"operation": operation, **parameters})


@dataclass
class Result:
    """A numeric check result with policy and machine-readable evidence."""

    check: str
    status: str
    evidence: dict
    on_fail: str = "drop_episode"


STEPS: dict[str, Callable] = {}
CHECKS: dict[str, Callable] = {}
ADAPTERS: dict[str, Callable] = {}


def register(registry: dict, name: str) -> Callable:
    """Register a callable under a stable plugin name."""

    def decorate(function: Callable) -> Callable:
        registry[name] = function
        return function

    return decorate
