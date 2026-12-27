# F3Loc: files for the board measurements

[`F3Loc_Board_Files_Colab.ipynb`](F3Loc_Board_Files_Colab.ipynb) (run 29 Nov 2026, outputs kept)
makes what the board kit needs: 32 `gibson_f` test images, the output each model must give on
them, and `board_manifest.json`. Saved on Drive in `MyDrive/Thesis/E9/deploy/f3loc_mono_v1/`.

## Check the answers before the speed

These files are the answer key for the boards. Before a board's speed counts, its outputs must match
them, so a wrong model or a wrong preprocessing step cannot give a number. Making them is also how the
broken int8 model was found.

## Result of the run

All 7 F3Loc models ran. Each gives one wall distance per 16-pixel strip of the image (40 at
640 wide, 30 at 480, 20 at 320, 15 at 240).

| Model | Depth range over the 32 images | Accuracy so far (R@1m, from the shrinking notebook) |
|---|---|---|
| 640×480 fp32, BatchNorm folded | 0.29–7.25 m | 47.8 (best) |
| 640×480 fp32, authors' exact maths | 0.26–7.29 m | 36.6 (= paper) |
| 480×360 fp32 | 0.22–7.52 m | 27.6 |
| 320×240 fp32 | 0.37–11.75 m | 8.7 |
| 240×180 fp32 | 0.40–9.68 m | 5.5 |
| **640×480 int8** | **1.45–9.27 m** | not measured yet |
| **320×240 int8** | **0.00–11.64 m** | not measured yet |

**int8 as exported is broken, not just less accurate.** Comparing the saved outputs with fp32
on the same 32 images (`expected_mono_*.npy` on Drive):

| Model | Distinct output values | Smallest output | Mean difference from fp32 (640×480, BatchNorm folded) | Correlation with it |
|---|---|---|---|---|
| 640×480 int8 | 31 of 1,280 | 1.45 m | 0.96 m | 0.52 |
| 320×240 int8 | 69 of 640 | 0.00 m (14 outputs) | not compared (different output size) | not compared |

- At 640×480 the outputs sit on a grid of about 0.1 m (one int8 step), but only 31 values on
  it are ever used, with gaps of up to about 0.5 m between them.
- No output is below 1.45 m, while about half of the fp32 outputs (49%) are. So every wall
  closer than 1.45 m is wrong by construction, and sub-metre localization is not possible with
  this model.
- Cause, since confirmed: the small last part of the network (attention, depth probabilities, depth
  output) was put in int8 too. The repair keeps it in float and gives R@1m 47.5. Use its new
  board files (`f3loc_mono_v2`): [`../int8-fix/`](../int8-fix/).

Memory and speed come from the boards (next: [`../board/`](../board/)).
