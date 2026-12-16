# ORB-SLAM3 with the harness

ORB-SLAM3 ([UZ-SLAMLab/ORB_SLAM3](https://github.com/UZ-SLAMLab/ORB_SLAM3)) is a full
visual SLAM system with several threads (Tracking, LocalMapping, LoopClosing). We use it as a
real application: first explained **per thread** without changing it, then **per function**
with checkpoints.

## What is changed in ORB-SLAM3

`patch_orbslam3.py` adds one line per measured function (`PMU_SCOPE("name")`), names the two
worker threads, calls `pmu_init()` once before the threads start, and adds `pmu.c` to the
library. Nothing else in the algorithm is changed. `PMU_OFF=1` switches every checkpoint off
at run time, so one build serves both experiments.

| Thread | Section | Function |
|---|---|---|
| Tracking (main thread) | `frame-total` | `Tracking::GrabImageMonocular`: one whole frame |
| | `orb-extract` | `Frame::ExtractORB`: ORB feature extraction |
| | `bow` | `Frame::ComputeBoW`: bag-of-words vector |
| | `track` | `Tracking::Track`: everything after extraction |
| | `track-motion`, `track-refkf` | pose from the motion model / the reference keyframe |
| | `track-localmap` | `Tracking::TrackLocalMap` |
| | `new-keyframe` | `Tracking::CreateNewKeyFrame` |
| LocalMapping | `lm-process-kf`, `lm-point-cull`, `lm-new-points`, `lm-neighbors`, `lm-kf-cull` | the local-mapping steps |
| | `local-ba` | `Optimizer::LocalBundleAdjustment` |
| LoopClosing | `lc-detect`, `lc-correct` | loop detection, loop correction |

Sections nest: `frame-total` contains `orb-extract`, `bow` and `track`; `track` contains
`track-motion`, `track-localmap`, ...

## Steps (Raspberry Pi 5 or Jetson Orin Nano, from `shams/harness`)

```bash
# 1. build ORB-SLAM3 with the checkpoints (about 1 h on the Pi 5, less on the Jetson)
bash orbslam3/setup_orbslam3.sh 2            # 2 parallel jobs (Jetson: 4)

# 2. dataset: EuRoC MH_01_easy, ASL format (folder with mav0/), from
#    https://projects.asl.ethz.ch/datasets/euroc-mav/ (files hosted on the ETH Research Collection)

# 3. run: 3 times whole-program (per thread), 3 times with checkpoints (per function)
bash orbslam3/run_orbslam3.sh raspberry-pi-5 ~/datasets/MH_01_easy 3
```

Results go to `experiments/<date>-<board>-orbslam3/` (`system.txt`, `1-whole-program/`,
`2-checkpoints/`, each with `output.txt`, `run<i>.csv` and the trajectory of each run).

## Notes

- Monocular EuRoC (`mono_euroc`), viewer off. The example program sleeps between frames to
  keep the camera rate (20 frames/s), so the Tracking thread shows WAITING / blocked time:
  this is the real-time behaviour, not a delay. The per-frame sections show the work itself.
- Built with `-std=c++14` (needed by Pangolin v0.8 and recent Eigen) and any OpenCV 4.
- Thread names in the whole-program run come from the patch (`pmu_thread` still names
  threads when the checkpoints are off); other threads (e.g. OpenCV workers) appear as
  `mono_euroc:<tid>`.
