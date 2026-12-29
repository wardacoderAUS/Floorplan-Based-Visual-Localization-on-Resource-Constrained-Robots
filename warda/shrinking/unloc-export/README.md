# UnLoc exported to ONNX (fp32, fp16, int8)

UnLoc's network (Depth Anything V2 Large encoder + UnLoc's head) exported for the boards, the
same way as the F3Loc models, so the same board kit measures both.

## Getting UnLoc ready for the boards

UnLoc is the accurate but very large option (1.2 GB). The boards cannot run it from the authors' code.
This makes files they can run, and shows how much memory and accuracy each smaller format costs.

## Result so far

**Status: int8 done, fp16 still to test (Colab, 29 Dec 2026).** Details and error ranges: [`results/summary.md`](results/summary.md).

| Correct position | fp32 (1.2 GB) | int8 (315 MB) |
|---|---|---|
| After a 100-photo walk | 97.3% | 97.3% |
| After a 50-photo walk | 92.3% | 91.0% |
| After a 35-photo walk | 88.3% | 85.6% |
| After a 20-photo walk | 70.5% | 68.0% |
| After a 15-photo walk | 65.3% | 61.2% |
| From one photo | 64.7% | 58.0% |

- **The export is correct:** fp32 gives exactly the paper's success rates at all five walk lengths.
- **int8 loses more as the walk gets shorter.** On walks of 20 photos or more it loses 0 to 3 points, too few
  walks to be sure it is real. **On 15-photo walks it loses 4.1 ± 3.6 points** (18 walks lost, 7 gained), so the
  loss is real exactly where UnLoc is most useful. With UnLoc's final step the loss there is only 1.1 ± 3.4 points.
- **It clearly loses on single photos** (almost 7 points). F3Loc lost nothing measurable in either.
- **int8 UnLoc is still 315 MB**, over 10 times bigger than int8 F3Loc.
- **fp16 did not work at first.** Most likely, two sums inside the network are too big for fp16. This matters because the
  Jetson Nano needs fp16. A fix is in the notebook, not yet tested on a GPU.

**How to run:** open [`UnLoc_Export_Colab.ipynb`](UnLoc_Export_Colab.ipynb) in Colab, choose a
**T4 GPU**, then **Run all**. It reuses the zips and checkpoints from the E2 run, so nothing new
is downloaded. It takes several hours; if Colab disconnects, Run all again and it carries on.
[`UnLoc_fp16_Check_Colab.ipynb`](UnLoc_fp16_Check_Colab.ipynb) finds where fp16 fails and needs no GPU (about 35 minutes).

## What it does

1. **Export:** fp32 (the reference), fp16 (for the Jetson GPU), and int8. int8 is static,
   symmetric and per-channel, calibrated on training-scene images. The best of three ways to choose
   the ranges is kept, judged on other training images. UnLoc's small head stays in
   float, because that is what broke the first F3Loc int8 model.
2. **Check:** each model against UnLoc's own PyTorch network on 16 test images.
3. **Memory:** file size and peak RAM of each model in ONNX Runtime (Colab's CPU, as a
   stand-in for the Pi 5), plus the size of the floorplan lookup per test scene.
4. **Accuracy:** UnLoc's own `evaluate.py`, with the exported model in place of the PyTorch
   network, at all five walk lengths. It is compared with the paper and with our E2 run, walk
   by walk.
5. **Board files:** test images, expected outputs and `board_manifest.json`, for
   [`../board/`](../board/).

Speed is not measured in Colab (it is not one of our boards); the board kit does that.

## Output (Drive)

| Folder | Contents |
|---|---|
| `MyDrive/Thesis/E9/deploy/unloc_v1/` | `models/` (3 ONNX files), `golden/`, `board_manifest.json`, `export_info.json`: copy this to the boards |
| `MyDrive/Thesis/E9/results/unloc_v1/` | `summary.md` (memory + accuracy per precision), `memory.md`, `fp32/`, `fp16/`, `int8/` (tables and per-walk CSVs), logs |

## Notes

- **Only the encoder is exported.** UnLoc uses only the encoder of Depth Anything; the depth
  head in its checkpoint is never used.
- **BatchNorm:** UnLoc's evaluation runs the head's BatchNorm in training mode. For one image
  that equals InstanceNorm, so the export writes it that way and keeps the published maths.
- **One file for all boards:** the export uses ONNX opset 13 and only operations that the Jetson
  Nano's TensorRT 8.2 supports. So LayerNorm is written out in basic operations, and the encoder's
  position table is resized once at export. The notebook checks this for every file.
- **fp16:** LayerNorm is written so that large values do not overflow.
  The head's attention scales q and k before the dot product instead of after (same
  result), and its normalization divides by 64 before averaging, so the sums fit in fp16.
- **int8:** the attention matrix multiplications between activations stay in float, which is
  usual for transformers. The activation ranges are computed in chunks, because ONNX Runtime's
  own calibrator needs more memory than Colab has for this network.
- **int8 accuracy here is simulated:** on Colab's GPU it runs as "dequantize, then float". The
  boards run real int8 kernels; the golden check shows how far apart they are.

| File | Purpose |
|---|---|
| `UnLoc_Export_Colab.ipynb` | the whole run (embeds the module below) |
| `UnLoc_fp16_Check_Colab.ipynb` | looks inside the fp16 model for the step that fails |
| `unloc_deploy.py` | the deploy network, export, fp16, int8 calibration and quantization, memory measurement, and the hook that runs the ONNX model inside `evaluate.py` |
