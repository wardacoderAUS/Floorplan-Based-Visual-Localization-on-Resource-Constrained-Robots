# Warda

This part of the project: finding where a robot is from its camera and a building floorplan, and making
the networks that do it small enough for small boards, without losing accuracy.

## Big networks, small robots

GPS does not work well indoors, but most buildings have a floorplan. Recent methods that use one run on
large GPUs. A small robot has far less memory and computing power, so the networks have to shrink. The
question is how far they can be compressed and accelerated, and what limits them on each board: memory,
speed, and/or accuracy.

**The full progress report** (29 Dec 2026) is in [`progress-report/`](progress-report/): readable on GitHub as
[Markdown](progress-report/README.md), or as the [IEEE-format PDF](progress-report/Thesis_Progress_Report_IEEE.pdf).

## Main finding: int8 keeps the accuracy, but it is not enough for the microcontrollers

We started with F3Loc as its authors released it and made it smaller step by step:

**Accuracy: how often the position is correct (less than 1 m from the true one)**

| Version of the network | File size | After a 100-photo walk | After a 50-photo walk | After a 15-photo walk | From one photo |
|---|---|---|---|---|---|
| 1. Original, as released (fp32) | 104 MB | 89.2% | 70.5% | 28.4% | 36.6% |
| 2. One setting corrected (fp32) | 104 MB | 94.6% | 85.9% | 39.9% | 47.8% |
| 3. fp16 | 52 MB | 94.6% | not tested | not tested | 47.7% |
| **4. int8** | **27 MB** | **94.6%** | **83.3%** | **40.3%** | **47.5%** |
| 5. int8 with smaller images (320×240) | 27 MB | 16.2% | not tested | not tested | 8.8% |
| *UnLoc, for comparison* | *1.2 GB* | *97.3%* | *92.3%* | *65.3%* | *not compared here* |
| *UnLoc in int8* | *315 MB* | *97.3%* | *91.0%* | *61.2%* | *not compared here* |

**Size: does it fit the microcontrollers?**

| Version of the network | Memory while running | Fits ESP32-P4? (0.77 MB) | Fits GAP9? (1.5 MB) |
|---|---|---|---|
| 1 and 2. Original and corrected (fp32) | ~148 MB | ~190× too big | ~100× too big |
| 3. fp16 | ~74 MB | ~96× too big | ~49× too big |
| **4. int8** | **~37 MB** | **~48× too big** | **~25× too big** |
| 5. int8 with smaller images | ~29 MB | ~38× too big | ~19× too big |
| **Next: a new small network, trained** (MobileNetV3-Small, 320×240, int8) | ~0.8 MB | just over | fits |

- **From version 2 to version 4, F3Loc gets 4 times smaller with no measurable loss** of accuracy, on walks
  and on single photos. At 50 photos the difference is 2 walks out of 78, too few to call a loss.
- **Even then it is still 25 to 50 times too big** for the two microcontrollers. The 27 MB file alone is
  already far bigger than their fast memory.
- **Version 5 shows that smaller images are not the way out** without retraining.
- **Short walks are the weak point.** After 15 photos F3Loc is correct on 40% of walks, and the much bigger
  UnLoc on 65%. A new small network should close part of that gap, not only be small.

### What the columns mean

The robot takes a photo, and the method answers with a **position on the floorplan**. We compare that
position with the true one.

- **File size:** how big the saved network is.
- **Memory while running:** how much memory the board needs while the network works on one photo. It holds
  two things: the network itself, and the results each layer passes on to the next one. For int8 that is
  about 26 + 11 = 37 MB. This is what has to fit on the board, not only the file. The floorplan table is
  extra and not counted here.
- **After a walk:** the robot takes 100, 50 or 15 photos while moving and combines them. A walk counts as
  correct if all of its last 10 estimated positions are less than 1 m from the true ones. This is the closest
  to how a real robot works. There are 37 walks of 100 photos, 78 of 50 and 268 of 15.
- **From one photo:** the robot takes one photo and estimates where it is. This is hard, because many rooms
  look alike, so even the good versions are right only about half the time. It tests the network alone, on
  2,007 photos, so it is the best place to see a small loss from shrinking.
- **UnLoc** is shown without its final step. That step corrects the last 10 positions together once the walk is
  over, so the earlier ones get help from photos taken later. Without it, the comparison with F3Loc is fair.
- **Fits ESP32-P4? / Fits GAP9?:** memory while running divided by the board's fast on-chip memory. For int8
  on GAP9: 37 / 1.5 = about 25 times too big. To fit, it has to be 1 or less.
- **fp32, fp16, int8:** how each number in the network is stored: in 4, 2 or 1 bytes. Fewer bytes make a
  smaller network, but the numbers are less exact.

The test photos and walks come from Gibson, a set of simulated homes.

### Does int8 F3Loc fit each board?

| Board | Memory | Does int8 F3Loc fit? | What limits this board |
|---|---|---|---|
| Raspberry Pi 5 | 8 GB | yes | speed: about 0.2 s per image |
| Jetson Nano | 4 GB (to confirm) | yes, but fp16 (52 MB) is the format to use: its GPU has no int8 hardware | speed: about 0.3–0.6 s per image (fp16) |
| ESP32-P4 | 0.77 MB fast, up to 32 MB slow | **no**: about 48 times too big for the fast memory | **memory** |
| GAP9 | 1.5 MB (L2) | **no**: about 25 times too big | **memory** |

Keeping the weights in slower storage and reading them piece by piece might be possible on the
microcontrollers, but one image would still take at least 16 s on the ESP32-P4 and 5 s on GAP9.

### Why this means retraining

Smaller numbers (int8) and smaller images are both not enough. So the network itself has to be smaller, and
a new network has to be trained. The best candidate, MobileNetV3-Small, fits GAP9 and is just over the fast
memory of the ESP32-P4. Its accuracy is not known until it is trained.

The floorplan table used for matching also has to shrink: it takes 0.7 to 4.1 MB per building in the test set.

**Measured on Colab:** accuracy and file sizes ([int8 details](shrinking/int8-fix/)). **Estimates, not yet
measured on the boards:** memory while running, and speed ([microcontrollers](shrinking/fit-check/microcontrollers/), [Pi 5 and Jetson](shrinking/fit-check/pi5-jetson/)).

## How it works

```
camera image → network → distance to the walls → match against the floorplan → filter over the walk → position and heading
```

The network is the big, slow part, so that is the part I shrink.

## Other results so far

1. **Both baselines are reproduced:** F3Loc and UnLoc give their papers' accuracy.
2. **One setting costs F3Loc about 10 points.** The released test script runs one kind of layer (BatchNorm)
   in training mode. [Details](baseline/batchnorm-check/)
3. **Short walks are still hard.** At 15 frames, corrected F3Loc succeeds on 40% of walks and the much
   larger UnLoc on 65%. From 50 frames on there is no clear difference. [Details](baseline/short-walks/)
4. **UnLoc in int8 is 4 times smaller (315 MB) and loses little on walks,** but it is still over 10 times
   bigger than int8 F3Loc. [Details](shrinking/unloc-export/)
5. **UnLoc's fp16 version, needed for the Jetson Nano, failed at first.** Most likely, two sums inside it are too
   big for fp16. The fix still has to be tested on a GPU.

## Contents

| Folder or file | What is inside | Status |
|---|---|---|
| [`baseline/`](baseline/) | F3Loc: reproduction, the setting check, short walks | done |
| [`second-baseline/`](second-baseline/) | UnLoc: reproduction | done |
| [`shrinking/`](shrinking/) | do the models fit the boards, int8, board kit, UnLoc export | in progress |
| [`plan.md`](plan.md) | all findings and the next steps | |
| [`novelty-check.md`](novelty-check.md) | what is new compared with published work | |

## Next

1. Test UnLoc in fp16 with the fix (int8 is done).
2. Measure memory, then speed, on the Pi 5 and the Jetson Nano.
3. Train a much smaller network for the microcontrollers, taught by the bigger one.

For a quick look: [roadmap and main finding (PDF)](Thesis_Roadmap_and_Main_Finding.pdf). For the details: [`plan.md`](plan.md).
