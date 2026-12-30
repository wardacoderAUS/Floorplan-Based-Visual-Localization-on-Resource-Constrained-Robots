# Novelty check (Warda's part)

This answers Dr. Hassan's request for a novelty check (meeting of 24 Nov 2026): how new is this
work compared with what is already published, and what exactly is my contribution? The first full
search was done on 25 Dec 2026, and two more on 29 Dec 2026; together they cover 2015 to December 2026. They
extend the first check of 29 Oct, which compared the thesis with the four papers in the plan only. Where things
stand overall, and what comes next, is in [`plan.md`](plan.md); the same comparison is in Section II and
Table I of the [progress report](progress-report/).

## Answer

As far as these searches found, **no published work predicts wall distances from a camera, matches them with
an unmodified floorplan, and measures what it costs in accuracy, memory and speed to fit such a method on
small boards** (single-board computers and microcontrollers). That combination is the novelty. Each piece on its own has close prior
work, so the contribution is the combination and the measurements, not one new technique.

- **New, done:** F3Loc's released evaluation scripts run the single-image network with
  BatchNorm in training mode. In evaluation mode the same weights reach R@1m 47.0 instead of
  36.6 on Gibson(f) and 43.5 instead of 33.6 on Gibson(g), confirmed with the authors' own scripts
  ([`baseline/batchnorm-check/`](baseline/batchnorm-check/)). No published report of this was
  found, the F3Loc paper does not say which mode it used, and 2026 papers still compare against 36.6 and 89.2.
- **New, done on Colab:** the first accuracy measurements for compressing floorplan localization networks
  (fp16, smaller inputs, int8), each with its cause. F3Loc loses nothing measurable in int8; UnLoc loses more as
  walks get shorter (4.1 ± 3.6 points on 15-photo walks).
- **New, planned:** memory and latency on the Pi 5, Jetson Nano (Orin Nano if available), ESP32-P4 and GAP9, and
  whether memory or computation limits each board, including the floorplan lookup table.
- **Closest threats:** floorplan localization already runs fully on a GAP9 nano-drone, but
  with time-of-flight range sensors, not a camera-only learned network (Müller et al.;
  Zimmerman et al. 2024). Camera localization on a floorplan also runs on a robot with a Jetson Xavier AGX and
  an Intel NUC, but its network detects objects that must first be added to the map, and nothing is compressed
  (Zimmerman et al. 2023).

Nothing has been measured on a board yet, so the hardware part is still a plan.

## Closest work in each area

| Area | Closest prior work | What it does not cover | Gap this thesis fills |
|---|---|---|---|
| Learned floorplan localization | F3Loc [1], UnLoc [2], LASER [3], LaLaLoc [4], SemRayLoc [5], FreeLoc [6], CF²Loc [7], DisCo-FLoc [8], GALoc [9], Z-FLoc [10], Ye et al. [11] | Timed on desktop GPUs or one CPU only; no embedded board, memory figures or compression | The same method family measured and compressed on four embedded boards |
| Floorplan or map localization on a microcontroller | Müller et al. [12], Zimmerman et al. [13]: Monte Carlo localization fully on GAP9, 0.2–30 ms, map stored as 8-bit distances | Geometry from time-of-flight range sensors; semantic plans need annotation; no learned depth from the camera | Camera only, plain floorplan, learned wall-distance network on the microcontroller |
| Tiny depth networks on microcontrollers | µPyD-Net on GAP9 [14]: 107k parameters, 48×48 input; related: map-free camera navigation on small drones [15] | General depth maps, not used for localization | A small network for floorplan rays, judged by localization accuracy |
| Quantizing depth networks | QSCA [16], QuartDepth [17], SPA-Q [18]: 4-bit post-training quantization | Judged with depth metrics on GPU or a simulated ASIC; no localization, no microcontroller | int8 effects measured on R@1m and SR@1m, diagnosed per output |
| Memory-bound or compute-bound | TinyML Hits the Memory Wall [19] (ten sub-watt devices incl. GAP9), MCUNetV2 [20], mobile SoCs [21] | Classification at 64×64; no ESP32-P4, Pi 5 or Jetson in the same study; no localization pipeline | Memory against compute for the whole pipeline, network plus floorplan lookup, microcontrollers and SoCs side by side |
| Anytime or deadline-aware localization | Adaptive real-time particle filters [22], Anytime-Lidar [23], Anytime ROS 2 [24], coarse-to-fine search in SemRayLoc [5] and CF²Loc [7] | No deadline contract for floorplan localization; no per-board accuracy-against-deadline curve | Anytime floorplan localization with that curve on each board |
| BatchNorm mode | Prediction-time BatchNorm is a known technique [25]; F3Loc's scripts call `.eval()` only on the fusion network | No report that F3Loc's single-image numbers use training-mode BatchNorm; DisCo-FLoc [8] still lists 36.6 and 89.2 | A corrected, stronger F3Loc baseline from one network |

**Second search (29 Dec 2026):** the answer above still holds. New close work:

| Paper | What it does | Why it is not the same |
|---|---|---|
| MiND-SLAM [26] (Dec 2026) | neural mapping and camera tracking fully on GAP9, 1.9 frames/s, 56 mW | builds a map of an unknown room; needs a depth camera; starts from a known position; no floorplan. **Full paper read (30 Dec). Useful for us:** its code and fixed data take 0.64 MB of the GAP9's 1.5 MB, so a network never gets all of it |
| LEVIO [27], TinyDEVO [28] (2026) | motion tracking on GAP9, 20 and 1.2 frames/s | motion only, no floorplan; inertial sensor or event camera |
| NanoSLAM [29] | mapping on GAP9 | time-of-flight sensors, no floorplan |
| ZipDepth [30] (2026) | 6.1 M-parameter depth network taught by Depth Anything V2 Large; 77 frames/s on a Jetson Orin NX (fp16) | depth only, not localization. **Useful for us:** it shows that this teacher can train a small network |
| Suwannaphong et al. [31] | quantization and distillation for indoor localization on microcontrollers | radio signals, not a camera |

**Third search (29 Dec 2026, late evening):** wider, including older robotics papers. The novelty holds, but the
sentence has to be precise: **no published work found that predicts wall distances from a camera, matches them with
an unmodified floorplan, and measures what fitting it on small boards costs.** Closest papers added:

| Paper | What it does | Why it is not the same |
|---|---|---|
| Zimmerman et al., IROS 2023 [32] | camera localization on a floorplan, on board a robot with a Jetson Xavier AGX and an Intel NUC | detects objects, not walls; the objects must first be added to the map; nothing compressed; much stronger computers |
| Lopes et al., J. Intell. Robot. Syst. 2024 [33] | depth network + particle filter on a 2D floorplan | uses the free space around the robot. **Abstract read only: its hardware still has to be checked** |
| Winterhalter et al., IROS 2015 [34] | tablets on a 2D floorplan | depth camera, no network |
| PadLoc [35] | better matching and filter for F3Loc and UnLoc, no training | laptop; only the matching was timed on a phone, not the network. **Useful for us:** it raises our corrected F3Loc from 39.9 to 58.6% on 15-photo walks. The paper compresses no network and uses no microcontroller; int8 F3Loc and the 20 cm grid are our tests ([details](baseline/padloc/)) |
| DIAPASON [36] | 2-, 4- and 8-bit networks on GAP9, including depth | no localization. **Useful for us:** the GAP9 accepts 4-bit weights, so 4 bits is an option there |

No runtime found in the floorplan papers comes from an embedded board: F3Loc RTX 3070 Ti, UnLoc Quadro RTX 6000,
GALoc RTX 3060, FreeLoc RTX 4090, SemRayLoc and Z-FLoc on a processor. UnLoc tests smaller encoders, but only on
a desktop GPU. Not checked: the hardware in Lopes et al. (the full text could not be downloaded).

## Contributions

Done (Colab, or desk estimate where stated):

1. **Exact reproductions** of F3Loc (26 of 26 numbers within 0.1 pt) and UnLoc (all 10
   success rates), with per-frame logs and dropped-frame checks: [`baseline/`](baseline/),
   [`second-baseline/`](second-baseline/). Groundwork, not a novelty claim.
2. **Corrected F3Loc baseline:** BatchNorm in evaluation mode, confirmed with the authors' own
   scripts. R@1m 36.6 → 47.0 on Gibson(f) (47.8 with re-estimated statistics) and 33.6 → 43.5 on
   Gibson(g); 33 → 35 of 37 walks. One corrected network does about as well at 1 m as the paper's
   released fusion model, which uses three. On walks it adds about 15 points at 50 photos (70.5 → 85.9%) and
   about 12 at 15 photos (28.4 → 39.9% of 268 walks).
3. **Compression measurements with causes:** fp16 is free (R@1m 47.7, 35 of 37 walks, 52 MB);
   smaller inputs collapse without retraining because depths are over-estimated about 1.6×
   at 320×240; the exported int8 model outputs only 31 distinct distances, none below 1.45 m
   ([`shrinking/board-files/`](shrinking/board-files/)). Repaired by keeping the last
   part of the network in float: 47.5 at 27 MB ([`shrinking/int8-fix/`](shrinking/int8-fix/)). UnLoc in int8:
   315 MB, 0 to 3 points lost on walks of 20 photos or more, 4.1 ± 3.6 on 15-photo walks
   ([`shrinking/unloc-export/`](shrinking/unloc-export/)).
4. **Memory-then-speed fit check on four boards (desk estimate):** Pi 5 and Jetson limited by
   speed; ESP32-P4 and GAP9 by memory first; the floorplan lookup counted in the budget
   ([`shrinking/fit-check/`](shrinking/fit-check/)). With 3, this shows why retraining is needed:
   int8 keeps the accuracy but gives only 4×, and the model is still about 25× too big for the GAP9 and
   48× for the ESP32-P4. The floorplan table and the filter's probability map must shrink too.

Planned, inshaAllah:

5. Board measurements: memory, then latency with p99, p99.9 and max, on the Pi 5 and Jetson.
6. Small backbones (e.g. MobileNetV3-Small, int8; photo size still to be chosen by training) trained with
   UnLoc as the teacher, without a teacher, and with corrected F3Loc as the teacher, giving an
   accuracy-against-size curve down to microcontroller budgets. Before training: 4-bit weights for
   the GAP9 (PadLoc's matching with our F3Loc is done).
7. A small floorplan lookup (fp16, int8, or computed from a vector floorplan) and its accuracy cost.
8. Memory against compute per board for the whole pipeline, with Shams's timing harness.
9. Anytime localization with an accuracy-against-deadline curve per board.
10. A real-building test in ESB (AUS): before and after fine-tuning on ESB photos.

## Risks to novelty

| Risk | How to handle it |
|---|---|
| Floorplan localization already runs on GAP9 [12, 13] | Cite both; state the difference (camera-only learned network vs. ToF range sensors and annotated plans) |
| Camera floorplan localization already runs on a Jetson Xavier AGX [32] | State the difference: objects added to the map vs. wall distances on an unmodified floorplan; no compression; much stronger computer |
| Lopes et al. [33] may report embedded hardware | The full text could not be downloaded. State openly that only the abstract was read, and try again before submission |
| The BatchNorm issue may already be reported | F3Loc's GitHub issues searched by hand on 26 Dec 2026: nothing for "batchnorm"; the six issues found for "eval", "reproduce" and "accuracy" (#4, #5, #6, #13, #15, #16) do not mention it. Search again before submission. The effect itself is confirmed with the authors' scripts |
| The BatchNorm result may depend on library versions | Checked: versions recorded, the mode set and verified both ways, and the released mode still gives 36.6 |
| Anytime alone is not new | Frame it as a deadline contract with per-board curves |
| Hardware claims are still estimates | Run the board kit on the Pi 5 and Jetson first (no retraining needed) |
| The field moves fast (five or more relevant floorplan papers in 2026) | Repeat this search before each milestone and before submission |
| Gibson is simulated | Real-building test in ESB, with fine-tuning. The UnLoc paper shows that accuracy can drop sharply in an unseen building |
| Overlap with Shams's part | Accuracy and compression here; the timing harness and its attribution in Shams's work |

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
11. K. Ye, M. Chen, X. Zhang, X. Yang. Fusion of Depth and Semantics for Probabilistic Floorplan Localization. CVPR 2026 (abstract read only).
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
33. C. Lopes, R. Maffei, M. Kolberg. Monocular Depth Estimation Applied to Global Localization over 2D Floor Plans using Free Space Density. Journal of Intelligent & Robotic Systems 111, 2024. https://doi.org/10.1007/s10846-024-02131-1 (abstract read only)
34. W. Winterhalter, F. Fleckenstein, B. Steder, L. Spinello, W. Burgard. Accurate Indoor Localization for RGB-D Smartphones and Tablets given 2D Floor Plans. IROS 2015.
35. M. Bookhahn, F. Neumann. PadLoc: Training-Free Floor-Plan Localization by Sparse Geometric Matching. arXiv 2611.05172, 2026 (WACV 2027). https://github.com/mbookhahn/padloc
36. E. Lomurno, G. Corti, G. Bossi, M. Pariente, M. Matteucci. DIAPASON: Quantization-Aware Self-Distillation for Classification and Dense Prediction on the GAP9 Microcontroller. arXiv 2611.39696, 2026.
