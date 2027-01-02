# F3Loc int8 that really runs in int8

Our [first int8 file](../int8-fix/) was small and accurate, but on a normal processor only 34 of its 54 convolutions ran in int8. The
other 20 were changed back to full precision, so it was slower than full precision.

**The change:** after a ReLU no value is negative. Those values now use the steps 0 to 255 instead of −127 to 127. ONNX Runtime
can then join each convolution and its ReLU into one int8 step, and all 54 run in int8.

## Result (1 January 2027, [full table](results/summary.md))

| Correct positions (%) | 100-photo walk | 50 | 35 | 20 | 15 | One photo |
|---|---|---|---|---|---|---|
| Full precision | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 | 47.8 |
| First int8 file | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 | 47.5 |
| **New int8 file** | **94.6** | **85.9** | **63.1** | **45.0** | **40.3** | **47.5** |

No difference here is larger than chance.

| Network only, 640×480 | Full precision | First int8 file | New int8 file |
|---|---|---|---|
| Time, Colab's processor (2.0 GHz, no int8 instructions) | 751 ms | 853 ms | **491 ms** |
| Time, newer processor (2.3 GHz, with int8 instructions) | 288 ms | 357 ms | **85 ms** |
| Memory while running, Colab | 181 MB | 162 MB | **98 MB** |

The second row used a copy with random numbers ([`../photo-size/`](../photo-size/)). The other rows used the real network.

## What to know

- **The accuracy was computed in float with int8 rounding,** as in the first int8 run. Real int8 on Colab's processor differs by
  0.08 m on average and 2.1 m at most. The likely reason is that processors without int8 instructions overflow. On a processor with them, a
  small stand-in network differed by only 0.0007 m.
- **Not checked on the Raspberry Pi 5 yet.** The board script compares the distances with the expected ones, so it will show this.
- **For the Pi 5 only.** The Jetson software (TensorRT) needs the steps −127 to 127, and the Jetson Nano has no int8 hardware.
- PadLoc was tested with the first int8 file.
- Board files: `Thesis/E9/deploy/f3loc_mono_v3` on Drive.
