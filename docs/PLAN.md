# Implementation plan

Each milestone is verified with synthetic tests before the next milestone.

- M1: episode abstraction, lazy adapters, LeRobot v2.1 storage, inspect.
- M2: camera-clock interpolation and streaming video selection/encoding.
- M3: numeric checks and read-only validation CLI.
- M4: idle trimming, optional smoothing, strict reference profiles and normalization.
- M5: end-to-end pipeline, deterministic provenance, resume and HTML reporting.
- M6: v3 and configurable HDF5 readers, CLI documentation and CI.

## Verification

All six milestone areas are implemented and covered by the synthetic suite. Tests were added incrementally around integrated milestone functionality, rather than maintained as six separate test suites. Current coverage includes v2.1, shared-file multi-episode v3.0, HDF5, streaming video trimming, 200/30 Hz synchronization, five-frame lag, sparse spike repair, smoothing/gripper preservation, strict missing schema refusal, dry-run, process workers, fresh-run determinism and immutable inputs.

Real official Kai0 training integration remains an external validation step requiring the user's reference and robot data. See ASSUMPTIONS.md for explicitly bounded formats and semantics.
