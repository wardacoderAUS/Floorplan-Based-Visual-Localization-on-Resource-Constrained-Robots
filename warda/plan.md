# Where the work stands, main findings, and the plan

Status on 2 Jan 2027. The full write-up is the [progress report](progress-report/). How new this work is
compared with published work is in [`literature-review.md`](literature-review.md).

## Where the work stands

- **Phase 1, baselines: done.** F3Loc and UnLoc are both reproduced exactly from the authors'
  code and checkpoints.
- **Meeting of 24 Nov:** all four points answered (fit check as a desk estimate, quantization
  started, floorplan input and output representation explained). See
  [`../meetings/2026-11-24_action_items.md`](../meetings/2026-11-24_action_items.md).
- **Shrinking without retraining: done for F3Loc** (BatchNorm, fp16, int8, smaller inputs).
  The BatchNorm finding is confirmed with the authors' own scripts. int8 is repaired: 27 MB instead of
  104, with no measurable loss (int8 is simulated on the GPU, to be confirmed on the boards). **UnLoc in int8 is done:** 315 MB instead of 1.2 GB; it loses 0 to 3 points on
  walks of 20 photos or more and 4.1 ± 3.6 points on 15-photo walks. Its fp16 version failed; a fix is ready
  to test.
- **Boards: nothing measured yet.** The board kit is ready. The Jetson we have is the **Jetson Nano**, not the
  Orin Nano of the plan. The Orin Nano may come later, so its estimates stay.
- **Retraining (small backbones) and the anytime version: not started.**
- **Progress report:** written in IEEE format, 29 Dec: [`progress-report/`](progress-report/).

## What is in this folder

| What | Where | Status |
|---|---|---|
| Progress report (PDF, LaTeX) | [`progress-report/`](progress-report/) | 2 Jan 2027 |
| F3Loc reproduction (E1): notebook, patch, comparison, results | [`baseline/`](baseline/) | done |
| UnLoc reproduction (E2): notebook, patch, comparison, results | [`second-baseline/`](second-baseline/) | done |
| BatchNorm check on F3Loc, with the authors' scripts | [`baseline/batchnorm-check/`](baseline/batchnorm-check/) | done (Colab, 25 Dec) |
| F3Loc on short walks | [`baseline/short-walks/`](baseline/short-walks/) | done (Colab, 26 Dec) |
| F3Loc with PadLoc's matching | [`baseline/padloc/`](baseline/padloc/) | done (Colab CPU, 30 Dec) |
| Fit check: memory, then speed, on Pi 5, Jetson Nano and Orin Nano | [`shrinking/fit-check/pi5-jetson/`](shrinking/fit-check/pi5-jetson/) | desk estimate |
| Fit check on ESP32-P4 and GAP9 | [`shrinking/fit-check/microcontrollers/`](shrinking/fit-check/microcontrollers/) | desk estimate |
| What the images are matched against, and the output | [`shrinking/floorplan-and-output/`](shrinking/floorplan-and-output/) | done |
| F3Loc test files for the boards (32 images + expected outputs, 7 models) | [`shrinking/board-files/`](shrinking/board-files/) | done (Colab, 29 Nov) |
| Repair of the F3Loc int8 model | [`shrinking/int8-fix/`](shrinking/int8-fix/) | done (Colab, 26 Dec) |
| Board kit: memory and latency on Pi 5, Jetson Nano and Orin Nano | [`shrinking/board/`](shrinking/board/) | ready, not run on a board |
| UnLoc export to ONNX fp32, fp16, int8 | [`shrinking/unloc-export/`](shrinking/unloc-export/) | fp32 and int8 done (29 Dec), fp16 to be tested |
| F3Loc with fp16 and smaller photos: notebook, memory and time | [`shrinking/photo-size/`](shrinking/photo-size/) | done (Colab, 22 Nov; memory and time on a computer, 31 Dec) |
| F3Loc int8 that runs fully in int8, for the Pi 5 | [`shrinking/int8-fast/`](shrinking/int8-fast/) | done (Colab, 1 Jan 2027) |
| Literature review and novelty check | [`literature-review.md`](literature-review.md) | five rounds, the last by hand on 1 Jan 2027 |

## Main findings so far

**The main one: int8 keeps F3Loc's accuracy, but it is not enough for the microcontrollers.** The
position is correct on 94.6% of 100-photo walks with and without int8 (85.9% with both at 50 photos,
40.3 against 39.9% at 15), and from one photo 47.5 against 47.8%.
It makes the network 4 times smaller, and it is still about 25 times too big for the GAP9 and 48 times for the
ESP32-P4. Smaller images without retraining lose the accuracy (8.8 at 320×240) and still do not fit. So a much
smaller network has to be trained. The memory part is a desk estimate. Summary: [`README.md`](README.md).

**Also a main finding: accuracy drops as the robot takes fewer photos.** From 100-photo to 15-photo walks,
F3Loc falls from 94.6% to 39.9%, and UnLoc from 97.3% to 65.3%. One photo alone is never enough: even corrected
F3Loc is right from one photo only 47.8% of the time, so the photos of a walk are always combined, and F3Loc
uses walks of about 50 photos (85.9%).

**A better matching step recovers part of that loss without training.** With PadLoc's matching, corrected F3Loc is
correct on 58.6% of 15-photo walks instead of 39.9%, and int8 on 59.3%. A clear difference to UnLoc
can then no longer be shown (6.7 points, ± 9.5 when counted by home, see
[margins](baseline/padloc/results/margins_by_home.md)).

### 1. Both baselines reproduce exactly

- **F3Loc:** 26 of 26 paper numbers within 0.1 points (Gibson, Tables 1 to 3), with no dropped
  frames.
- **UnLoc:** all 10 success rates of its Table 1 match exactly, plus its single-image numbers.
  One RMSE pair differs (0.20 / 0.33 m against 0.16 / 0.28); the paper likely repeated the
  value from the row without post-processing. Not confirmed.
- One image alone is ambiguous (the best single-image F3Loc model puts about 45% of samples
  within 1 m), and the filter over 100 frames fixes most of that (94.6% of walks succeed). So
  on a robot the filter cannot be dropped.
- UnLoc's strength is short walks, at the cost of a 305 M-parameter encoder. At 15 frames it succeeds
  live on 65.3% of walks, against 39.9% for corrected F3Loc. From 50 frames on there is no clear
  difference: [`baseline/short-walks/`](baseline/short-walks/).

### 2. F3Loc is better than its paper says (BatchNorm): confirmed

BatchNorm rescales the numbers inside a network. In **training mode** it uses the current batch,
which is just the one test image; in **evaluation mode**, the normal one for testing, it uses fixed
averages learned in training. F3Loc's scripts switch only the fusion network to evaluation mode, and the
paper does not say which mode was used. With the authors' scripts, the same released weights and only this
setting changed:

| Test | Mono, as released | Mono, evaluation mode | Fusion, as released |
|---|---|---|---|
| Gibson(f), R@1m, 2,007 samples | 36.6 | **47.0** (+10.5 ± 2.1) | 47.4 |
| Gibson(g), R@1m, 4,014 samples | 33.6 | **43.5** (+9.9 ± 1.5) | 44.4 |
| Walks of 100 frames within 1 m | 33 of 37 | **35 of 37** | 35 of 37 |

- **Why evaluation mode is right, not only better:** it is the intended way to test BatchNorm; the authors
  use it themselves for the fusion model; their training framework (PyTorch Lightning) uses it when it
  validates; it uses nothing from the test data; and it improves all nine test scenes.
- **Why it matters:** it is free accuracy, and every shrunk model has to be compared with the
  corrected network. A shrunk model at 42 looks better than 36.6, but it is a loss against 47.0.
- **One corrected mono network does about as well as F3Loc's full fusion model at 1 m**, so the
  boards may need only one network. Fusion stays better within 10 cm (14.2 against 9.2 on
  Gibson(f), 12.2 against 8.6 on Gibson(g)).
- **Careful:** the mono network inside the fusion checkpoint has different weights from the one
  released on its own. So this compares released models; it does not show that fusion adds nothing.
- **Probably an oversight, not confirmed by the authors.** UnLoc's scripts also run its head in training mode;
  evaluation mode is not tested there yet.
- Averages re-estimated on 256 training images give 47.8 on Gibson(f) and 35 of 37 walks. This is
  the reference for shrinking ("corrected F3Loc").

Details and all networks: [`baseline/batchnorm-check/`](baseline/batchnorm-check/).

### 3. fp16 is free

Corrected F3Loc in fp16: R@1m 47.7 and 35 of 37 walks, at half the weight memory (52 MB).

### 4. Smaller inputs collapse without retraining

| Input | Compute | R@1m (%) | SR@1m (%) |
|---|---|---|---|
| 640×480 (corrected) | 41 GMACs | 47.8 | 94.6 |
| 480×360 | 23 GMACs | 27.6 | 73.0 |
| 320×240 | 10 GMACs | 8.7 | 13.5 |
| 240×180 | 6 GMACs | 5.5 | 5.4 |

Cause: at 320×240 the network predicts walls about 1.6 times farther away (median, on the 32
board test images). It judges distance partly from how big things look in pixels, so a smaller
image looks farther away. **Tested with F3Loc only, and only without retraining:** it does not show what a
network trained on small photos can do. So the photo size of the next network is not chosen yet (step 13).

### 5. int8 works once the last part of the network stays in float

The first export was broken. On the 32 board test images, it gives only 31 distinct distances. They sit
on a grid of about 0.1 m (one int8 step), with gaps of up to about 0.5 m between the values
that are used. No output is below 1.45 m, while about half of the fp32 outputs are. Mean
difference from fp32: 0.96 m; correlation 0.52. The 320×240 int8 model gives 14 outputs of
0.00 m. Details: [`shrinking/board-files/`](shrinking/board-files/).

**Repaired (26 Dec):** int8 now gives R@1m 47.5 against 47.8 in full precision (−0.3 ± 1.2) and the same
35 of 37 walks, in 27 MB instead of 104. The first export gives 5.8. The cause was the small last part of
the network: attention alone in int8 gives an average distance error of 0.86 m and the depth step 0.27 m,
against 0.03 m with that part in float. Details: [`shrinking/int8-fix/`](shrinking/int8-fix/).

**UnLoc in int8 (done 29 Dec):** 315 MB instead of 1.2 GB, with its small final part kept in float. Live (without
its final step):

| Walk length | 100 | 50 | 35 | 20 | 15 | one photo |
|---|---|---|---|---|---|---|
| fp32 | 97.3 | 92.3 | 88.3 | 70.5 | 65.3 | 64.7 |
| int8 | 97.3 | 91.0 | 85.6 | 68.0 | 61.2 | 58.0 |
| difference | 0.0 | −1.3 ± 2.5 | −2.7 ± 3.0 | −2.5 ± 4.3 | **−4.1 ± 3.6** | −6.7 |

The loss grows as walks get shorter and is measurable at 15 photos (18 walks lost, 7 gained), exactly where
UnLoc is most useful. With UnLoc's final step, the 15-photo loss is only 1.1 ± 3.4 points (80.2 against 81.3%).
F3Loc lost nothing measurable at any length.

**UnLoc in fp16:** the first version gave no valid numbers on the GPU, most likely because two sums in its head
are too big for fp16. The fix still has to be tested on a GPU (the 29 Dec run used an older copy of the notebook
without the fix). Details: [`shrinking/unloc-export/`](shrinking/unloc-export/).

### 6. Which limit hits first on each board (desk estimate)

| Board | Memory | Speed | Limit |
|---|---|---|---|
| Raspberry Pi 5 | both models fit in 8 GB | F3Loc ~0.9 s (fp32), ~0.2 s (int8); UnLoc ~4–15 s (int8) | speed |
| Jetson Nano (current board) | F3Loc fits in 4 GB; UnLoc tight in fp32, fp16 should fit | F3Loc ~0.3–0.6 s (fp16); UnLoc ~6–10 s; no int8 on its GPU | speed |
| Jetson Orin Nano (maybe later) | both models fit in 8 GB | F3Loc ~10–30 ms (fp16); UnLoc ~0.1–0.6 s | speed (UnLoc only) |
| ESP32-P4 | F3Loc needs ~37 MB at int8, 0.77 MB fast memory | seconds even if it fit | memory first |
| GAP9 | 1.5 MB L2 | seconds even if it fit | memory first |

Quantization gives 4×; after it, F3Loc is still about 25× too big for the GAP9 and 48× for the ESP32-P4. Only a
small backbone fits (for example MobileNetV3-Small at 320×240, int8, about 0.8 MB), and it needs training. Together with PadLoc (0.55 MB)
and the program code (about 0.64 MB in MiND-SLAM) it is about 2.0 MB, more than the GAP9's 1.5 MB, so part of the
data has to go in slower memory or the network has to be even smaller. The
floorplan lookup table (wall distances every 10 cm and 10°, float32) is 0.7 to 4.1 MB per test scene, and the
filter's probability map is about as big again. PadLoc needs neither, and is planned there with a 20 cm grid.

**Time to find the position:** with 50 photos, F3Loc on the Jetson Nano would need about 15–30 s (86% of walks);
UnLoc would need 35 photos for a similar accuracy, about 3.5–6 minutes. With PadLoc, F3Loc also needs only 35 photos
(86.5%), about 10–21 s plus PadLoc's own time, which is not measured on the boards yet (estimates).

### 7. Real buildings (from the UnLoc paper, not our test)

In a real university building that was not used for training, F3Loc was correct on 0% of walks and UnLoc on
40–50% of 50-photo and 100-photo walks, but only 17% of 15-photo walks. After extra training on about 200 photos of that building, UnLoc rose from 40% to 100% on 50-photo
walks (within 2 m); F3Loc stayed at 20% or less. These tests have very few walks (2 to 18 per length), so they
show a direction, not what to expect in ESB.

## Next steps (open for discussion)

- **First: continue with F3Loc together with PadLoc.** F3Loc is over 10 times smaller than UnLoc and loses nothing
  measurable in int8. PadLoc replaces its matching and filter and needs no training: int8 F3Loc goes from 40.3 to
  59.3% on 15-photo walks. The small network will later replace F3Loc's network in front of PadLoc.
- **Second: use UnLoc as the teacher** of a much smaller network (knowledge distillation). It is about 25 points
  better on short walks, gives 40 distances per photo like F3Loc, and says how sure it is about each one. A
  teacher never runs on the robot, so its size does not matter. How it works:
  1. UnLoc looks at each training photo once and gives its 40 distances and 40 uncertainties.
  2. The small network (the student) looks at the same photo and gives its own 40 distances. F3Loc's design gives
     one distance per 16 pixels of width, so only 20 at 320×240; the features are therefore widened to 40 columns.
  3. The student learns from the true distances and from UnLoc's answers, trusting UnLoc less where it is unsure.
  4. Only the student goes on the robot.

  It is not certain that a teacher helps, so the student is also trained without one, and with corrected F3Loc
  as the teacher, to compare.

**Design constraints and possible targets (to be agreed):**

| Constraint | Possible target | F3Loc in int8 today |
|---|---|---|
| Memory (GAP9) | at most 1.5 MB, with the floorplan table, the filter's map and the program code (code took 0.64 MB in MiND-SLAM) | ~37 MB |
| Time per photo | at most 100 ms (or 33 ms) | ~0.2 s (Pi 5) |
| 50-photo walks | at least 80% correct | 85.9% (89.7% with PadLoc, older int8 file) |
| 15-photo walks | at least 40% correct | 40.3% (59.3% with PadLoc) |

## Plan

In order; each step says what it needs. Steps 1 to 8 need only Colab and Drive. The board runs come before the
training, to replace the estimates with real numbers.

**Without training**

1. ✅ **Confirm the BatchNorm finding** with the authors' scripts: done, see finding 2. F3Loc's
   GitHub issues were also searched on 26 Dec: nobody has reported it there.
2. ✅ **Fix int8:** done, see [`shrinking/int8-fix/`](shrinking/int8-fix/).
3. ✅ **Run F3Loc on the short walks:** done, see [`baseline/short-walks/`](baseline/short-walks/).
4. **Finish the UnLoc export notebook.** ✅ fp32 and int8 at all walk lengths (29 Dec). **Left: fp16 with the
   fix**, about 1.5 hours of GPU (estimate); use the newest notebook, not the older copy on Drive. **Extra
   experiment:** UnLoc also runs its head's BatchNorm in training mode, so test evaluation mode there too.
5. **Test the cheap fix for small inputs:** rescale the 480×360 and 320×240 depths by one factor found on
   training photos and re-score. This shows how much of the loss is the wrong scale and how much is lost detail.
6. ✅ **Add the F3Loc notebook for fp16 and smaller photos:** done, see [`shrinking/photo-size/`](shrinking/photo-size/).
7. ✅ **Test PadLoc's matching and filter with F3Loc:** done (30 Dec), see [`baseline/padloc/`](baseline/padloc/).
   Corrected F3Loc goes from 39.9 to 58.6% on 15-photo walks (+18.7 ± 6.6), int8 to 59.3%. With a 20 cm grid and
   1 byte per square, for the microcontrollers, int8 still gives 53.7%, against 40.3% with F3Loc's own matching.
   **Decision:** PadLoc is the matching step of the next version, with 20 cm on the microcontrollers. On the Pi 5 and
   Jetson Nano it is 10 or 20 cm, depending on the first open question below. **Left:** the simpler search below, and speed on the boards.
8. **Try 4-bit weights on F3Loc**, for the GAP9 only (the ESP32-P4's library offers 8 and 16 bits). By
   calculation about 24 MB while running, still about 16 times too big for the GAP9. The experiment
   measures the real file size and the accuracy; the final part stays in full precision.

**Board runs**

9. **Pi 5 and Jetson Nano: memory first, then latency** (p50, p99, p99.9, max over at least 2,000
   frames) for F3Loc (fp32, fp16, and fixed int8 on the Pi 5) with PadLoc's matching, then UnLoc. The kit has only been tested with
   stand-in models, so the first session is for getting it running on real hardware.
10. **Put the small networks on the GAP9 and ESP32-P4 before training them.** Memory and time do not depend on the
    training, only the accuracy does. So this shows which networks really fit, before any time is spent on training.
11. **Replace the desk estimates** in both fit-check folders with the measurements.

**Training, inshaAllah** (on the computing cluster of AUS)

12. **Retrain F3Loc unchanged** to check the training setup: the result should be close to 47.8% from one photo.
13. **Choose the photo size: not decided yet.** Smaller photos save memory, but without retraining F3Loc's accuracy
    collapses (one photo: 47.8% at 640×480, 27.6% at 480×360, 8.7% at 320×240). Not tested with UnLoc. After
    step 5, train at 640×480, 480×360 and 320×240 and take the smallest size that meets the accuracy targets.
    With MobileNetV3-Small in int8 they need about 2.5, 1.5 and 0.8 MB (estimates; the GAP9 has 1.5). If only a
    large size works, the microcontrollers have to process the photo in parts or use slower memory.
14. **Train small backbones** (ResNet-18 to layer 3, MobileNetV3-Large, MobileNetV4-Small, MobileNetV3-Small in full and
    half width, and MCUNet if it suits), each with
    UnLoc as the teacher, without a teacher, and with corrected F3Loc as the teacher, and each through the same
    steps: accuracy, then int8, then the board kit. This gives the accuracy-against-size curve down to
    microcontroller budgets. If int8 costs accuracy, simulate int8 during training.
15. **Write a simpler PadLoc search for the microcontrollers.** With the 20 cm grid, PadLoc's own search needs up to
    3.8 MB in our test homes; a direct search with small numbers would need about 0.55 MB (calculated). Check that
    it gives the same positions. **If it does not work,** make F3Loc's floorplan table and filter map small: one byte per distance instead of four, and a point
    every 20 cm instead of 10, would shrink the largest table from 4.1 to about 0.26 MB, and the map to about
    0.51 MB (calculated). Measure the accuracy cost.

**Real building: ESB at AUS, inshaAllah**

16. **Get the ESB floorplan**, keep only the walls, and set its scale.
17. **Record walks with known positions.** Keep separate walks for training and testing.
18. **Test F3Loc and UnLoc as they are, fine-tune on ESB photos, and test again** on walks not used for
    training, preferably on another floor. Start from about 200 photos and add more until the accuracy stops
    improving. The true wall distances come from the floorplan and the known positions, so nothing has to be
    measured by hand. Test the compressed networks on the same walks.

**Microcontrollers and the anytime version, inshaAllah**

19. **Use the small models and their sizes** for the ESP32-P4 and GAP9 ports, and use
    the timing harness for whole-pipeline numbers (network, matching and filter together).
    Network-only numbers from the board kit and whole-program numbers from the harness stay
    separate.
20. **Build the anytime version:** a coarse pose first, refined while time remains, with an
    accuracy-against-deadline curve for each board.
21. **Repeat the novelty search** before each milestone and before submission.
22. **Write the thesis as results land:** the progress report is the starting point.

## Open questions for Dr. Hassan

- Should every board run the same version, the one that fits the smallest board, or should each board run the most
  accurate one that fits? The thesis plan says the same. This also decides 10 or 20 cm squares in PadLoc.
- Which deadline should the thesis use: 33 ms (30 frames a second) or 100 ms (10 a second)?
- Are the possible targets above right (memory, time per photo, 50-photo and 15-photo walks)?
- Should the corrected (evaluation-mode BatchNorm) F3Loc be the reference from now on, with the
  published numbers kept as the reproduction? Is it worth reporting to the F3Loc authors?
- Can shrinking move on to retraining, since without retraining it stops at fp16 and int8?
- When laser came up on 24 Nov, was it a laser sensor (LiDAR) or the LASER method in the plan?

Answered: is there GPU access beyond Colab for training? Yes, there is an account on the AUS HPC
cluster. Logging in is in progress; GPU type and time limits still to be checked.
