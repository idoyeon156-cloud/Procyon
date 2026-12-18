"""Streaming video I/O; frames are never buffered as a complete movie."""

import shutil
from fractions import Fraction

import av
import numpy as np

from ..core.episode import HDF5Video, Video


def frames(video):
    """Yield (relative time, RGB HWC frame) from a video interval or NHWC array."""
    from ..adapters.rosbag import BagVideo, video_frames

    if isinstance(video, BagVideo):
        yield from video_frames(video)
        return
    if isinstance(video, HDF5Video):
        import h5py

        with h5py.File(video.path, "r") as file:
            for i in range(len(file[video.key])):
                yield float(i), np.asarray(file[video.key][i])
        return
    if isinstance(video, np.ndarray):
        for i, frame in enumerate(video):
            yield float(i), frame
        return
    with av.open(str(video.path)) as container:
        for frame in container.decode(video=0):
            time = float(frame.pts * frame.time_base)
            if time + 1e-7 < video.start:
                continue
            if video.end is not None and time >= video.end - 1e-7:
                break
            yield time - video.start, frame.to_ndarray(format="rgb24")


def timestamps(video: Video) -> np.ndarray:
    """Read presentation timestamps (N,) without retaining decoded frames."""
    return np.array([t for t, _ in frames(video)])


def encode(video, indices, destination, fps, codec="libx264"):
    """Encode monotonically selected frame indices exactly, including duplicates."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    indices = list(map(int, indices))
    if not indices:
        raise ValueError("Cannot encode zero frames")
    # Preserve an untouched standalone H.264 container when its clock already matches.
    if isinstance(video, Video) and video.start == 0 and video.end is None and codec == "libx264":
        time = timestamps(video)
        with av.open(str(video.path)) as source:
            source_codec = source.streams.video[0].codec_context.name
        if (
            source_codec == "h264"
            and indices == list(range(len(time)))
            and np.allclose(time, np.arange(len(time)) / fps, atol=1e-5)
        ):
            shutil.copyfile(video.path, destination)
            return
    # Remove variable muxer metadata and avoid thread-dependent encoder choices.
    with av.open(str(destination), "w", options={"fflags": "+bitexact"}) as output:
        stream = output.add_stream(codec, rate=Fraction(str(fps)))
        stream.codec_context.pix_fmt = "yuv420p"
        stream.codec_context.thread_count = 1
        stream.codec_context.flags |= av.codec.context.Flags.bitexact
        frame_time_base = 1 / Fraction(str(fps))
        cursor = 0
        for source_index, (_, rgb) in enumerate(frames(video)):
            while cursor < len(indices) and indices[cursor] == source_index:
                if cursor == 0:
                    stream.codec_context.width = rgb.shape[1]
                    stream.codec_context.height = rgb.shape[0]
                # Initialize padding too: SIMD color conversion may read aligned rows.
                height, width = rgb.shape[:2]
                frame = av.VideoFrame(width, height, "rgb24")
                plane = frame.planes[0]
                padded = np.zeros(plane.buffer_size, dtype=np.uint8)
                rows = padded[: height * plane.line_size].reshape(height, plane.line_size)
                rows[:, : width * 3] = rgb.reshape(height, width * 3)
                plane.update(padded)
                # Do color conversion explicitly with reproducible rounding, rather
                # than letting the encoder choose a cached/default reformatter.
                interpolation = av.video.reformatter.Interpolation
                frame = frame.reformat(
                    format="yuv420p",
                    interpolation=(
                        interpolation.BILINEAR | interpolation.ACCURATE_RND | interpolation.BITEXACT
                    ),
                )
                frame.pts = cursor
                frame.time_base = frame_time_base
                for packet in stream.encode(frame):
                    output.mux(packet)
                cursor += 1
            if cursor == len(indices):
                break
        if cursor != len(indices):
            raise ValueError("Video ended before requested frame")
        for packet in stream.encode():
            output.mux(packet)
