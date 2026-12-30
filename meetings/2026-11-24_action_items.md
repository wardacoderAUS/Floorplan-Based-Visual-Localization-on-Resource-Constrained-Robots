# Action items: meeting with Dr. Hassan, 24 Nov 2026

Only thesis items.

## Warda

1. **Check first whether the current models already fit on the Pi 5 and the Jetson Orin Nano.** ✅
   - Check memory first, then computation (latency), before shrinking anything.
   - If they don't fit, shrinking for these boards is worth it. If they already fit, it may not be worth it for these two boards.

   **Answer:** memory fits on both boards; speed does not, except F3Loc on the Jetson. So shrinking is worth it on the Pi 5 (both models) and for UnLoc on the Jetson. Memory is the real limit on the microcontrollers. Desk estimate; board measurements after exams.

   *Update 25 Dec:* the Jetson we have is the **Jetson Nano**. F3Loc fits in its memory but takes an estimated 0.3–0.6 s per image, so shrinking is worth it there too.
   → [`warda/shrinking/fit-check/pi5-jetson/`](../warda/shrinking/fit-check/pi5-jetson/), [`warda/shrinking/fit-check/microcontrollers/`](../warda/shrinking/fit-check/microcontrollers/)

2. **Shrinking: start with quantization.** *(in progress)*
   - For each quantized model, check memory first, then computation. ✅ Tools ready: int8 F3Loc models made and their board files done ([`board-files/`](../warda/shrinking/board-files/)); the board kit measures memory first, then latency, for each one ([`board/`](../warda/shrinking/board/)); UnLoc exported, int8 almost tested ([`unloc-export/`](../warda/shrinking/unloc-export/)). Measurements themselves wait for the boards.
   - Look into other ways to shrink afterwards. *(open. F3Loc: fp16 (52 MB) and int8 (27 MB) keep the accuracy, see [`int8-fix/`](../warda/shrinking/int8-fix/). UnLoc in int8 is 315 MB instead of 1.2 GB and loses 0 to 3 points on walks of 20 photos or more and 4 on 15-photo walks, see [`unloc-export/`](../warda/shrinking/unloc-export/))*

3. **Find out what the camera images are matched against: the 2D floorplan.** ✅ The input is camera images (already answered in the meeting). The open question is the floorplan itself: is it an image, or some other kind of data? Dr. Hassan mentioned that some methods use laser.

   **Answer:** a 2D image (`map.png`), turned once into a lookup table of wall distances every 10 cm and 10°; the camera acts like a virtual laser scanner. → [`warda/shrinking/floorplan-and-output/`](../warda/shrinking/floorplan-and-output/#3-what-are-the-camera-images-matched-against)

4. **Find out the output representation: in what form it is stored.** ✅

   **Answer:** a pose per frame (x, y in metres, heading), plus the filter's probability map; saved as `results.npz` and CSV files. → [`warda/shrinking/floorplan-and-output/`](../warda/shrinking/floorplan-and-output/#4-what-is-the-output-and-how-is-it-stored)

**Open question for Dr. Hassan:** which deadline should we use (33 ms = 30 frames/s, or 100 ms = 10 frames/s)?

## Shams

Feedback: the harness and its results so far were approved.

1. **Limitation: shared hardware.** ✅
   - Not every hardware counter is per thread. Private resources (e.g. L1) are measured per thread; shared resources (e.g. a shared L2/L3, depending on the board's memory hierarchy) are not.
   - Report shared resources as shared. A per-thread value for them is only an estimate (e.g. from the thread's memory time or L1 misses), never a measured fact.
   - Locking (mutexes) to isolate threads was rejected: it slows the program, and the hardware cannot be controlled.
   - State it in the limitations / gaps.

   **Answer:** the harness reads which caches are shared and marks them (`*`) in its output; whole-core counters (ESP32-P4, GAP9) are marked as estimates. Added to the report's limitations.
   → [`shams/harness/pmu_harness/README.md`](../shams/harness/pmu_harness/README.md#counter-scope-shared-hardware), [`shams/harness/report/`](../shams/harness/report/)

2. **Checkpoints.** ✅ Functions that call the harness from inside any program, with a start and an end at any point, callable any number of times, to measure each part or function of an application separately (e.g. memory-heavy initialization vs compute) and diagnose each chunk's bottleneck.

   **Answer:** `pmu_start("name")` / `pmu_stop("name")`, `pmu_checkpoint("name")`, and `PMU_SCOPE("name")` for C++; each part gets the same tables as a thread, averaged per run. Example: `checkpoints_example.c`.
   → [`shams/harness/pmu_harness/README.md`](../shams/harness/pmu_harness/README.md#checkpoints-diagnose-each-part-of-a-program)

3. **Upload Raspberry Pi 5 and Jetson Orin Nano results**, twice per board: harness only (hardware diagnosis, no test program), then with the test program. *(scripts ready: [`run_linux.sh`](../shams/harness/reproducibility/run_linux.sh); runs pending)*

4. **Run ORB-SLAM3 with the harness**: per thread, then per function with checkpoints. *(scripts ready and tested: build, dataset download, runs and analysis in [`shams/harness/orbslam3/`](../shams/harness/orbslam3/); board runs pending)*
