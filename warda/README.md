# Warda

This part of the project: finding where a robot is from its camera and a building floorplan, and making
the networks that do it small enough for small boards, without losing accuracy.

## Big networks, small robots

GPS does not work well indoors, but most buildings have a floorplan. Recent methods that use one run on
large GPUs. A small robot has far less memory and computing power, so the networks have to shrink. The
question is how far they can be compressed and accelerated, and what limits them on each board: memory,
speed, and/or accuracy.

All details are in the [progress report (PDF)](progress-report/Thesis_Progress_Report_IEEE.pdf).

## Main findings

1. **int8 keeps F3Loc's accuracy, but it is not enough for the microcontrollers.** F3Loc gets 4 times smaller
   with no measurable loss, and is still about 25 times too big for the GAP9 and 48 times for the ESP32-P4.
   So a much smaller network has to be trained.
2. **Accuracy drops as the robot takes fewer photos.** From 100-photo to 15-photo walks, F3Loc falls from
   94.6% to 39.9%, and UnLoc from 97.3% to 65.3%.
3. **A better matching step helps short walks, without training.** With PadLoc instead of F3Loc's own matching,
   corrected F3Loc is correct on 58.6% of 15-photo walks instead of 39.9%, and int8 still loses nothing.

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
| **Next: a new small network, trained** (MobileNetV3-Small, int8, at 320×240) | ~0.8 MB | just over | the network alone fits, but not together with PadLoc and the program code |

- **From version 2 to version 4, F3Loc gets 4 times smaller with no measurable loss** of accuracy, on walks
  and on single photos. At 50 photos the difference is 2 walks out of 78, too few to call a loss.
- **Even then it is still about 25 times too big for the GAP9 and 48 times for the ESP32-P4.** The 27 MB file
  alone is already far bigger than their fast memory.
- **Version 5 shows that smaller images do not work without retraining.** Whether they work after retraining is
  still open, so the photo size of the new network is not chosen yet (see [Next steps](#next-steps)).
- **Short walks are the weak point.** After 15 photos F3Loc is correct on 40% of walks, and the much bigger
  UnLoc on 65%. A better matching step raises F3Loc to 59% (next table).
- **UnLoc in int8 loses more as walks get shorter:** 0 to 3 points on walks of 20 photos or more, and
  4.1 ± 3.6 points on 15-photo walks, exactly where UnLoc is most useful. F3Loc lost nothing measurable.

**A better matching step (PadLoc), same network, no training**

[PadLoc](baseline/padloc/) is a published method, not ours. It joins 5 photos into one small map of the walls before
matching, while F3Loc matches one photo at a time. Its authors tested it with F3Loc as released and with UnLoc. We
tested it with corrected F3Loc, with F3Loc in int8, and with a coarser grid to save memory.

| Version | After a 100-photo walk | After a 50-photo walk | After a 15-photo walk |
|---|---|---|---|
| Corrected F3Loc, its own matching | 94.6% | 85.9% | 39.9% |
| **Corrected F3Loc + PadLoc** | **94.6%** | **88.5%** | **58.6%** |
| **int8 F3Loc + PadLoc** | **100%** | **89.7%** | **59.3%** |
| int8 F3Loc + PadLoc, small-memory version (20 cm grid) | 94.6% | 88.5% | 53.7% |

**Fewer photos also mean less computation,** because the network runs once per photo. With PadLoc, 35 photos are
about as accurate (86.5%) as 50 photos without it (85.9%): about 30% less network computation.

At 50 and 100 photos the differences are too small to be certain; at 15 photos the gain is clear (18.7 ± 6.6
points). The small-memory version is meant for the microcontrollers: it would need about 0.55 MB in the largest
test home (calculated), and it is still 13.4 ± 6.6 points better than int8 F3Loc's own matching on 15-photo walks.
[Details](baseline/padloc/)

### What the columns mean

The robot takes a photo, and the method answers with a **position on the floorplan**. We compare that
position with the true one.

- **File size:** how big the saved network is.
- **Memory while running:** how much memory the board needs while the network works on one photo. It holds
  two things: the network itself, and the results each layer passes on to the next one. For int8 that is
  about 26 + 11 = 37 MB. This is what has to fit on the board, not only the file. It is
  the least memory needed: ONNX Runtime on Colab used 156 MB, because it does not try to save memory. The floorplan table and the
  filter's probability map are extra and not counted here.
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

Smaller numbers (int8) are not enough, and smaller images fail without retraining. So the network itself has
to be smaller, and a new network has to be trained. The best candidate, MobileNetV3-Small, fits GAP9 on
its own at 320×240 and is just over the fast memory of the ESP32-P4. Its accuracy is not known until it is trained.

The floorplan table used for matching also has to shrink: it takes 0.7 to 4.1 MB per building in the test set,
and the filter's probability map needs about as much again. PadLoc needs neither: with a 20 cm grid it would take
about 0.55 MB in all (calculated).

**On the GAP9 this still does not fit all at once:** network 0.8 MB + PadLoc 0.55 MB + program code about 0.64 MB
(the value of another project, MiND-SLAM) = **about 2.0 MB, against 1.5 MB.** Even if the network and PadLoc take turns using the
same memory, it is about 1.75 MB. So part of the data has to go in slower memory, or the network has to be even smaller.

**Measured on Colab:** accuracy and file sizes ([int8 details](shrinking/int8-fix/)). The int8 accuracy is
*simulated*: numbers are rounded to int8, but computed in float on the GPU. Real int8 on Colab's processor gave distances 0.09 m
different on average, so the accuracy still has to be confirmed on the boards. **Estimates, not yet
measured on the boards:** memory while running, and speed ([microcontrollers](shrinking/fit-check/microcontrollers/), [Pi 5 and Jetson](shrinking/fit-check/pi5-jetson/)).

## How it works

```
camera image → network → distance to the walls → match against the floorplan → filter over the walk → position and heading
```

- **What the images are matched against:** not the floorplan drawing itself, but a table of wall distances
  computed once from it, every 10 cm and every 10°.
- **The output:** three numbers per photo: x and y in metres on the floorplan, and the heading.
- **The network is the big, slow part,** so that is the part I shrink. The matching and the filter are F3Loc's own, except in the PadLoc test.

**With PadLoc** (tested): the network stays the same, and PadLoc replaces the last two steps.

```
camera image → F3Loc's network in int8 → distance to the walls → PadLoc: match and filter → position and heading
```

**The next version** (not built yet) also replaces the network with a small new one:

```
camera image → small new network → distance to the walls → PadLoc: match and filter → position and heading
```

PadLoc uses a 10 cm grid on the Pi 5 and Jetson Nano, and a 20 cm grid on the microcontrollers.

Details: [`shrinking/floorplan-and-output/`](shrinking/floorplan-and-output/).

## Other results so far

1. **Both baselines are reproduced:** F3Loc and UnLoc give their papers' accuracy.
2. **One setting costs F3Loc about 10 points.** The released test scripts run BatchNorm in *training mode*,
   where the average comes from the one photo being tested. In *evaluation mode*, the usual setting for
   testing, the same weights are correct from one photo 47.0% of the time instead of 36.6%. The paper does not
   mention the setting. [Details](baseline/batchnorm-check/)
3. **Short walks are still hard.** At 15 photos, corrected F3Loc succeeds on 40% of walks and the much
   larger UnLoc on 65%. From 50 photos on there is no clear difference. [Details](baseline/short-walks/) With PadLoc's
   matching, F3Loc reaches 59%, and a clear difference to UnLoc can no longer be shown. [Details](baseline/padloc/)
4. **UnLoc in int8 is 4 times smaller (315 MB),** but it loses 4 points on 15-photo walks and is still over
   10 times bigger than int8 F3Loc. [Details](shrinking/unloc-export/)
5. **UnLoc's fp16 version, needed for the Jetson Nano, failed at first.** Most likely, two sums inside it are too
   big for fp16. The fix still has to be tested on a GPU.
6. **In a real building, accuracy can drop sharply** if the network was not trained there. In the UnLoc paper,
   F3Loc failed in such a building, but extra training on about 200 photos of it brought UnLoc from 40% to 100%
   on 50-photo walks (only 5 walks, within 2 m).

## Next steps

1. **Continue with F3Loc together with PadLoc.** F3Loc's network predicts the wall distances, and PadLoc does the
   matching and the filter. This is now our main pipeline: 10 cm grid on the Pi 5 and Jetson Nano, 20 cm on the
   microcontrollers.
2. **Make PadLoc small enough for the microcontrollers:** write its simpler search (about 0.55 MB by calculation)
   and check that it finds the same positions.
3. **Train a much smaller network with UnLoc as the teacher** (knowledge distillation), to replace F3Loc's network in
   front of PadLoc. UnLoc runs only during training, so its size does not matter. The new network is also trained
   without a teacher, to compare.
4. **Choose the photo size by training,** at 640×480, 480×360 and 320×240: the smallest size that still meets the
   accuracy targets.
5. **Test 4-bit weights** for the GAP9, without training, **and UnLoc in fp16** with the fix.
6. **Measure on the Pi 5 and the Jetson Nano:** memory first, then speed, for F3Loc with PadLoc, then UnLoc.
7. **Real building: ESB at AUS.** Get its floorplan, record walks with known positions, test, fine-tune on ESB
   photos, and test again.
8. **Later:** a smaller UnLoc (Depth Anything V2 Small) for the Pi 5 and Jetson Nano, if it beats F3Loc on short walks.

All steps in order, with what each needs: [`plan.md`](plan.md).

## Contents

| Folder or file | What is inside | Status |
|---|---|---|
| [`progress-report/`](progress-report/) | the full progress report: PDF and LaTeX | 30 Dec 2026 |
| [`baseline/`](baseline/) | F3Loc: reproduction, the setting check, short walks, PadLoc's matching | done |
| [`second-baseline/`](second-baseline/) | UnLoc: reproduction | done |
| [`shrinking/`](shrinking/) | do the models fit the boards, int8, board kit, UnLoc export | in progress |
| [`plan.md`](plan.md) | all findings and the next steps | |
| [`novelty-check.md`](novelty-check.md) | what is new compared with published work | |

For a quick look: [roadmap and main finding (PDF)](Thesis_Roadmap_and_Main_Finding.pdf). For the details: [`plan.md`](plan.md).
