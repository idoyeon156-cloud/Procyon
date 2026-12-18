# Release readiness review

## Verified locally

- Full synthetic suite: **33 passed**, Windows / Python 3.14.
- Ruff checks and formatting: passed.
- README command names, options, configuration syntax, relative links, compatibility tables and limitations were checked against implementation.
- The installed wheel successfully ran CLI help, inspect, make-profile, validate, dry-run, export, exported-dataset inspection and report regeneration with synthetic LeRobot data. This used existing environment dependencies, not a fresh dependency installation.
- Wheel archive contains runtime Python code, license and package metadata only. Tests, example configs, docs, recordings, PDFs and caches are excluded.
- Source distribution includes source, README, license, config mappings, developer tests, documentation and GitHub Actions. Recording data, research PDFs, generated output and caches are excluded.
- Package metadata includes the README and SPDX Apache-2.0 license declaration.

## Repository cleanup

Generated build directories, temporary synthetic datasets, extracted paper text, egg-info and Python/tool caches are removed after verification. The user-provided research PDF is preserved under ignored `.local/references/`, outside release archives. Fresh wheel, source tarball and a curated GitHub source ZIP are available under ignored `dist/` with SHA-256 checksums.

Developer tests and YAML mapping examples remain in the source repository intentionally. Installed users need only the wheel and their own configuration, input and reference. No recorded dataset is committed or packaged.

## Scope confirmed

- One or two arms, each six joint channels followed by one gripper channel: 7D/14D.
- LeRobot v2.1/v3.0 and explicitly mapped HDF5 input.
- ROS1 `.bag`, ROS2 SQLite3/MCAP bag directories with metadata; YAML topics/fields/clocks/intervals.
- LeRobot v2.1 output, audit reports, no-write preview, workers and fingerprint-based episode resume.
- No arbitrary-DoF support, standalone metadata-free ROS2 storage-file discovery, automatic image resize, training, upload, or training normalization-statistics computation.
- `validate` does not execute pipeline synchronization/cleaning/normalization; adapters may assemble sources during reading.

## Remaining external checks

- No real official Kai0 training checkout or hardware recording was available for integration verification.
- Python 3.10/3.11/3.12 and the clean package-install job are configured in GitHub Actions; their remote results have not been observed locally.
- The workspace is not yet initialized as a Git repository. No remote repository, push, GitHub Release or PyPI publication has been created.


## Demo and repository presentation update

Work continued in `C:/dev/Procyon` outside OneDrive. The original OneDrive working copy is retained; only source, docs and Git history were copied to the new location.

- `procyon` is the primary console command; `robodata-prep` remains an alias.
- `procyon demo` is packaged runtime functionality, independent of developer fixtures. It creates three synthetic episodes, exports two and excludes one NaN episode.
- Reports include a same-channel before/after cleaning plot on the original synchronized time axis (source units, before normalization).
- `docs/img/report.png` is a real full-page browser screenshot of the generated report, served through a loopback-only endpoint. `before-after.png` is extracted from its provenance plot; `social-preview.png` is exactly 1280 by 640 pixels.
- README uses CI, Python and license badges only. No PyPI badge is added.
- GitHub description and all eight requested topics were updated and verified through the repository API.
- Social preview image upload requires GitHub Settings access; automated Chrome access was not approved in this session. The prepared image can be uploaded manually.
