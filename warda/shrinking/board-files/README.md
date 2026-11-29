# F3Loc: files for the board measurements

[`F3Loc_Board_Files_Colab.ipynb`](F3Loc_Board_Files_Colab.ipynb) (run 29 Nov 2026, outputs kept)
makes what the board kit needs: 32 `gibson_f` test images, the output each model must give on
them, and `board_manifest.json`. Saved on Drive in `MyDrive/Thesis/E9/deploy/f3loc_mono_v1/`.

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

**Warning sign for int8:** at 640×480, int8 never predicts a wall closer than 1.45 m, while
fp32 goes down to 0.29 m; at 320×240 it gives 0.00 m, which is impossible. So int8 seems to
shift and clip the depths. The accuracy runs (shrinking notebook, steps R7–R8) will show how
much it costs; if it is a lot, the next step is better calibration or keeping sensitive
layers in higher precision.

Memory and speed come from the boards (next: [`../board/`](../board/)).
