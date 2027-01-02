# Fit check: the two microcontrollers (ESP32-P4 and GAP9)

On the Pi 5 and the Jetson, memory is not a constraint: both models fit in 8 GB (see
[`../pi5-jetson/README.md`](../pi5-jetson/README.md)). So we went on to the two microcontrollers in
the plan, where memory is the constraint. Same order as before: **memory first, then speed**.

**Status: desk estimate (29 Nov 2026), not measured on the boards.**

## How small do the models have to be?

This check shows how far the models have to shrink. Making numbers smaller gives 4 times at most, so these
boards need a small, newly trained network.

## Answer

- **Memory: neither model fits on either microcontroller, even at int8.** F3Loc needs about
  37 MB at int8 and UnLoc about 0.4 GB. The fast on-chip memory is 0.77 MB (ESP32-P4) and 1.5 MB
  (GAP9).
- **Quantization alone is not enough here.** It makes the models 4× smaller; after that they
  are still 25–50× (F3Loc) or 300–500× (UnLoc) too big for the fast memory.
- **What can fit:** a much smaller backbone (MobileNetV3-Small) at a smaller input
  (320×240), int8. That is about 0.3 MB of weights. It needs **retraining**: smaller inputs
  without retraining already collapsed accuracy (R@1m 8.7 at 320×240, 8.8 in int8).
- **int8 itself works:** it keeps F3Loc's accuracy (47.5 against 47.8, [`int8-fix/`](../../int8-fix/)).
  So size is the problem here, not accuracy.
- **Speed:** the full-size models would take seconds to minutes per image. The small backbones
  take roughly 10–150 ms.

## The boards

| | ESP32-P4 | GAP9 |
|---|---|---|
| Kind of memory (the thesis question) | on-chip SRAM, used as a cache when PSRAM is fitted, plus a small zero-wait TCM | software-managed scratchpad: the program moves data between levels with DMA |
| Fast memory | 768 KB SRAM + 8 KB TCM | L1 128 KB (1 cycle), L2 1.5 MB (10–100 cycles) |
| Larger, slower memory | 16 or 32 MB PSRAM in the package | 2 MB on-chip MRAM; optional external flash/RAM (>8 MB, 100–1000 cycles) |
| Compute | 2 RISC-V cores at up to 400 MHz, AI instruction extensions | 9-core RISC-V cluster + NE16 neural engine (int8/4/2), 150.8 GOPS peak |
| Plan's target | runs end to end within its SRAM budget (E10) | at least one network fits the **L2** budget (E9's criterion) |

## Step 1: Memory

Memory needed = weights + the activations alive at the same time (both int8), counted from
each network's architecture. The activation numbers
are for running each layer in one piece; GAP9's tiling tools (and careful code on the ESP32-P4)
can run a layer in slices, which lowers this part.

| Network | Input | Weights int8 | Activations int8 | Total | ESP32-P4 SRAM (0.77 MB) | ESP32-P4 PSRAM (32 MB) | GAP9 L2 (1.5 MB) |
|---|---|---|---|---|---|---|---|
| UnLoc (ViT-L) | 686×518 | ~305 MB | ~120 MB | ~0.4 GB | no | no | no |
| F3Loc (ResNet-50) | 640×480 | 26 MB | 11 MB | 37 MB | no | no | no |
| F3Loc (ResNet-50) | 320×240 | 26 MB | 2.8 MB | 29 MB | no | barely, nothing else | no |
| ResNet-18 to layer3 | 320×240 | 3.1 MB | 2.2 MB | 5.3 MB | no | yes | no |
| EfficientNet-B0 | 320×240 | 1.0 MB | 2.3 MB | 3.3 MB | no | yes | no (yes with tiling) |
| MobileNetV2 | 320×240 | 0.7 MB | 2.3 MB | 3.0 MB | no | yes | no (yes with tiling) |
| MobileNetV3-Large | 320×240 | 1.0 MB | 1.5 MB | 2.5 MB | no | yes | no (yes with tiling) |
| MobileNetV3-Small | 640×480 | 0.3 MB | 2.2 MB | 2.5 MB | no | yes | no (yes with tiling) |
| **MobileNetV3-Small** | **320×240** | **0.3 MB** | **0.5 MB** | **0.8 MB** | just over | yes | **yes** |
| MobileNetV3-Small, half width | 320×240 | 0.15 MB | 0.4 MB | 0.5 MB | yes | yes | yes |

- "yes" means that the network fits **on its own**. The matching step (PadLoc, about 0.55 MB) and the program code
  (0.64 MB in MiND-SLAM) need the same memory. With MobileNetV3-Small that is about 2.0 MB, more than the 1.5 MB.
- The final part in full precision is not counted; it adds about 0.2 MB in F3Loc.
- Only UnLoc and F3Loc have trained weights today. Every other row needs training (E9 part 2).
- UnLoc's activation figure is an estimate: one quarter of the measured fp32 working memory
  (~0.5 GB).
- **The floorplan lookup also needs memory.** The matching step uses a precomputed table of
  wall distances (`desdf`: every 10 cm × every 10°, float32), plus a probability volume of the
  same size for the filter. That is 0.7 to 4.1 MB for each of the nine test scenes, plus the filter, also too big for on-chip memory. The
  UnLoc notebook prints the exact size per test scene (`memory.md`). On a microcontroller this
  table would go in PSRAM or flash, or be stored smaller (int8 or fp16), or be computed from the
  floorplan itself, which the plan says is only kilobytes.

## Step 2: Speed (estimates)

Effective int8 speed, scaled from published measurements:

- **ESP32-P4:** MobileNetV2 runs in 177 ms on one core and 122 ms on two (Espressif's ESP-DL
  example). Assuming the usual 224×224 input (~0.3 GMACs), that is **~2.5 GMAC/s**.
- **GAP9:** a 336 M-MAC network runs in 42.1 ms (20.8 MAC/cycle at 370 MHz). That is
  **~8 GMAC/s**.

| Network | Input | GMACs | ESP32-P4 | GAP9 |
|---|---|---|---|---|
| UnLoc | 686×518 | 712 | ~5 min | ~1.5 min |
| F3Loc | 640×480 | 40.9 | ~16 s | ~5 s |
| F3Loc | 320×240 | 10.2 | ~4 s | ~1.3 s |
| ResNet-18 to layer3 | 320×240 | 2.25 | ~0.9 s | ~0.3 s |
| EfficientNet-B0 | 320×240 | 0.43 | ~0.17 s | ~54 ms |
| MobileNetV2 | 320×240 | 0.37 | ~0.15 s | ~46 ms |
| MobileNetV3-Large | 320×240 | 0.29 | ~0.12 s | ~36 ms |
| MobileNetV3-Small | 640×480 | 0.34 | ~0.14 s | ~42 ms |
| MobileNetV3-Small | 320×240 | 0.08 | ~32 ms | ~10 ms |
| MobileNetV3-Small, half width | 320×240 | 0.04 | ~16 ms | ~5 ms |

- The full-size rows are hypothetical: those models don't fit in memory. Reading the weights piece by
  piece from flash is not counted here; even then, these times would be the minimum.
- These are optimistic. Thin layers like MobileNet's usually reach fewer MACs per cycle than
  the benchmark networks, and data moving to and from slower memory adds time. That is exactly
  what the thesis measures.

## What this means

1. On these two boards, memory decides first: no current model fits, and quantization only
   gives 4×.
2. The way forward is E9 part 2: train a small backbone (MobileNetV3-Small, or
   MobileNetV3-Large with tiling) at a smaller input, int8. Distilling from UnLoc (or F3Loc) is
   one way to do this.
3. The floorplan lookup also has to be made small for these boards.
4. These sizes are what the ports to these boards need (E10, E11).

## Sources

- Espressif, ESP32-P4 (768 KB SRAM, 8 KB TCM): https://www.espressif.com/en/products/socs/esp32-p4
- Espressif, ESP32-P4 datasheet (400 MHz dual core, 16/32 MB PSRAM): https://documentation.espressif.com/esp32-p4_datasheet_en.html
- Espressif, ESP-DL MobileNetV2 example on ESP32-P4: https://components.espressif.com/components/espressif/esp-dl/versions/3.3.15/examples/mobilenetv2_cls
- GreenWaves, GAP9 memory hierarchy (SMARTHEP 2024 talk): https://indico.cern.ch/event/1405026/contributions/6015113/attachments/2935095/5155030/greenwaves_smarthep2024.pdf
- GreenWaves, GAP8 vs GAP9 (150.8 GOPS, L1/L2/MRAM): https://greenwaves-technologies.com/?p=4526
- GAP9 benchmark, 336 M MACs in 42.1 ms: https://arxiv.org/html/2603.08725v1
