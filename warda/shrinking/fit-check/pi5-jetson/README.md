# Fit check: do the models already fit on the Pi 5 and the Jetson Orin Nano?

Asked by Dr. Hassan on 24 Nov 2026: before shrinking, check **memory first, then speed**.

**Status: desk estimate (28 Nov 2026), not yet measured on the boards.**

## Answer

- **Memory:** both models fit on both boards (8 GB each). Memory is not a reason to shrink for these two boards.
- **Speed:** only F3Loc on the Jetson is probably fast enough today. Shrinking is worth it for both models on the Pi 5, and for UnLoc on the Jetson.

Since memory is not a constraint on these two boards, I went on to check the other two boards in the plan, the ESP32-P4 and GAP9 microcontrollers, where it is: see [`../microcontrollers/README.md`](../microcontrollers/README.md).

## The models

| | F3Loc (mono) | UnLoc |
|---|---|---|
| Parameters | 25.9 M | 305.6 M (304.4 M encoder + 1.2 M head) |
| Weights fp32 / int8 | 104 MB / 26 MB | 1.22 GB / ~0.3 GB |
| Compute per image (640×480) | 41 GMACs | 712 GMACs |
| Extra working memory | ~44 MB | ~0.5 GB |

- F3Loc: exact numbers from the architecture ([`../../profile/frontend_profile.md`](../../profile/frontend_profile.md)).
- UnLoc: measured from the authors' code (commit `3c7a301`) with random weights. UnLoc only uses the **encoder** of Depth Anything V2 Large. The depth head in the 1.34 GB file is loaded but never used. The image is resized to 686×518, which gives 1813 tokens.

## Step 1: Memory

| | Pi 5 (8 GB) | Jetson Orin Nano (8 GB, shared by CPU and GPU) |
|---|---|---|
| F3Loc | fits (well under 0.5 GB) | fits |
| UnLoc | fits (~2–2.5 GB in fp32) | fits |

Neither model fits in the boards' caches, even at int8 (Pi 5: 2 MB L3; Orin Nano CPU: 4 MB L3). Every frame has to read the weights from main memory.

## Step 2: Speed (estimates)

The plan sets no deadline yet. Two common ones: **33 ms** (30 frames a second) and **100 ms** (10 a second).

| Time per image | Pi 5 (CPU) | Jetson Orin Nano (GPU, TensorRT) |
|---|---|---|
| F3Loc, full precision | ~0.9 s | ~10–30 ms (fp16) |
| F3Loc, int8 | ~0.2 s | ~5–20 ms |
| UnLoc, full precision | ~15–45 s | ~0.2–0.6 s (fp16) |
| UnLoc, int8 | ~4–15 s | ~0.1–0.3 s |

- **F3Loc on the Jetson:** probably meets 33 ms with fp16 already.
- **F3Loc on the Pi 5:** too slow even at int8. It needs int8 plus a smaller network or a smaller input (which needs fine-tuning).
- **UnLoc on the Jetson:** too slow even at int8.
- **UnLoc on the Pi 5:** seconds per image; int8 can't fix this. It needs a smaller backbone (e.g. ViT-S).

How the estimates were made:
- **Pi 5:** scaled from Arm's measurements on a Pi 5 (ExecuTorch, 224×224). ResNet-50 runs at 88 ms full precision and 21 ms int8; ViT-Base at 1101 ms and 378 ms. That gives about 47 / 199 GMAC/s for CNNs and 16 / 47 GMAC/s for transformers.
- **Jetson:** from NVIDIA's peak numbers (Super mode: 17 FP16 TFLOPS, 33 dense int8 TOPS), assuming 30–50% of peak is reached.

Only the network is counted. Matching and the filter are small on F3Loc (about 5 ms on Colab); UnLoc's post-processing adds about 0.5 s per walk.

## Next

1. **Measure F3Loc on both boards:** run [`../../board-files/F3Loc_Board_Files_Colab.ipynb`](../../board-files/F3Loc_Board_Files_Colab.ipynb) once in Colab (it makes the test files), then the board kit in [`../../board/`](../../board/) on each board (fp32, fp16, int8).
2. **Export UnLoc to ONNX (fp32, fp16, int8)** with [`../../unloc-export/UnLoc_Export_Colab.ipynb`](../../unloc-export/UnLoc_Export_Colab.ipynb). It also measures memory and accuracy, and makes the files for the same board kit.
3. Agree the deadline with Dr. Hassan.

## Sources

- Arm, ResNet-50 int8 on Raspberry Pi 5: https://developer.arm.com/ai/models/hugging-face/Arm/resnet-50-int8-xnnpack-executorch/resnet-50-int8-pte
- Arm, ViT-Base int8 on Raspberry Pi 5: https://developer.arm.com/ai/models/hugging-face/Arm/vit-base-int8-xnnpack-executorch/vit-base-int8-pte
- NVIDIA, Jetson Orin Nano Super: https://developer.nvidia.com/blog/?p=93942
- Raspberry Pi 5 caches: https://www.cnx-software.com/2023/09/28/raspberry-pi-5-sbc-broadcom-bcm2712-quad-core-cortex-a76-soc/
