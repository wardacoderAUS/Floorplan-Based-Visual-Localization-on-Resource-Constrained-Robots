# Literature review and novelty check

**Warda Ul Hasan, American University of Sharjah. Last update: 1 January 2027.**

> ### The contribution
>
> **Until now, a robot that finds its position on a floorplan has needed either a powerful computer or extra distance sensors.
> This work aims to do it with one ordinary camera on a small board, by designing the best trade-off between accuracy, memory and
> latency for each board.**

| | Powerful computer | Small board |
|---|---|---|
| **Extra distance sensors or a depth camera** | done before | done before |
| **One ordinary camera** | done before | **this work** |

**The trade-off design:** every choice below changes accuracy, memory or latency, so the best combination is different for each board.

| Design choice | What is gained | What it can cost |
|---|---|---|
| **Smaller network** | less memory, lower latency | accuracy |
| **int8 instead of full precision** | 4 times smaller file, lower latency if the board supports it | accuracy, if the wrong parts are converted |
| **Smaller photos** | less computation and memory | accuracy, unless the network is trained for it |
| **PadLoc, with 10 cm or 20 cm squares** | accuracy on short walks | memory with 10 cm, some accuracy with 20 cm |
| **Number of photos** | accuracy | time until the position is known |

| Shown so far | In plain words |
|---|---|
| The network can be made 4 times smaller | and the robot finds its position just as often |
| A test setting was hiding part of the accuracy of a well-known method | with the right setting, it is correct from one photo in 47 of 100 cases instead of 37 |
| The robot needs fewer photos with a better matching step | about 35 instead of 50, for the same accuracy |
| **Still to do** | make it small enough for the smallest boards, and run it on the real boards |

This page answers three questions: is our work new, how is it different from every close paper, and how strong is each contribution?
It brings together **five rounds of searching**. The latest and largest was done by hand (see [part 5](#5-how-the-search-was-done)).

1. [Novelty: is our work new?](#1-novelty-is-our-work-new)
2. [How strong is each contribution?](#2-how-strong-is-each-contribution)
3. [What the papers found, and how we differ](#3-what-the-papers-found-and-how-we-differ)
4. [What we learned from the literature](#4-what-we-learned-from-the-literature)
5. [How the search was done](#5-how-the-search-was-done)
6. [Risks and what is still open](#6-risks-and-what-is-still-open)

## 1. Novelty: is our work new?

*The same contribution, stated precisely for readers who know the field:*

> **Yes, as far as we found.** No published work does all three of these together:
>
> 1. predicts wall distances from **one camera image**,
> 2. matches them with a **plain floorplan**,
> 3. makes the method **small enough for small boards** and measures what that costs in accuracy, memory and speed.

**Parts 1 and 2 are not new.** F3Loc, UnLoc and others already do them. **Part 3 is our contribution.** The papers that do run on small boards
measure the distances with a sensor, or detect objects.

### Who has which part?

| Work | One ordinary camera | Plain floorplan | Network predicts wall distances | Network made smaller | Runs on |
|---|---|---|---|---|---|
| F3Loc [1], UnLoc [2] | ✅ | ✅ | ✅ | ❌ | desktop |
| PadLoc [35] | ✅ | ✅ | ✅ (from F3Loc or UnLoc) | ❌ | laptop; its matching also on a phone |
| FreeLoc [6] | ✅ | ✅ | ✅ | ❌ | desktop (RTX 4090) |
| SemRayLoc [5], Ye et al. [11], AIRLoc [47] | ✅ | needs doors and windows marked | ✅ | ❌ | server; not stated; desktop |
| CF²Loc [7] | ✅ | ✅ | ❌ finds the position directly | ❌ | desktop (RTX 5880) |
| Lopes et al. [33] | ✅ | ✅ | ✅ from a full depth image | ❌ | not stated |
| Boniardi et al. [44] | ✅ | ✅ simplified first | ❌ predicts room edges | ❌ | computer with a GeForce 980M |
| Goswami et al. [37] | ❌ stereo depth camera | ✅ walls and doors | ❌ the camera measures them | ❌ | **Jetson Orin Nano** |
| Zimmerman et al. 2023 [32] | ✅ | ❌ objects must be added | ❌ detects objects | ❌ | Jetson Xavier AGX + Intel NUC |
| Zimmerman et al. 2024 [13] | ❌ distance sensors + camera | ❌ objects must be added | ❌ detects objects | ✅ int8 | **GAP9** |
| Müller et al. [12] | ❌ distance sensors | map of walls | ❌ no network | map and filter only | **GAP9** |
| **This work** | ✅ | ✅ | ✅ | ✅ **int8, fp16; smaller networks planned** | **Pi 5, Jetson Nano, ESP32-P4, GAP9 (estimates now, measurements planned)** |

**No row above ours has a ✅ in all four columns.**

### The two closest papers

- **Goswami et al. 2024 [37] are the closest in hardware.** They guide a blind person on an architectural floorplan in real time. The
  wearable version runs on a Jetson Orin Nano, localizes within 0.5 to 1.5 m, and succeeds in over 95% of their tests. *The difference:* a
  stereo depth camera (ZED2) measures the distances. Nothing is compressed, and no memory is reported.
- **Lopes et al. 2024 [33] are the closest in method.** One camera, a depth network, a plain floorplan and a particle filter. *The difference:* a
  large ready-made network, no hardware named, no speed, no memory, no compression. They write that the robot needs "enough processing power".

### What we do not claim

- Localizing with a camera and a floorplan. Others did this before us.
- Running floorplan localization on a small board. It already runs on a GAP9 [12, 13] and a Jetson Orin Nano [37], with other sensors.
- int8, knowledge distillation, or PadLoc. They are published methods that we apply.
- Reproducing F3Loc and UnLoc. That is our groundwork.

## 2. How strong is each contribution?

| | Contribution | Status | Strength | Why |
|---|---|---|---|---|
| 1 | **First measurements of compressing floorplan localization networks:** fp16, int8 and smaller photos, for F3Loc and UnLoc, on walks of 15 to 100 photos | ✅ done on a computer | **Strong** | none of the close papers compresses its wall-distance network. We measure the effect on *finding the position*, not only on depth |
| 2 | **Why int8 fails, and the repair:** attention and distances have to stay in full precision (5.8 → 47.5% from one photo), at 27 MB instead of 104 | ✅ done on a computer | **Medium to strong** | mixed precision is a known technique. The cause and the repair for this kind of network are new |
| 3 | **F3Loc's test setting** (BatchNorm) hides about 10 points: 36.6 → 47.0% from one photo | ✅ done, with the authors' own scripts | **Strong evidence, narrow topic** | no paper we found mentions it. It changes the number that others compare with (see below) |
| 4 | **PadLoc with an int8 network and with 20 cm squares:** 40.3 → 59.3% and 53.7% on 15-photo walks | ✅ done on a computer | **Small** | PadLoc is published. New is that it also works with int8 and with less memory |
| 5 | **Memory and speed check on four boards,** including the matching step and the floorplan | ✅ estimates | **Medium now** | nobody compares these boards for this task, but the numbers are not measured yet |
| 6 | **A small network taught by UnLoc,** for the microcontrollers | planned | **Could be the strongest** | we found no small network for this task. Its accuracy is still unknown |
| 7 | **The whole method measured on the four boards** | planned | **Could be the strongest** | this completes part 3 of our claim |
| 8 | **A rough position first, then a better one** (anytime) | planned | **Medium** | the idea is known in other areas [22–24], not with a deadline for floorplan localization |

**How they fit together: the trade-off design.** Contributions 1 to 5 show what each choice gains and costs in accuracy, memory and latency. Contributions 6 to 8 use
this to choose the best combination for each board. Zimmerman et al. [13] report all three on the GAP9, but with distance sensors. We found nobody
who does this for wall distances from one camera image on small boards.

**Overall:** the contribution is clear and nobody else has it, but **it is not complete yet.** Until now everything is measured on a computer. It
becomes strong when the method really runs on the boards, especially on a microcontroller.

### Why contribution 3 matters for other papers

FreeLoc [6] (October 2026) trained F3Loc again and compared with it on the same Gibson test set.

| Correct within 1 m, from one photo | Gibson(f) |
|---|---|
| F3Loc as released (our reproduction) | 36.6% |
| F3Loc as reported by FreeLoc | 37.9% |
| FreeLoc | 44.6% |
| **F3Loc with the corrected setting (ours)** | **47.0%** (47.8% with recomputed averages) |

So corrected F3Loc comes out **above the newer method** in this test. *Be careful:* FreeLoc trained its own version of F3Loc, so this is not an exact
comparison, and we do not know which setting they used. On 100-photo walks FreeLoc is better: 100% against our 94.6%.

## 3. What the papers found, and how we differ

### 3.1 One camera and a floorplan, on desktop computers

| Paper | What they found | How we differ |
|---|---|---|
| **F3Loc** [1], CVPR 2024 | a network predicts 40 wall distances. Matching and a filter combine the photos of a walk: 89.2% on 100-photo walks with one network (our reproduction gives the same) | we use it as our base, correct its test setting, and make it smaller |
| **UnLoc** [2], ICLR 2026 | a much larger network that also says how uncertain it is. Much better on short walks: 65.3% at 15 photos without its final step | we use it as the teacher only, because it has 12 times more numbers than F3Loc |
| **PadLoc** [35], WACV 2027 | a better matching step without training. With F3Loc's own distances, 15-photo walks rise from 29.1 to 49.6% | they use full precision. We test it with int8 and with 20 cm squares |
| **FreeLoc** [6], CoRL 2026 | needs no distance table; about 15 photos per second on an RTX 4090. Building F3Loc's table took 1.48 hours for one home. Its accuracy stays high when the robot's motion is noisy | they save preparation time and storage on a desktop. We reduce the network for small boards |
| **SemRayLoc** [5], ICCV 2025 | adding doors and windows more than doubles F3Loc's accuracy on two datasets | needs them marked in the floorplan; no compression |
| **Ye et al.** [11], CVPR 2026 | predicts distances and doors/windows together: 71.4% against 57.5% for SemRayLoc (Structured3D, 1 m and 30°) | needs marked floorplans; no speed or memory reported |
| **AIRLoc** [47], RA-L 2026 | compares areas instead of single distances, and weighs three kinds of evidence. Tested in a real building with data recorded by a robot | adds networks, so it is larger; computed on a GTX Titan X |
| **CF²Loc** [7], 2026 | finds the position directly, without comparing distances. Over 73% within 1 m, against 58.8% for SemRayLoc, in almost a quarter of the time | desktop; no compression |
| **SLoFT** [51], ICRA 2026 | one network for many kinds of floorplans, 13.3 photos per second on an A100 | 200 million parameters and 2.04 GB of memory: the opposite direction to ours |
| **Lopes et al.** [33], 2024 | the free space around the robot, from a depth network, is enough to find the position in 4 real apartments. A depth camera is still better | no board, memory or compression |
| **Boniardi et al.** [44], IROS 2019 | room edges from one image, 39 ms for the network | must start within 10 cm of the true position |
| **FloorVLoc** [53], 2020 | joins a map built from one camera with the floorplan; 0.06 m average error over 80 m | starts from a known position; no wall-distance network |
| **PALMS+** [45], 2025 | phone images and a large depth network, in three real buildings | about 24 s for one position on an Apple M2, without the network |
| **SceneAligner** [48], 2026 | aligns photo collections with floorplans of large public buildings | builds the scene in 3D first |
| **Tang et al.** [49], 2025 | 360° photo and floorplan: 89.8% within 1 m (Structured3D) | needs a 360° camera |
| **Reading the Room** [52], 2026 | aligns a camera map with the floorplan of a building under construction; median error under 2 m with one known point | builds a map of the walk first |

Also in this group, from earlier rounds: LASER [3], LaLaLoc [4], DisCo-FLoc [8], GALoc [9] and Z-FLoc [10]. None compresses its network or names a small board. Winterhalter et al. [34] used tablets with a depth camera in 2015.

### 3.2 Floorplans on robots and small boards, with other sensors

| Paper | What they found | How we differ |
|---|---|---|
| **Goswami et al.** [37], RA-L 2024 | guiding the person towards doors and corners helps to find the position sooner. Over 95% success in office corridors, on a Jetson Orin | a stereo depth camera measures the distances |
| **Zimmerman et al.** [13], 2024 | distance sensors alone succeed in 10% of cases; with objects seen by the camera, 90%. Everything fits in 1.41 of the GAP9's 1.5 MB. Its int8 detector loses up to 7.2% | the camera only detects objects, drawn into the map by hand. In our work the camera gives the walls |
| **Müller et al.** [12], DATE 2023 | 0.15 m accuracy and over 95% success in a 31.2 m² map, in 0.2 to 30 ms. Storing the map in 8 bits keeps the success rate | two small distance sensors, no camera, and a small area |
| **Zimmerman et al.** [32], IROS 2023 | objects from one camera: 100% success in 10 recordings over nine months | objects must be mapped first; Jetson Xavier AGX and Intel NUC |
| **Zimmerman et al.** [39], RA-L 2023 | objects and room types help when the building changes; 0.23 m accuracy | LiDAR and four cameras; Intel NUC |
| **FloNa** [38], AAAI 2025 | a robot drives to a goal with a camera and a floorplan, 1.88 decisions per second on a Jetson AGX Orin. **With F3Loc's positions its results fall strongly.** The authors suppose the reason is the camera height: 0.85 m, and 1.70 m in F3Loc's training | navigation; in the real test a LiDAR gave the position |
| **FP-AIM** [46], RA-L 2027 | four distance beams are enough to find a small drone in a floorplan in 85.19% of simulated runs | no camera; computed on a server with an RTX 4090 |

### 3.3 What already runs on the GAP9 and other microcontrollers

| Paper | What they found | Why it helps us |
|---|---|---|
| **MiND-SLAM** [26], 2026 | maps a room with a small network at 1.9 images per second and 56 mW | its code needs 0.64 MB, and 2.7 MB of other data is in slower memory. So slower memory is usable |
| **NanoSLAM** [29], 2024 | mapping with distance sensors, 4.5 cm error, under 500 kB of memory | a complete system fits when it is designed for the chip |
| **TinyissimoYOLO** [40], 2024 | object detection in int8 in 2.12 ms; a larger input image is more accurate, but needs more computation and memory | small photos are a real trade-off for others too |
| **Racing gates** [42], 2026 | a 6-million-parameter network in int8 on the GAP9, without loss, 33 images per second | int8 can work well on this chip |
| **Tiny-DroNeRF** [41], 2026 | 96% less memory for 3D scenes, with a 5.7 dB loss | redesigning saves far more than int8 alone |
| **GAP9Shield** [43], 2024 | camera board with the GAP9 for small drones, under 100 mW for its tasks | possible hardware for us |
| **µPyD-Net** [14] | depth from 48×48 images with about 0.1 million parameters | depth networks can be this small |
| **GoDepthV2** [54], December 2026 | a small depth network taught by Depth Anything V2 Small, in 0.4 to 0.9 s on an ESP32-S3 | UnLoc is built on the larger version of this teacher. It gives relative depth only, not metres |

Also from earlier rounds: LEVIO [27] and TinyDEVO [28] track only the motion of a drone, and a small drone that flies through gates with one camera and no map [15].

**None of these finds a position on a floorplan from a camera.**

### 3.4 Making networks smaller

| Paper | What they found | How we differ |
|---|---|---|
| **MCUNetV2** [20] | processing an image in patches cuts the peak memory 4 to 8 times | image classification. We may use this idea |
| **ZipDepth** [30], 2026 | a 6.1-million-parameter depth network taught by Depth Anything V2 Large | judged on depth, not on position. It shows that such a teacher works |
| **QSCA, QuartDepth, SPA-Q** [16–18] | 4-bit depth networks | judged on depth; no localization, no microcontroller |
| **DIAPASON** [36], 2026 | 2, 4 and 8-bit networks on the GAP9 | no localization. It shows that 4 bits is possible there |
| **TinyML Hits the Memory Wall** [19], 2026 | compares ten very small devices, including the GAP9 | image classification only. We ask the same question, memory or computation, for a complete localization method. [21] does this for phone chips |
| **Prediction-time BatchNorm** [25], 2020 | using BatchNorm with the test data's own averages is a known technique | nobody reports that F3Loc's published numbers use it |
| **Suwannaphong et al.** [31], 2025 | int8 and distillation for indoor localization on microcontrollers | radio signals, no camera |

### 3.5 Other indoor localization on small boards

- **ESP32: all six papers we found use Wi-Fi or Bluetooth** [55–60]. Their accuracy is about 1 to 3 m, or the correct room. They need transmitters or
  receivers in the building. We need only a camera and the floorplan.
- **Raspberry Pi and Jetson Nano:** Roaming Spirit [63] and Attamimi et al. [62] build their own map with a depth camera. The second reports that the
  Jetson Nano had difficulty when it ran for a long time or had other tasks. Anyplace 4.0 [61] mainly uses radio signals. The floor-marking robot [64] draws on floors.
- **Without a camera, or outdoors:** NeuMAP [50] (motion sensors), radar in smoke [65], street maps [66] and satellite images [67].

## 4. What we learned from the literature

| Lesson | From | What we do with it |
|---|---|---|
| **The GAP9 may be less tight than we estimated.** One complete system used about 0.33 MB for code and fixed data, and gave its network only 0.3 MB of fast memory. That was just 3 ms slower than with 1 MB | Zimmerman et al. [13] | check our budget again, which uses 0.64 MB for code |
| **Camera height can break F3Loc** | FloNa [38] | test with our robot's real camera height |
| **The distance table is a problem for others too** | FreeLoc [6], CF²Loc [7], PadLoc [35] | supports our choice of PadLoc, which needs no table |
| **A real robot's motion is not exact** | FreeLoc [6] tests this; F3Loc and our tests use the exact motion | add noise to the motion in a later test |
| **Doors and windows help a lot** | SemRayLoc [5], Ye et al. [11] | possible later step; needs them marked in the floorplan |
| **Real buildings are much harder than simulated homes** | FreeLoc [6]: at most 1.7% from one photo in a 130 × 130 m building; UnLoc [2] | test in a real building at AUS, with our own photos |

## 5. How the search was done

Five rounds, the newest first. Together they cover papers from 2015 to early 2027.

### Round 5: by hand, 1 January 2027 (the latest)

**Warda Ul Hasan searched for and selected these papers manually, by hand.**

| What was searched | The question | New papers |
|---|---|---|
| "floorplan localization" on **Jetson**, on **Raspberry Pi 5**, on **ESP32** and on **GAP9** | has anyone done this on our boards? | 22 |
| **papers that cite F3Loc** (Google Scholar), with the words *embedded, Jetson, microcontroller, quantization, lightweight*, and Lopes et al. from the AUS Library | has anyone made F3Loc smaller? | 12 |
| **papers that cite UnLoc** | has anyone made UnLoc smaller? | 4 |
| | **Total** | **38 different papers** |

Three more close papers came from the reference lists: Boniardi et al. [44], PALMS+ [45] and FloorVLoc [53].

**For each paper we checked:** which sensor, which map, does a network predict wall distances, was it made smaller, which hardware, and is memory
reported? Lopes et al., Goswami et al. and MiND-SLAM were read in full. For the others: abstract, method overview, results, hardware and conclusion.

**Result:** nobody has our combination, but the claim had to become more precise, because of Goswami et al. and Lopes et al.

### Earlier rounds

| Round | Date | What was searched | What it changed |
|---|---|---|---|
| 4 | 29 December 2026 | wider online search, with older robotics papers | found PadLoc, Lopes et al. and Zimmerman et al. 2023 |
| 3 | 29 December 2026 | newest papers on the GAP9 and on small depth networks | found MiND-SLAM and ZipDepth |
| 2 | 25 December 2026 | first full online search, 2015 to 2026 | the first list of close work and the first novelty statement |
| 1 | 29 October 2026 | our topic against the four papers in the thesis plan | starting point |

On 26 December 2026, F3Loc's GitHub issues were also searched by hand. None mentions the BatchNorm setting.

## 6. Risks and what is still open

| Risk | What we do |
|---|---|
| **The boards are not measured yet.** This is the weakest point of our claim | run F3Loc with PadLoc on the Pi 5 and Jetson Nano first. This needs no training |
| The small network may not be accurate enough | try several networks and photo sizes, with and without a teacher |
| Someone may publish the same soon. Many of these papers are from 2026 | repeat this search before each milestone and before submission |
| All our results are from simulated homes | test in a real building at AUS |
| The int8 accuracy was calculated with int8 rounding, not with real int8 | check it on the boards |
| The BatchNorm result could depend on library versions | checked: the versions are recorded, and the released setting still gives 36.6% |

## References

1. C. Chen, R. Wang, C. Vogel, M. Pollefeys. F3Loc: Fusion and Filtering for Floorplan Localization. CVPR 2024. https://arxiv.org/abs/2403.03370
2. M. Wüest, F. Engelmann, O. Miksik, M. Pollefeys, D. Barath. UnLoc: Leveraging Depth Uncertainties for Floorplan Localization. ICLR 2026. https://arxiv.org/abs/2509.11301
3. Z. Min et al. LASER: LAtent SpacE Rendering for 2D Visual Localization. CVPR 2022. https://openaccess.thecvf.com/content/CVPR2022/html/Min_LASER_LAtent_SpacE_Rendering_for_2D_Visual_Localization_CVPR_2022_paper.html
4. H. Howard-Jenkins, J.-R. Ruiz-Sarmiento, V. A. Prisacariu. LaLaLoc: Latent Layout Localisation in Dynamic, Unvisited Environments. ICCV 2021. https://arxiv.org/abs/2104.09169
5. Y. Grader, H. Averbuch-Elor. Supercharging Floorplan Localization with Semantic Rays. ICCV 2025. https://arxiv.org/abs/2507.09291
6. H. Peng et al. FreeLoc: Online Floorplan Localization via Diffusion-Aided Pose Refinement. arXiv 2610.05011, 2026.
7. S. Meng et al. From Uncertainty to Determinism: Coarse-to-Fine Visual Floorplan Localization without Ray Matching. arXiv 2607.26817, 2026.
8. P. Zhong et al. DisCo-FLoc: Semantic-Free Floorplan Localization via SE(2)-Aware Contrastive Disambiguation. arXiv 2601.01822, 2026.
9. J. Han et al. GALoc: Gravity Aligned Wireframes for Depth-Free Monocular Floorplan Localization. arXiv 2609.08385, 2026.
10. A. Umemura, T. Kuwahara, M. Pollefeys, D. Barath. Z-FLoc: Zero-Shot Floorplan Localization via Geometric Primitives. arXiv 2606.04788, 2026.
11. K. Ye, M. Chen, X. Zhang, X. Yang. Fusion of Depth and Semantics for Probabilistic Floorplan Localization. CVPR 2026.
12. H. Müller, N. Zimmerman, T. Polonelli, M. Magno, J. Behley, C. Stachniss, L. Benini. Fully On-board Low-Power Localization with Multizone Time-of-Flight Sensors on Nano-UAVs. arXiv 2212.00710.
13. N. Zimmerman, H. Müller, M. Magno, L. Benini. Fully Onboard Low-Power Localization with Semantic Sensor Fusion on a Nano-UAV using Floor Plans. arXiv 2310.12536, 2024.
14. D. Nadalini, M. Rusci, E. Cereda, L. Benini, F. Conti, D. Palossi. Multi-modal On-Device Learning for Monocular Depth Estimation on Ultra-low-power MCUs. arXiv 2512.00086.
15. L. Scarciglia, A. Paolillo, D. Palossi. A Map-free Deep Learning-based Framework for Gate-to-Gate Monocular Visual Navigation aboard Miniaturized Aerial Vehicles. ICRA 2025. https://arxiv.org/abs/2503.05251
16. J. Yang, J. Choi, M. Zinke, S.-J. Kang. QSCA: Quantization with Self-Compensating Auxiliary for Monocular Depth Estimation. NeurIPS 2025.
17. X. Shen et al. QuartDepth: Post-Training Quantization for Real-Time Depth Estimation on the Edge. arXiv 2503.16709, 2025.
18. J. Choi et al. SPA-Q: Structure-Preserving Adaptive Post-Training Quantization for Monocular Depth Estimation. arXiv 2611.04491, 2026.
19. P. Bonazzi et al. TinyML Hits the Memory Wall: A Benchmark of Ten Sub-Watt Edge Devices. arXiv 2611.03392, 2026.
20. J. Lin, W.-M. Chen, H. Cai, C. Gan, S. Han. MCUNetV2: Memory-Efficient Patch-based Inference for Tiny Deep Learning. NeurIPS 2021. https://arxiv.org/abs/2110.15352
21. S. Wang, A. Pathania, T. Mitra. Neural Network Inference on Mobile SoCs. arXiv 1908.11450, 2019.
22. C. Kwok, D. Fox, M. Meilă. Adaptive Real-time Particle Filters for Robot Localization. ICRA 2003.
23. A. Soyyigit, S. Yao, H. Yun. Anytime-Lidar: Deadline-aware 3D Object Detection. RTCSA 2022.
24. H. Teper et al. Anytime ROS 2: Timely Task Completion in Non-Preemptive Robotic Systems. RTAS 2026.
25. Z. Nado et al. Evaluating Prediction-Time Batch Normalization for Robustness under Covariate Shift. arXiv 2006.10963, 2020.
26. L. Crupi, L. Lamberti, A. Giusti, D. Palossi. MiND-SLAM: A Microcontroller-deployable Neural Dense SLAM. arXiv 2612.30703, 2026.
27. J. Kühne, C. Vogt, M. Magno, L. Benini. LEVIO: Lightweight Embedded Visual Inertial Odometry for Resource-Constrained Devices. arXiv 2602.03294, 2026.
28. A. Marchei, L. Lamberti, D. Palossi, L. Benini. TinyDEVO: Deep Event-based Visual Odometry on Ultra-low-power Multi-core Microcontrollers. arXiv 2604.08060, 2026.
29. V. Niculescu, T. Polonelli, M. Magno, L. Benini. NanoSLAM: Enabling Fully Onboard SLAM for Tiny Robots. IEEE Internet of Things Journal 11(8), 2024.
30. F. Tosi, L. Bartolomei, M. Poggi, S. Mattoccia. ZipDepth: Bringing Lightweight Zero-Shot Monocular Depth Anywhere, on Any Device. arXiv 2607.08771, 2026.
31. T. Suwannaphong, F. Jovan, I. Craddock, R. McConville. Optimising TinyML with quantization and distillation of transformer and mamba models for indoor localisation on edge devices. Scientific Reports 15, 10081, 2025.
32. N. Zimmerman, M. Sodano, E. Marks, J. Behley, C. Stachniss. Constructing Metric-Semantic Maps using Floor Plan Priors for Long-Term Indoor Localization. IROS 2023. https://arxiv.org/abs/2303.10959
33. C. Lopes, R. Maffei, M. Kolberg. Monocular Depth Estimation Applied to Global Localization over 2D Floor Plans using Free Space Density. Journal of Intelligent & Robotic Systems 111, 2024. https://doi.org/10.1007/s10846-024-02131-1
34. W. Winterhalter, F. Fleckenstein, B. Steder, L. Spinello, W. Burgard. Accurate Indoor Localization for RGB-D Smartphones and Tablets given 2D Floor Plans. IROS 2015.
35. M. Bookhahn, F. Neumann. PadLoc: Training-Free Floor-Plan Localization by Sparse Geometric Matching. arXiv 2611.05172, 2026 (WACV 2027). https://github.com/mbookhahn/padloc
36. E. Lomurno, G. Corti, G. Bossi, M. Pariente, M. Matteucci. DIAPASON: Quantization-Aware Self-Distillation for Classification and Dense Prediction on the GAP9 Microcontroller. arXiv 2611.39696, 2026.
37. R. G. Goswami, H. Sinha, P. V. Amith, J. Hari, P. Krishnamurthy, J. Rizzo, F. Khorrami. Floor Plan Based Active Global Localization and Navigation Aid for Persons With Blindness and Low Vision. IEEE Robotics and Automation Letters 9(12), 2024. https://doi.org/10.1109/LRA.2024.3486208
38. J. Li, W. Huang, Z. Wang, W. Liang, H. Di, F. Liu. FloNa: Floor Plan Guided Embodied Visual Navigation. AAAI 2025.
39. N. Zimmerman, T. Guadagnino, X. Chen, J. Behley, C. Stachniss. Long-Term Localization Using Semantic Cues in Floor Plan Maps. IEEE Robotics and Automation Letters 8(1), 2023.
40. J. Moosmann, H. Müller, N. Zimmerman, G. Rutishauser, L. Benini, M. Magno. Flexible and Fully Quantized Lightweight TinyissimoYOLO for Ultra-Low-Power Edge Systems. IEEE Access, 2024. https://arxiv.org/abs/2307.05999
41. I. Carboni, E. Cereda, L. Lamberti, D. Malpetti, F. Conti, D. Palossi. Tiny-DroNeRF: Tiny Neural Radiance Fields aboard Federated Learning-enabled Nano-drones. ICRA 2026. https://arxiv.org/abs/2603.01850
42. N. Carlotti, M. Antonazzi, E. Cereda, M. Nava, N. Basilico, D. Palossi, A. Giusti. Self-supervised Domain Adaptation for Visual 3D Pose Estimation of Nano-drone Racing Gates by Enforcing Geometric Consistency. arXiv 2603.02936, 2026.
43. H. Müller, V. Kartsch, L. Benini. GAP9Shield: A 150GOPS AI-capable Ultra-low Power Module for Vision and Ranging Applications on Nano-drones. arXiv 2407.13706, 2024.
44. F. Boniardi, A. Valada, R. Mohan, T. Caselitz, W. Burgard. Robot Localization in Floor Plans Using a Room Layout Edge Extraction Network. IROS 2019. https://arxiv.org/abs/1903.01804
45. Y. Cheng, B. Princen, R. Manduchi. PALMS+: Modular Image-Based Floor Plan Localization Leveraging Depth Foundation Model. arXiv 2511.09724, 2025.
46. J. Lee, S. Kim, P. Kim, K. Joo. FP-AIM: Floorplan-Aware Alignment and Implicit Mapping for Sparse-Ranging Micro-Quadrotors. IEEE Robotics and Automation Letters 12(2), 2027. https://doi.org/10.1109/LRA.2026.3764845
47. S. Peng, X. Wu, H. Yu, Y. Ou, Z. Liao, S. Wang, Y. Zhong. AIRLoc: An IoU-Guided Adaptive Fusion Method for Floorplan-Based Visual Localization. IEEE Robotics and Automation Letters 11(11), 2026. https://doi.org/10.1109/LRA.2026.3741770
48. J. Cho, R. Cai, H. Averbuch-Elor. SceneAligner: 3D-Grounded Floorplan Localization in the Wild. arXiv 2605.22581, 2026.
49. L. Tang et al. Fusion of Floorplan and Observation Features for Indoor Localization. 7th International Conference on Robotics, Intelligent Control and Artificial Intelligence, 2025.
50. Y. Wang, Q. Xia, T. Maekawa. NeuMAP: End-to-End Neural Map Matching-Based Pedestrian Dead Reckoning. ISWC 2026. https://doi.org/10.1145/3830727.3834820
51. C. Min, H. Yu, F. Fan, S. Sridhar, Q. Wu, C. Guo. SLoFT: End-to-End Semantic Localization with Floorplan and Transformer. ICRA 2026. https://doi.org/10.1109/ICRA57385.2026.11696361
52. B. Stragier, E. Szymańska, J. M. Prendergast, L. Schmid. Reading the Room: Scale-ambiguous Semantic Registration of Sparse VSLAM Maps to Floor Plans in Partially Built Environments. arXiv 2610.29647, 2026.
53. J. Noonan, E. Rivlin, H. Rotstein. FloorVLoc: A Modular Approach to Floorplan Monocular Localization. Robotics 9(3), 69, 2020. https://doi.org/10.3390/robotics9030069
54. L. Rickert. GoDepthV2: Boundary-Preserving Monocular Depth Distillation on a Microcontroller. December 2026. https://huggingface.co/loganrickert/GoDepthV2
55. B. Vur et al. A Portable Localization System for Dynamic AGV Positioning in Indoor Warehouses. LDIC 2024. https://doi.org/10.1007/978-3-031-56826-8_23
56. Y. Y. Tam et al. Design and Development of a BLE-Based Indoor Navigation System for Product Location in Supermarkets.
57. J. Kluge et al. Real-Time Indoor Localisation using Passively Captured Wi-Fi Probe Requests. https://doi.org/10.1145/3847238.3849046
58. D. Macedo et al. From CSI to Coordinates: An IoT-Driven Testbed for Individual Indoor Localization. 2025.
59. L. Sri Navya et al. Design of an Indoor Navigation System. International Journal of Electrical and Electronics Engineers 18(1), 2026.
60. I. Karabey Aksakalli, L. Bayındır. Enhancing Indoor Localization with Room-to-Room Transition Time: A Multi-Dataset Study. Applied Sciences 15, 1985, 2025.
61. P. Mpeis et al. The Anyplace 4.0 IoT Localization Architecture.
62. M. Attamimi et al. Room Mapping and Robot Localization Using RGB-D Camera and IMU Sensor. IC3INA 2021. https://doi.org/10.1145/3489088.3489128
63. T. Hughes, G. Vincentelli. Roaming Spirit: A Framework for Localization and Navigation on a Raspberry Pi. Bachelor's project, Worcester Polytechnic Institute, 2016.
64. F. Alahmed, M. Hawwa, U. Baroudi. Development of an Autonomous Robot for Precision Floor Marking. Robotics 15, 7, 2026. https://doi.org/10.3390/robotics15010007
65. S.-H. Huang, Y.-T. Wang. Deep Learning-Based Millimeter-Wave Radar Localization for Indoor Low-Visibility Scenarios. IICAIET 2026.
66. J. Tirado-Garín et al. AutoCompass: Accurate Visual Localization on Public Maps by Learning from Weak Labels. arXiv 2609.02798, 2026.
67. Q. L. Ho Ngo, Z. Xia, A. Alahi. Fusing Satellite Imagery and Planimetric Maps for Cross-View Localization. arXiv 2606.10166, 2026.
