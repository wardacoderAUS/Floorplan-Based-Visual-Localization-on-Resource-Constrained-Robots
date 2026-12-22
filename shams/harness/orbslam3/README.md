# ORB-SLAM3 with the harness

ORB-SLAM3 ([UZ-SLAMLab/ORB_SLAM3](https://github.com/UZ-SLAMLab/ORB_SLAM3)) is a full
visual SLAM system with several threads (Tracking, LocalMapping, LoopClosing). We use it as a
real application: first explained **per thread** without changing it, then **per function**
with checkpoints.

## Files

| File | What it does |
|---|---|
| `patch_orbslam3.py` | adds the checkpoints to ORB-SLAM3 (below); running it twice changes nothing |
| `update_harness.sh` | after a change in `../pmu_harness`: puts the new `pmu.c` and `pmu.h` into the existing build and rebuilds only what uses them |
| `setup_orbslam3.sh` | installs the libraries, builds Pangolin v0.8 and the patched ORB-SLAM3 in `~/orbslam3` |
| `get_euroc.py` | downloads only the EuRoC sequence needed (MH_01_easy) from the ETH archive |
| `run_orbslam3.sh` | runs ORB-SLAM3 in the two modes, several times each, and records the conditions |
| `analyse_orbslam3.py` | tables, figures and accuracy of one experiment; comparison of two boards |

## What is changed in ORB-SLAM3

ORB-SLAM3 is used at a fixed commit (`4452a3c`, v1.0), the same on every board.
`patch_orbslam3.py` adds one line per measured function (`PMU_SCOPE("name")`), names the two
worker threads, calls `pmu_init()` once before the threads start, and adds `pmu.c` to the
library. In the example program `mono_euroc` it adds two lines of output, the median and mean
tracking time per frame, which the example already measures. Nothing in the algorithm is
changed. `PMU_OFF=1` switches every checkpoint off at run time, so one build serves both
experiments.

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

Sections nest: `frame-total` contains `orb-extract` and `track`; `track` contains
`track-motion`, `track-refkf`, `track-localmap`, `new-keyframe` and `bow`.

## Build fixes

The original build files target older systems. Besides the C++14 and OpenCV 4 changes made by
the patch, `setup_orbslam3.sh` builds Pangolin with `-include cstdint` (Pangolin v0.8 uses
`uint8_t` without including `<cstdint>`, an error from GCC 13 on) and skips the Sophus tests
(ORB-SLAM3 uses only the Sophus headers; the tests fail with `-Werror` on recent compilers).
The script was tested on Ubuntu 24.04 (GCC 13, OpenCV 4.6, Eigen 3.4).

## Steps (Raspberry Pi 5 or Jetson Nano, from `shams/harness`)

```bash
# 1. build ORB-SLAM3 with the checkpoints (about 1 h on the Pi 5)
bash orbslam3/setup_orbslam3.sh 2            # 2 parallel jobs
# already built, and only the harness has changed:
bash orbslam3/update_harness.sh 2

# 2. dataset: EuRoC MH_01_easy, ASL format (about 1.3 GB)
python3 orbslam3/get_euroc.py MH_01_easy ~/datasets

# 3. conditions of the run (as for every experiment)
sudo sysctl kernel.perf_event_paranoid=2
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
# Jetson only:  sudo nvpmodel -m 0 && sudo jetson_clocks

# 4. the acceptance test must have passed on this board (reproducibility/run_linux.sh)

# 5. run: 5 times whole-program (per thread), 5 times with checkpoints (per function), then once with
#    checkpoints for each further group of counters  -> experiments/raspberry-pi-5/orbslam3/
bash orbslam3/run_orbslam3.sh raspberry-pi-5 ~/datasets/MH_01_easy 5

# 6. tables, figures, accuracy
python3 orbslam3/analyse_orbslam3.py experiments/raspberry-pi-5/orbslam3 ~/datasets/MH_01_easy
```

`run_orbslam3.sh` refuses to overwrite an existing result, and to run if ORB-SLAM3 was built with another version of
the harness. It writes `system.txt`, `1-whole-program/` and `2-checkpoints/`, each with
`output.txt`, `run<i>.csv` and the trajectories of each run (`CameraTrajectory_run<i>.txt`,
`KeyFrameTrajectory_run<i>.txt`). `analyse_orbslam3.py` adds `results.md`, `summary.csv`,
`fig_threads.png` and `fig_sections.png`. After both boards:
`python3 orbslam3/analyse_orbslam3.py --compare experiments/raspberry-pi-5/orbslam3
experiments/jetson-nano/orbslam3` writes `experiments/comparison.md` and
`experiments/fig_compare.png`.

### Test: does memory layout change the speed?

In the first try `orb-extract` ran at one of two speeds, fixed for a whole run (`../pmu_harness/CHANGES.md`, "Still open").
To test whether the random placement of code and data explains it, repeat without address randomisation:

```bash
LAYOUT=fixed OUT=experiments/raspberry-pi-5/orbslam3-fixed-layout \
  bash orbslam3/run_orbslam3.sh raspberry-pi-5 ~/datasets/MH_01_easy 5
```

If all five runs then have the same speed, this supports the hypothesis; if both speeds still appear, it is wrong.

The front-end stalls that depend on the position of a loop ([`../experiments/raspberry-pi-5/loop-position/`](../experiments/raspberry-pi-5/loop-position/)) are a similar effect, but not an
explanation as it stands: they did not change the time, and randomisation moves whole pages, so a loop keeps its position inside a 32-byte block in every run. What differs
between runs is which pages are used.

| Recorded in every run | To see |
|---|---|
| `run<i>.csv`: time, cycles, `stall-frontend`, `stall-backend`, misses of `orb-extract` | where the extra cycles of the slow runs are counted |
| `pass<p>.csv`: mispredicts, instruction-cache misses, instruction page walks | whether events support a front-end cause. These are other runs: note whether each was slow or fast |
| `maps-run<i>.txt` and `code-addresses.txt` | the address of every function in every run: do slow and fast runs differ in it? |
| checksums of the program and the library | that all runs used the same program |

Not recorded: the physical addresses of the pages, which decide the place in the level-2 cache. Reading them needs administrator rights.

## Dataset

EuRoC MAV [Burri et al., IJRR 2016], machine hall sequence MH_01_easy: 3682 grayscale images
(752 x 480, 20 frames/s) from the left camera (`cam0`) and the ground-truth pose
(`state_groundtruth_estimate0`). The files are on the ETH Research Collection
(doi:10.3929/ethz-b-000690084) as one ZIP per environment (Machine Hall: about 12 GB).
`get_euroc.py` reads only the parts of that ZIP that hold MH_01_easy (HTTP range requests,
Python standard library), so neither the time nor the disk space of the full archive is needed.

The licence is "In Copyright - Non-Commercial Use Permitted", so the dataset is not placed in
this repository. To keep the results reproducible if the ETH links change, we keep a private
copy and record its fingerprint:

```bash
cd ~/datasets && zip -r -0 MH_01_easy.zip MH_01_easy         # -0: the images are already compressed
EUROC_ZIP=~/datasets/MH_01_easy.zip python3 orbslam3/get_euroc.py MH_01_easy /tmp/check
```

`get_euroc.py` prints a SHA-256 fingerprint over every image and the ground truth
(`python3 orbslam3/get_euroc.py --fingerprint <folder>`); `run_orbslam3.sh` records it in each
experiment's `system.txt`. A copy of MH_01_easy is correct when its fingerprint is

```
2ede36adc56ae7f6a99a600a0181ba19bd840aed46515eb686f8fe9d83ddbbc1
```

(3682 images; the same value from `get_euroc.py` and from extracting the full archive
`machine_hall.zip`, whose MD5 is `363f5c2502b469cdd97ef85997714806` as published by ETH).
`EUROC_ZIP` also accepts a URL (for example a private cloud link).

## What we know so far

The [first try](../../archived/harness-first-try/) on the Raspberry Pi 5 (5 runs per mode) gave usable times and accuracy: ORB extraction takes 54% of the
Tracking thread's measured time, local bundle adjustment 78% of LocalMapping's, and the checkpoints change neither the
trajectory error nor the time per frame (-0.3%). Its split into COMPUTE and MEMORY was not reliable. All its results, logs and
trajectories are in the archive. The new runs are pending; afterwards both can be put side by side with
`../reproducibility/compare_tries.py`.

## Analysis method

- **Per thread** (`1-whole-program`): `pmurun` explains every thread over its lifetime;
  checkpoints off.
- **Per section** (`2-checkpoints`): each row is the average per call of a section;
  `total = time per call x calls`. The bottleneck of a thread is the section (not
  `frame-total` or `track`, which contain others) with the largest total time.
- **Label:** made from the medians by the same rule as in the harness: causes within 6 points of the largest are
  all named, because their order could change with the run. If not every run gives this label, the number that does is added.
- **Counters:** the split of the time comes from pass 1. Instruction mix, mispredicts, page walks and instruction-cache
  misses come from one extra run per group (`pass<p>.csv`), so they describe another run of the same work. These runs are made first; the front-end events are then used to
  divide the front-end stalls of pass 1. The tables show all front-end stalls and those without a counted cause; a label that depends on them says so.
- **Runs:** each table cell is the median of the runs; `summary.csv` gives the minimum and
  maximum.
- **Checkpoint cost:** the mean tracking time per frame with checkpoints on and off.
- **Accuracy:** absolute trajectory error (ATE, RMSE of the position) of every run against the
  ground truth, after a similarity alignment (rotation, translation and scale: monocular SLAM
  has no metric scale). Poses are matched to the nearest ground-truth time (within 20 ms).
  EuRoC's ground truth is the pose of the body (IMU) frame; the camera is about 7 cm from it,
  so the ground truth is first moved to the camera with the transform in `cam0/sensor.yaml`
  (camera position = body position + body rotation x `t_BS`). The result equals the
  left-camera ground truth supplied with ORB-SLAM3 (`evaluation/Ground_truth/EuRoC_left_cam`)
  to within 1e-10 m.
  ORB-SLAM3 is not deterministic from run to run (its threads interleave differently), so
  the checkpoints are judged by whether the ATE with checkpoints lies within the run-to-run
  spread without them.

## Notes

- Monocular EuRoC (`mono_euroc`), viewer off. The example program sleeps between frames to
  keep the camera rate (20 frames/s), so the Tracking thread shows WAITING / blocked time:
  this is the real-time behaviour, not a delay. The per-frame sections show the work itself.
- Thread names: the patch names the main thread `Tracking` and the two worker threads. On
  Linux a new thread inherits the name of the thread that starts it, so threads that libraries
  start from the Tracking thread (OpenCV's TBB worker pool) also appear as `Tracking:<tid>` in
  the whole-program run. The first thread of a name is the named one (the lowest thread id);
  the analysis groups the others as `library threads`.
