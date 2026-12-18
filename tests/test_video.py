"""Regression coverage for deterministic FFmpeg video output."""

import hashlib
import time
from fractions import Fraction

import av
import numpy as np

from robodata_prep.io.video import encode


def test_encoded_bytes_and_timestamps_are_stable(tmp_path):
    """Fresh encodes across wall-clock seconds preserve bytes and selected frames."""
    frames = np.zeros((12, 16, 16, 3), dtype=np.uint8)
    frames[:, :, :, 0] = np.arange(12, dtype=np.uint8)[:, None, None] * 15
    indices = [0, 1, 1, 3, 5, 7, 9]
    first, second = tmp_path / "first.mp4", tmp_path / "second.mp4"
    fps = Fraction(30000, 1001)
    encode(frames, indices, first, fps)
    time.sleep(1.05)
    encode(frames, indices, second, fps)
    assert (
        hashlib.sha256(first.read_bytes()).digest() == hashlib.sha256(second.read_bytes()).digest()
    )
    with av.open(str(first)) as container:
        decoded = list(container.decode(video=0))
    assert len(decoded) == len(indices)
    assert np.allclose(
        [float(f.pts * f.time_base) for f in decoded],
        np.arange(len(indices)) / float(fps),
        atol=1e-6,
    )
