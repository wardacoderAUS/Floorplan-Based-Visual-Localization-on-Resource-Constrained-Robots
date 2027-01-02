# Fit check: do the models already fit on the Pi 5 and the Jetson?

Asked by Dr. Hassan on 24 Nov 2026: before shrinking, check **memory first, then speed**.

**Status: desk estimate (Pi 5 and Orin Nano 28 Nov 2026, Jetson Nano 25 Dec 2026), not yet measured on the boards.**

**Which Jetson:** the board we have now is the **Jetson Nano**, so we work on that one first. The
plan names the **Jetson Orin Nano**, which may come later, so its estimates stay here too. They
are very different boards: the Nano is roughly 10 to 60 times slower on F3Loc.

## Is shrinking needed on these boards?

This check shows where shrinking is worth the effort. If a model already fits and is fast enough on a board,
there is no reason to shrink it there.

## Answer

- **Memory:** both models fit on the Pi 5 and the Orin Nano (8 GB each). On the Jetson Nano (4 GB), F3Loc fits easily; UnLoc is tight in fp32 and should fit in fp16.
- **Speed:** only F3Loc on the Orin Nano is probably fast enough today. Shrinking is worth it for both models on the Pi 5 and the Jetson Nano, and for UnLoc on the Orin Nano.
- **int8 does not help on the Jetson Nano:** its GPU has no int8 hardware. fp16 is the smallest useful format there, and it costs F3Loc no accuracy (R@1m 47.7).

Since memory is mostly not the constraint on these boards, we went on to check the other two boards in the plan, the ESP32-P4 and GAP9 microcontrollers, where it is: see [`../microcontrollers/README.md`](../microcontrollers/README.md).

## The models

| | F3Loc (mono) | UnLoc |
|---|---|---|
| Parameters | 25.9 M | 305.6 M (304.4 M encoder + 1.2 M head) |
| Weights fp32 / int8 | 104 MB / 26 MB | 1.22 GB / ~0.3 GB |
| Compute per image (640×480) | 41 GMACs | 712 GMACs |
| Extra working memory | ~44 MB | ~0.5 GB |

- F3Loc: exact numbers, counted from the network's architecture (mono network, 640×480 input).
- UnLoc: measured from the authors' code (commit `3c7a301`) with random weights. UnLoc only uses the **encoder** of Depth Anything V2 Large. The depth head in the 1.34 GB file is loaded but never used. The image is resized to 686×518, which gives 1813 tokens.

## Step 1: Memory

| | Pi 5 (8 GB) | Jetson Nano (4 GB, shared by CPU and GPU) | Jetson Orin Nano (8 GB, shared by CPU and GPU) |
|---|---|---|---|
| F3Loc | fits (well under 0.5 GB) | fits | fits |
| UnLoc | fits (~2–2.5 GB in fp32) | fp32 tight (the system also needs part of the 4 GB); fp16 should fit (~0.9 GB) | fits |

The Jetson Nano column assumes the 4 GB version; a 2 GB version also exists (to confirm). Building
the UnLoc engine on the board can need more memory than running it.

Neither model fits in the boards' caches, even at int8 (Pi 5: 2 MB L3; Orin Nano CPU: 4 MB L3). Every frame has to read the weights from main memory.

## Step 2: Speed (estimates)

The plan sets no deadline yet. Two common ones: **33 ms** (30 frames a second) and **100 ms** (10 a second).

| Time per image | Pi 5 (CPU) | Jetson Nano (GPU, TensorRT) | Jetson Orin Nano (GPU, TensorRT) |
|---|---|---|---|
| F3Loc | ~0.9 s (fp32) | ~0.3–0.6 s (fp16) | ~10–30 ms (fp16) |
| F3Loc, int8 | ~0.2 s | no int8 hardware | ~5–20 ms |
| UnLoc | ~15–45 s (fp32) | ~6–10 s (fp16) | ~0.2–0.6 s (fp16) |
| UnLoc, int8 | ~4–15 s | no int8 hardware | ~0.1–0.3 s |

- **F3Loc on the Jetson Nano:** misses both deadlines. At 320×240 it would take ~70–145 ms, but
  that size needs fine-tuning first (R@1m 8.7 without it). A ResNet-18 backbone at 320×240
  (~15–30 ms) could reach 33 ms; it needs training.
- **UnLoc on the Jetson Nano:** seconds per image. It needs a much smaller backbone.
- **F3Loc on the Orin Nano:** probably meets 33 ms with fp16 already.
- **F3Loc on the Pi 5:** too slow even at int8. It needs int8 plus a smaller network or a smaller input (which needs fine-tuning).
- **UnLoc on the Orin Nano:** too slow even at int8.
- **UnLoc on the Pi 5:** seconds per image; int8 can't fix this. It needs a smaller backbone (e.g. ViT-S).

How the estimates were made:
- **Pi 5:** scaled from Arm's measurements on a Pi 5 (ExecuTorch, 224×224). ResNet-50 runs at 88 ms full precision and 21 ms int8; ViT-Base at 1101 ms and 378 ms. That gives about 47 / 199 GMAC/s for CNNs and 16 / 47 GMAC/s for transformers.
- **Jetson Nano:** NVIDIA measured ResNet-50 (224×224, fp16) at 36 frames a second, about 148 GMAC/s, or 63% of the board's 472 GFLOPS peak. The fast end for F3Loc (a ResNet-50) uses that rate, the slow end 30% of peak. UnLoc uses 30–50% of peak.
- **Jetson Orin Nano:** from NVIDIA's peak numbers (Super mode: 17 FP16 TFLOPS, 33 dense int8 TOPS), assuming 30–50% of peak is reached.

Only the network is counted. Matching and the filter are small on F3Loc (about 5 ms on Colab); UnLoc's post-processing adds about 0.5 s per walk.

## Next

1. **Measure F3Loc on both boards:** run [`../../int8-fix/F3Loc_int8_Fix_Colab.ipynb`](../../int8-fix/F3Loc_int8_Fix_Colab.ipynb) once in Colab (it makes the board files), then the board kit in [`../../board/`](../../board/) on each board (fp32, fp16, int8; no int8 on the Jetson Nano). The kit runs on the Jetson Nano (JetPack 4.6, TensorRT 8.2) and the Orin Nano.
2. **Export UnLoc to ONNX (fp32, fp16, int8)** with [`../../unloc-export/UnLoc_Export_Colab.ipynb`](../../unloc-export/UnLoc_Export_Colab.ipynb). It also measures memory and accuracy, and makes the files for the same board kit.
3. Agree the deadline with Dr. Hassan.

## Sources

- Arm, ResNet-50 int8 on Raspberry Pi 5: https://developer.arm.com/ai/models/hugging-face/Arm/resnet-50-int8-xnnpack-executorch/resnet-50-int8-pte
- Arm, ViT-Base int8 on Raspberry Pi 5: https://developer.arm.com/ai/models/hugging-face/Arm/vit-base-int8-xnnpack-executorch/vit-base-int8-pte
- NVIDIA, Jetson Orin Nano Super: https://developer.nvidia.com/blog/?p=93942
- NVIDIA, Jetson Nano specifications (472 GFLOPS, 4 GB, 25.6 GB/s): https://www.nvidia.com/en-gb/autonomous-machines/embedded-systems/jetson-nano/
- NVIDIA, Jetson Nano ResNet-50 at 36 FPS: https://developer.nvidia.com/blog/jetson-nano-ai-computing/
- NVIDIA forum, no int8 on the Jetson Nano: https://forums.developer.nvidia.com/t/is-int8-ptq-even-possible-on-jetson-nano/218184
- NVIDIA forum, latest software for the Jetson Nano: https://forums.developer.nvidia.com/t/installing-tensorrt-8-4/317617
- Raspberry Pi 5 caches: https://www.cnx-software.com/2023/09/28/raspberry-pi-5-sbc-broadcom-bcm2712-quad-core-cortex-a76-soc/
