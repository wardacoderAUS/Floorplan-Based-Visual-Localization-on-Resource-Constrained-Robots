# F3Loc with smaller photos, in full precision and int8: memory and time

F3Loc's network only (ResNet-50), without the matching step. Measured on a computer processor, **not on our boards**.

**The accuracy** was measured in [`F3Loc_Photo_Size_Colab.ipynb`](F3Loc_Photo_Size_Colab.ipynb) (Colab, 22 November 2026, with its outputs), without retraining:

| Photo size | 100-photo walks | One photo |
|---|---|---|
| 640×480 | 94.6% | 47.8% |
| 480×360 | 73.0% | 27.6% |
| 320×240 | 13.5% | 8.7% |
| 240×180 | 5.4% | 5.5% |

The same notebook also tested fp16 (94.6% and 47.7%).

## Memory while running (MB)

| Photo size | Computation | Full precision | First int8 file | New int8 file |
|---|---|---|---|---|
| 640×480 | 40.9 billion | 185 (123 + 61) | 151 (49 + 102) | **94 (48 + 47)** |
| 480×360 | 23.4 billion | 162 (121 + 41) | 108 (47 + 60) | **75 (46 + 28)** |
| 320×240 | 10.2 billion | 137 (120 + 17) | 79 (46 + 33) | **61 (45 + 16)** |
| 240×180 | 6.0 billion | 128 (120 + 8) | 73 (46 + 27) | **52 (44 + 8)** |

In brackets: the network at rest + the extra memory while it works on a photo. The totals can differ by 1 to 2 MB from the sum.

## Time per photo (ms)

| Photo size | Full precision | First int8 file | New int8 file |
|---|---|---|---|
| 640×480 | 288 | 357 | **85** |
| 480×360 | 155 | 199 | **52** |
| 320×240 | 69 | 85 | **23** |
| 240×180 | 43 | 52 | **15** |

## Why was our first int8 file slow, and what is the small change?

- The first file uses the int8 range −127 to 127 for every value. After a ReLU no value is negative, so half of the range is unused.
- ONNX Runtime can only join a convolution and its ReLU into one int8 step if the range starts at 0. It could not do that
  here, so **20 of the 54 convolutions run in full precision**, with conversions before and after.
- **The change:** values that are never negative use the range 0 to 255. Then all 54 convolutions run in int8. This also makes the
  rounding of those values finer.
- **The changed file keeps the accuracy:** see [`../int8-fast/`](../int8-fast/). The accuracy results of the first file stay valid too.
- The Jetson boards' software (TensorRT) needs the range −127 to 127, so the change is for the Raspberry Pi 5.
- UnLoc's int8 file uses the same setting. It was not checked here.

## How it was measured

- ONNX Runtime 1.29, Intel Xeon 2.3 GHz, 2 cores, 31 December 2026. The number of int8 convolutions is the same in version 1.32.
- Memory: middle value of three runs (`measure_memory.py`). Time: middle value of 25 photos, all versions in turn (`measure_time.py`).
- **The network had the right structure but random numbers,** because memory and time do not depend on the trained numbers. The int8
  files were made with the same steps as in [`../int8-fix/`](../int8-fix/).
- The values include what the program itself needs, so they are higher than our estimates (~148 MB and ~37 MB), which count
  only the network. The extra memory while the file is loaded is not included.
