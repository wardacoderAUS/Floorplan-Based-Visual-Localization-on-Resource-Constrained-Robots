# Where I stand, main findings, and the plan

Status on 25 Dec 2026. How new this work is compared with published work is in
[`novelty-check.md`](novelty-check.md).

## Where I stand

- **Phase 1, baselines: done.** F3Loc and UnLoc are both reproduced exactly from the authors'
  code and checkpoints.
- **Meeting of 24 Nov:** all four points answered (fit check as a desk estimate, quantization
  started, floorplan input and output representation explained). See
  [`../meetings/2026-11-24_action_items.md`](../meetings/2026-11-24_action_items.md).
- **Shrinking without retraining: mostly done for F3Loc** (BatchNorm, fp16, smaller inputs).
  int8 is exported but broken and still has to be redone; UnLoc shrinking has not run yet.
- **Boards: nothing measured yet.** The board kit is ready; the boards are with Shams.
- **Retraining (small backbones) and the anytime version: not started.**

## What I have

| What | Where | Status |
|---|---|---|
| F3Loc reproduction (E1): notebook, patch, comparison, results | [`baseline/`](baseline/) | done |
| UnLoc reproduction (E2): notebook, patch, comparison, results | [`second-baseline/`](second-baseline/) | done |
| Fit check: memory, then speed, on Pi 5 and Jetson Orin Nano | [`shrinking/fit-check/pi5-jetson/`](shrinking/fit-check/pi5-jetson/) | desk estimate |
| Fit check on ESP32-P4 and GAP9 | [`shrinking/fit-check/microcontrollers/`](shrinking/fit-check/microcontrollers/) | desk estimate |
| What the images are matched against, and the output | [`shrinking/floorplan-and-output/`](shrinking/floorplan-and-output/) | done |
| F3Loc test files for the boards (32 images + expected outputs, 7 models) | [`shrinking/board-files/`](shrinking/board-files/) | done (Colab, 29 Nov) |
| Board kit: memory and latency on Pi 5 and Jetson | [`shrinking/board/`](shrinking/board/) | ready, not run on a board |
| UnLoc export to ONNX fp32, fp16, int8 | [`shrinking/unloc-export/`](shrinking/unloc-export/) | ready, not run |
| F3Loc shrinking notebook (steps R0 to R6) | Drive, `Thesis/E9/` | results below; to be added here |
| Novelty check | [`novelty-check.md`](novelty-check.md) | done |

## Main findings so far

### 1. Both baselines reproduce exactly

- **F3Loc:** 26 of 26 paper numbers within 0.1 points (Gibson, Tables 1 to 3), with no dropped
  frames.
- **UnLoc:** all 10 success rates of its Table 1 match exactly, plus its single-image numbers.
  One RMSE pair differs (0.20 / 0.33 m against 0.16 / 0.28); the paper likely repeated the
  value from the row without post-processing. Not confirmed.
- One image alone is ambiguous (the best single-image F3Loc model puts about 45% of samples
  within 1 m), and the filter over 100 frames fixes most of that (94.6% of walks succeed). So
  on a robot the filter cannot be dropped.
- UnLoc's strength is short walks (81.3% success at 15 frames against 28.4% for F3Loc mono, the
  latter from the UnLoc paper), at the cost of a 305 M-parameter encoder.

### 2. F3Loc is better than its paper says (BatchNorm)

F3Loc's evaluation scripts call `.eval()` only on the fusion network, so the single-image,
multi-view and hard-selection networks run BatchNorm in training mode. With the same released
weights:

| Step | What changed | Weights | R@1m (%) | SR@1m (%) |
|---|---|---|---|---|
| R0 | Authors' maths (BatchNorm in training mode) | 104 MB | 36.6 | 89.2 |
| R1 | BatchNorm in evaluation mode | 104 MB | 47.0 | 94.6 |
| R2 | BatchNorm statistics re-estimated on 256 training images | 104 MB | 47.8 | 94.6 |

R@1m on 2,007 Gibson(f) samples; SR@1m on 37 Gibson(t) walks of 100 frames. One network now
matches the paper's best result (fusion, 94.6), which used three networks. Still to confirm
with the authors' own scripts, and on Gibson(g), multi-view and short walks.

### 3. fp16 is free

R2 in fp16: R@1m 47.7, SR@1m 94.6, at half the weight memory (52 MB).

### 4. Smaller inputs collapse without retraining

| Input | Compute | R@1m (%) | SR@1m (%) |
|---|---|---|---|
| 640×480 (R2) | 41 GMACs | 47.8 | 94.6 |
| 480×360 | 23 GMACs | 27.6 | 73.0 |
| 320×240 | 10 GMACs | 8.7 | 13.5 |
| 240×180 | 6 GMACs | 5.5 | 5.4 |

Cause: at 320×240 the network predicts walls about 1.6 times farther away (median, on the 32
board test images). It judges distance partly from how big things look in pixels, so a smaller
image looks farther away. Fine-tuning at the smaller size should fix this; rescaling the
predicted depths is a cheap first test.

### 5. int8 as exported is broken, not just lossy

On the 32 board test images, the 640×480 int8 model gives only 31 distinct distances. They sit
on a grid of about 0.1 m (one int8 step), with gaps of up to about 0.5 m between the values
that are used. No output is below 1.45 m, while about half of the fp32 outputs are. Mean
difference from fp32: 0.96 m; correlation 0.52. The 320×240 int8 model gives 14 outputs of
0.00 m. This points to the depth head being quantized with too coarse a range, which is a
setting to change, not a limit of int8. Details: [`shrinking/board-files/`](shrinking/board-files/).

### 6. Which limit hits first on each board (desk estimate)

| Board | Memory | Speed | Limit |
|---|---|---|---|
| Raspberry Pi 5 | both models fit in 8 GB | F3Loc ~0.9 s (fp32), ~0.2 s (int8); UnLoc seconds | speed |
| Jetson Orin Nano | both models fit in 8 GB | F3Loc ~10–30 ms (fp16); UnLoc ~0.1–0.6 s | speed (UnLoc only) |
| ESP32-P4 | F3Loc needs ~37 MB at int8, 0.77 MB fast memory | seconds even if it fit | memory first |
| GAP9 | 1.5 MB L2 | seconds even if it fit | memory first |

Quantization gives 4×; F3Loc needs 25 to 50× to fit a microcontroller. Only a small backbone
fits (for example MobileNetV3-Small at 320×240, int8, about 0.8 MB), and it needs training. The
floorplan lookup table (wall distances every 10 cm and 10°, float32) is several MB per scene,
so it also has to be made smaller there.

## Plan

In order; each step says what it needs. Steps 1 to 6 need only Colab and Drive, so they can go
ahead while the boards are with Shams.

**Before the next meeting with Dr. Hassan**

1. **Confirm the BatchNorm finding** with the authors' scripts plus `.eval()` for each network,
   on Gibson(f), Gibson(g) and Gibson(t), for mono, multi-view and hard selection. Check F3Loc's
   GitHub issues by hand. Needs: the E1 notebook as is.
2. **Fix int8 and finish R7 and R8:** keep the head and output in fp32, calibrate with
   percentile or entropy ranges, check each layer's sensitivity, then measure accuracy and
   rebuild the board files. Needs: step 1's decision on the reference model.
3. **Run F3Loc on the short walks** (50, 35, 20, 15 frames), with the corrected model as an
   extra row, so the F3Loc against UnLoc comparison is fully my own. Needs: step 1.
4. **Run the UnLoc export notebook** (fp32, fp16, int8: memory and accuracy at all walk
   lengths), and check its int8 outputs the same way as F3Loc's.
5. **Test the cheap fix for small inputs:** rescale the 480×360 and 320×240 depths and re-score.
6. **Add the F3Loc shrinking notebook and its R0 to R8 results** to [`shrinking/`](shrinking/).

**Board runs, with Shams**

7. **Pi 5 and Jetson: memory first, then latency** (p50, p99, p99.9, max over at least 2,000
   frames) for F3Loc (fp32, fp16, fixed int8), then UnLoc. The kit has only been tested with
   stand-in models, so the first session is for getting it running on real hardware.
8. **Replace the desk estimates** in both fit-check folders with the measurements.

**Shrinking part two: retraining, inshaAllah**

9. **Fine-tune F3Loc mono at smaller inputs** (480×360, then 320×240), from the corrected model.
10. **Train small backbones** (ResNet-18 to layer 3, MobileNetV3-Large and -Small,
    EfficientNet-B0), distilled from the corrected F3Loc, each through the same steps: accuracy,
    then int8, then the board kit. This gives the accuracy-against-size curve down to
    microcontroller budgets.
11. **Make the floorplan lookup small** (fp16, int8, or computed from a vector floorplan) and
    measure the accuracy cost.

**Joint work and the anytime version, inshaAllah**

12. **Hand the small models and their sizes to Shams** for the ESP32-P4 and GAP9 ports, and use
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
- Is there GPU access beyond Colab for training?
