# Repairing F3Loc's int8 model

The first int8 export was broken: about 30 different outputs, no wall closer than 1.45 m. It put
the whole network in int8, including the small last part (attention, probabilities, depth), which
needs finer numbers.

## Why int8 has to work

- **Size and speed.** int8 makes F3Loc 4 times smaller, and an estimated 4 times faster on the Pi 5.
- **The microcontrollers need it.** The ESP32-P4 and GAP9 can only run small int8 networks, so int8 has
  to work before a small network is trained for them.
- **The lesson carries over.** Knowing which part breaks tells us how to treat UnLoc and the small
  networks too.

## What we did

int8 stores each number in 8 bits instead of 32, so it can take only 256 values. It is like
measuring with a ruler that has only 256 marks.

1. **Found what breaks:** put one part at a time in int8 and measured the error in the distances.
2. **Repaired it:** all the convolutions in int8, the small last part in full precision. That adds
   about 0.3 MB to a 27 MB file.
3. **Chose the ruler's length:** too long and the marks are too far apart, too short and large values
   are cut off. We tried three ways on training images and kept the best.
4. **Measured the accuracy** on test images that were not used for any choice.
5. **Made new board files.**

## Result

**Status: done (Colab T4, 26 Dec 2026). The repair works.** All tables: [`results/summary.md`](results/summary.md).

| Corrected F3Loc, 640×480 | File | R@1m (%) | Walks within 1 m |
|---|---|---|---|
| Full precision | 104 MB | 47.8 | 35 of 37 |
| **int8, repaired** | **27 MB** | **47.5** (−0.3 ± 1.2) | **35 of 37** |
| int8, first export | 27 MB | 5.8 | 1 of 37 |

**Cause, confirmed part by part:** attention alone in int8 gives an average depth error of 0.86 m and
the depth step alone 0.27 m, against 0.03 m for the repaired model. At 320×240 int8 changes nothing
(8.8), but that size needs retraining first.

## How to run

Open `F3Loc_int8_Fix_Colab.ipynb` in Colab, choose a **T4 GPU**, then **Run all**. About 1 to 2
hours (estimate); if Colab disconnects, Run all again. It writes:

| Folder on Drive | Contents |
|---|---|
| `MyDrive/Thesis/E9/results/f3loc_int8_recal/` | `summary.md`: accuracy, and which part breaks in int8 |
| `MyDrive/Thesis/E9/deploy/f3loc_mono_v2/` | new board files (replaces `f3loc_mono_v1` for the boards) |

## Notes

- The version is chosen on training images; the test images are used only for the final accuracy.
- Accuracy is computed on the GPU in float with int8 rounding. The notebook also compares that with
  real int8 on Colab's processor, which was 0.09 m off on average. So the expected outputs for the
  boards come from the float computation (last cell).
- int8 is for the Raspberry Pi 5 and later the Orin Nano. The Jetson Nano has no int8 hardware and
  uses fp16.

| File | Purpose |
|---|---|
| `F3Loc_int8_Fix_Colab.ipynb` | the whole run |
| `results/summary.md` | the results |
| `int8lib.py` | splits the network into parts, chooses the ranges, makes the int8 file |
