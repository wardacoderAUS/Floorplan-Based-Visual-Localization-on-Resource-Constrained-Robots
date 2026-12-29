# Where I stand, main findings, and the plan

Status on 28 Dec 2026. How new this work is compared with published work is in
[`novelty-check.md`](novelty-check.md).

## Where I stand

- **Phase 1, baselines: done.** F3Loc and UnLoc are both reproduced exactly from the authors'
  code and checkpoints.
- **Meeting of 24 Nov:** all four points answered (fit check as a desk estimate, quantization
  started, floorplan input and output representation explained). See
  [`../meetings/2026-11-24_action_items.md`](../meetings/2026-11-24_action_items.md).
- **Shrinking without retraining: mostly done for F3Loc** (BatchNorm, fp16, smaller inputs).
  The BatchNorm finding is confirmed with the authors' own scripts. int8 is repaired: 27 MB instead of
  104, with no measurable loss. UnLoc in int8 is 315 MB instead of 1.2 GB and loses 0 to 3 points on
  walks so far. Its fp16 version failed; a fix is ready to test.
- **Boards: nothing measured yet.** The board kit is ready, to run after exams. The Jetson
  we have is the **Jetson Nano**, not the Orin Nano of the plan. The Orin Nano may come later, so
  its estimates stay.
- **Retraining (small backbones) and the anytime version: not started.**

## What I have

| What | Where | Status |
|---|---|---|
| F3Loc reproduction (E1): notebook, patch, comparison, results | [`baseline/`](baseline/) | done |
| UnLoc reproduction (E2): notebook, patch, comparison, results | [`second-baseline/`](second-baseline/) | done |
| BatchNorm check on F3Loc, with the authors' scripts | [`baseline/batchnorm-check/`](baseline/batchnorm-check/) | done (Colab, 25 Dec) |
| F3Loc on short walks | [`baseline/short-walks/`](baseline/short-walks/) | done (Colab, 26 Dec) |
| Fit check: memory, then speed, on Pi 5, Jetson Nano and Orin Nano | [`shrinking/fit-check/pi5-jetson/`](shrinking/fit-check/pi5-jetson/) | desk estimate |
| Fit check on ESP32-P4 and GAP9 | [`shrinking/fit-check/microcontrollers/`](shrinking/fit-check/microcontrollers/) | desk estimate |
| What the images are matched against, and the output | [`shrinking/floorplan-and-output/`](shrinking/floorplan-and-output/) | done |
| F3Loc test files for the boards (32 images + expected outputs, 7 models) | [`shrinking/board-files/`](shrinking/board-files/) | done (Colab, 29 Nov) |
| Repair of the F3Loc int8 model | [`shrinking/int8-fix/`](shrinking/int8-fix/) | done (Colab, 26 Dec) |
| Board kit: memory and latency on Pi 5, Jetson Nano and Orin Nano | [`shrinking/board/`](shrinking/board/) | ready, not run on a board |
| UnLoc export to ONNX fp32, fp16, int8 | [`shrinking/unloc-export/`](shrinking/unloc-export/) | fp32 done, int8 almost done, fp16 to be tested |
| F3Loc shrinking notebook (steps R0 to R6) | Drive, `Thesis/E9/` | results below; to be added here |
| Novelty check | [`novelty-check.md`](novelty-check.md) | done |

## Main findings so far

**The main one: int8 keeps F3Loc's accuracy, but it is not enough for the microcontrollers.** The
position is correct on 94.6% of 100-photo walks with and without int8 (83.3 against 85.9% at 50 photos,
40.3 against 39.9% at 15), and from one photo 47.5 against 47.8%.
It makes the network 4 times smaller, and it is still 25 to 50 times too big for the ESP32-P4 and GAP9.
Smaller images without retraining lose the accuracy (8.8 at 320×240) and still do not fit. So a much
smaller network has to be trained, which is the reason for steps 9 to 11. It comes from findings 4, 5
and 6 below; the memory part is a desk estimate. Summary: [`README.md`](README.md).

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
averages learned in training. F3Loc's scripts switch only the fusion network to evaluation mode.
With the authors' scripts, the same released weights and only this setting changed:

| Test | Mono, as released | Mono, evaluation mode | Fusion, as released |
|---|---|---|---|
| Gibson(f), R@1m, 2,007 samples | 36.6 | **47.0** (+10.5 ± 2.1) | 47.4 |
| Gibson(g), R@1m, 4,014 samples | 33.6 | **43.5** (+9.9 ± 1.5) | 44.4 |
| Walks of 100 frames within 1 m | 33 of 37 | **35 of 37** | 35 of 37 |

- **Why it matters:** it is free accuracy, and every shrunk model has to be compared with the
  corrected network. A shrunk model at 42 looks better than 36.6, but it is a loss against 47.0.
- **One corrected mono network does about as well as F3Loc's full fusion model at 1 m**, so the
  boards may need only one network. Fusion stays better within 10 cm (14.2 against 9.2 on
  Gibson(f), 12.2 against 8.6 on Gibson(g)).
- **Careful:** the mono network inside the fusion checkpoint has different weights from the one
  released on its own. So this compares released models; it does not show that fusion adds nothing.
- The walks are only 37, so two more successes can be chance. The single images are the evidence.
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
image looks farther away. Fine-tuning at the smaller size should fix this; rescaling the
predicted depths is a cheap first test.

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

**UnLoc in int8 (28 Dec):** 315 MB instead of 1.2 GB. Without post-processing, 97.3 / 91.0 / 85.6 / 68.0% of
walks at 100 / 50 / 35 / 20 frames, against 97.3 / 92.3 / 88.3 / 70.5 in fp32. From one photo it drops from
64.7 to 58.0%, so UnLoc is more sensitive to int8 than F3Loc. 15 frames is still to run.

**UnLoc in fp16:** the first version gave no valid numbers on the GPU, most likely because two sums in its head
are too big for fp16. The fix still has to be tested on a GPU. Details:
[`shrinking/unloc-export/`](shrinking/unloc-export/).

### 6. Which limit hits first on each board (desk estimate)

| Board | Memory | Speed | Limit |
|---|---|---|---|
| Raspberry Pi 5 | both models fit in 8 GB | F3Loc ~0.9 s (fp32), ~0.2 s (int8); UnLoc seconds | speed |
| Jetson Nano (current board) | F3Loc fits in 4 GB; UnLoc tight in fp32, fp16 should fit | F3Loc ~0.3–0.6 s (fp16); UnLoc ~6–10 s; no int8 on its GPU | speed |
| Jetson Orin Nano (maybe later) | both models fit in 8 GB | F3Loc ~10–30 ms (fp16); UnLoc ~0.1–0.6 s | speed (UnLoc only) |
| ESP32-P4 | F3Loc needs ~37 MB at int8, 0.77 MB fast memory | seconds even if it fit | memory first |
| GAP9 | 1.5 MB L2 | seconds even if it fit | memory first |

Quantization gives 4×; after it, F3Loc is still 25 to 50× too big for a microcontroller. Only a small backbone
fits (for example MobileNetV3-Small at 320×240, int8, about 0.8 MB), and it needs training. The
floorplan lookup table (wall distances every 10 cm and 10°, float32) is 0.7 to 4.1 MB per test scene,
so it also has to be made smaller there.

## Next step: F3Loc first, UnLoc as the teacher (29 Dec, open for discussion)

- **Start with F3Loc.** It is over 10 times smaller, loses nothing measurable in int8, and most of its
  experiments are done. UnLoc needs fewer photos (88% of walks correct at 35 photos, against 62%), but each
  photo would take about 6–10 s on the Jetson Nano, against 0.3–0.6 s (estimates).
- **Use UnLoc only as the teacher for now.** It is about 25 points better on short walks, gives distances in the
  same form as F3Loc, and says how sure it is. A teacher never runs on the robot, so its size does not matter.
- **Maybe later: UnLoc with a small encoder** (Depth Anything V2 Small, 24.8 M parameters, already supported
  by UnLoc's code), for the Pi 5 and the Jetson Nano. If it does not beat F3Loc on short walks at a similar size,
  stop there.
- **Constraints:** memory (1.5 MB on GAP9), speed (33 or 100 ms per photo, to be decided) and accuracy, which
  also depends on the number of photos.

## Plan

In order; each step says what it needs. Steps 1 to 6 need only Colab and Drive, so they can go
ahead before the board runs.

**Before the next meeting with Dr. Hassan**

1. ✅ **Confirm the BatchNorm finding** with the authors' scripts: done, see finding 2. F3Loc's
   GitHub issues were also searched on 26 Dec: nobody has reported it there.
2. ✅ **Fix int8 and finish R7 and R8:** done, see [`shrinking/int8-fix/`](shrinking/int8-fix/).
3. ✅ **Run F3Loc on the short walks:** done, see [`baseline/short-walks/`](baseline/short-walks/).
4. **Run the UnLoc export notebook** (fp32, fp16, int8: memory and accuracy at all walk lengths).
   Rewritten so that one file works on every board: the Jetson Nano's TensorRT 8.2 could not have
   read the first version. *fp32 done, int8 done except 15-frame walks. Left: that and fp16, about 1.5 hours
   of GPU (estimate).* **Extra experiment:** UnLoc also runs its head's
   BatchNorm in training mode, so test evaluation mode there too.
5. **Test the cheap fix for small inputs:** rescale the 480×360 and 320×240 depths and re-score.
6. **Add the F3Loc shrinking notebook and its R0 to R8 results** to [`shrinking/`](shrinking/).

   *No training needed for the next two:*
   - **Test PadLoc's matching and filter with F3Loc.** [PadLoc](https://github.com/mbookhahn/padloc) keeps
     F3Loc's network and changes only what comes after it. Its paper reports 49.6% instead of 29.1% on
     15-photo walks. Those numbers match F3Loc as released, so the gain with our corrected F3Loc (39.9%) is
     not known. First reproduce their number, then corrected F3Loc in fp32 and int8. The wall distances are
     already saved on Drive from the short-walks notebook, so no GPU should be needed.
   - **Try 4-bit weights on F3Loc**, for the GAP9 only (the ESP32-P4's library offers 8 and 16 bits). By
     calculation about 24 MB while running, still about 16 times too big for the GAP9. The experiment
     measures the file size and the accuracy.

**Board runs**

7. **Pi 5 and Jetson Nano: memory first, then latency** (p50, p99, p99.9, max over at least 2,000
   frames) for F3Loc (fp32, fp16, and fixed int8 on the Pi 5), then UnLoc. The kit has only been tested with
   stand-in models, so the first session is for getting it running on real hardware.
8. **Replace the desk estimates** in both fit-check folders with the measurements.

**Shrinking part two: retraining, inshaAllah** (on the AUS HPC cluster, which has GPU nodes)

9. **Choose the photo size: not decided yet.** Smaller photos save memory, but without retraining F3Loc's accuracy
   collapses (one photo: 47.8% at 640×480, 27.6% at 480×360, 8.7% at 320×240). Not tested with UnLoc. After the
   cheap test in step 5, train at 640×480, 480×360 and 320×240 and take the smallest size that meets the accuracy
   targets. With MobileNetV3-Small in int8 they need about 2.5, 1.5 and 0.8 MB (estimates; the GAP9 has 1.5).
10. **Train small backbones** (ResNet-18 to layer 3, MobileNetV3-Large and -Small,
    EfficientNet-B0), each with and without a teacher (UnLoc first, corrected F3Loc for comparison), and
    each through the same steps: accuracy, then int8, then the board kit. This gives the accuracy-against-size curve down to
    microcontroller budgets.
11. **Make the floorplan lookup small** (fp16, int8, or computed from a vector floorplan) and
    measure the accuracy cost. The filter's
    probability map is as big as the lookup, so it has to shrink too.

**Microcontrollers and the anytime version, inshaAllah**

12. **Use the small models and their sizes** for the ESP32-P4 and GAP9 ports, and use
    the timing harness for whole-pipeline numbers (network, matching and filter together).
    Network-only numbers from my board kit and whole-program numbers from the harness stay
    separate.
13. **Build the anytime version:** a coarse pose first, refined while time remains, with an
    accuracy-against-deadline curve for each board.
14. **Repeat the novelty search** before each milestone and before submission.
15. **Write the thesis as results land:** background, the two reproductions and the shrinking
    method first; the BatchNorm finding, the int8 diagnosis and the resolution effect already
    make clear results sections.

## Open questions for Dr. Hassan

- Which deadline should the thesis use: 33 ms (30 frames a second) or 100 ms (10 a second)?
- When laser came up on 24 Nov, was it a laser sensor (LiDAR) or the LASER method in the plan?
- Should the corrected (evaluation-mode BatchNorm) F3Loc be the reference from now on, with the
  published numbers kept as the reproduction? Is it worth reporting to the F3Loc authors?
- Can shrinking move on to retraining, since without retraining it stops at fp16 and int8?

Answered: is there GPU access beyond Colab for training? Yes, I have an account on the AUS HPC
cluster. Logging in is in progress; GPU type and time limits still to be checked.

**Real building: ESB at AUS, inshaAllah**

14. **Get the ESB floorplan**, keep only the walls, and set its scale.
15. **Record walks with known positions.** Keep separate walks for training and testing.
16. **Test F3Loc and UnLoc as they are, fine-tune on ESB photos, and test again** on walks not used for
    training. In UnLoc's paper about 200 photos of a new building were enough to go from 40 to 100% on
    50-photo walks (only 5 walks, within 2 m). F3Loc stayed at 20% or less. We can use more photos.
