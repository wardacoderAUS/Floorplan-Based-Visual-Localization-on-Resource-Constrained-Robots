# Repairing F3Loc's int8 model

The first int8 export was broken: about 30 different outputs, no wall closer than 1.45 m. It put
the whole network in int8, including the small last part (attention, probabilities, depth), which
needs finer numbers. That is the most likely cause; the run shows it part by part.

**The repair:** int8 for all the convolutions, full precision for that last part. It adds about
0.2 MB to a 27 MB file.

**Status: ready, not run yet.** Tested end to end on a stand-in network with made-up images: the old
method failed in the same way there, and the repair brought the average depth error from 0.69 m
down to about 2 cm. The real numbers come from the Colab run.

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
  real int8 on Colab's processor.
- int8 is for the Raspberry Pi 5 and later the Orin Nano. The Jetson Nano has no int8 hardware and
  uses fp16.

| File | Purpose |
|---|---|
| `F3Loc_int8_Fix_Colab.ipynb` | the whole run |
| `int8lib.py` | splits the network into parts, chooses the ranges, makes the int8 file |
