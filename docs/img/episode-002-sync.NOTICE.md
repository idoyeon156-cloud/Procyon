# Attribution for episode-002-sync.gif

- **Original creator / attribution:** renbin1 / Piper Active Vision 100.
- **Dataset:** https://huggingface.co/datasets/renbin1/piper-active-vision-100
- **Source episode:** [data/corner/episode_002](https://huggingface.co/datasets/renbin1/piper-active-vision-100/tree/8783525886f662de51d09aa2c23172f7662d21a2/data/corner/episode_002).
- **Dataset revision:** `8783525886f662de51d09aa2c23172f7662d21a2`.
- **Source license:** [Creative Commons Attribution–NonCommercial 4.0 International](https://creativecommons.org/licenses/by-nc/4.0/). An unmodified copy of the dataset's license is included in [episode-002-sync.LICENSE.txt](episode-002-sync.LICENSE.txt).

The Procyon maintainers did not collect these robot recordings. The public data is used to illustrate Procyon's processing of a real third-party recording. Attribution does not imply endorsement by the dataset contributor.

## Changes shown in the visualization

Procyon resampled joint-state and command streams using linear interpolation and selected the nearest recorded RGB frames on a common 30 FPS timeline. The existing run retained 928 of 934 synchronized steps after trimming six leading frames (0.20 seconds).

The GIF visualizes existing output rows 765–776, corresponding to approximately 25.732729–26.099396 seconds relative to the bag's first message. It adds timestamp diagrams, labels, and overlays; displays resized frames decoded from the exported MP4s; and slows playback for illustration. Orange indicates reuse of the same source image at consecutive output times. No synthetic corruption, spike repair, or smoothing was applied in this run. Bag-time resampling does not establish camera exposure-time calibration.

The source data and dataset-derived content in this GIF remain subject to CC BY-NC 4.0, including its attribution and noncommercial-use conditions. Procyon's Apache-2.0 software license does not relicense this third-party content. Retain this attribution and the source-license information when sharing the GIF.
