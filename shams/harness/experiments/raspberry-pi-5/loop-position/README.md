# Does the position of a loop in memory change its explanation?

**Question.** `lookup` of `checkpoints_example.c` waits for main memory. Its time never changed, but its division did: 91 to 92% MEMORY with one version of the
program, 78% with the next, and 67.6% in one run. Is the program different, or the way it is counted?
**Expectation.** The same instructions in the same time have the same reasons.

| File | What it is | Made by |
|---|---|---|
| `lookup_test.sh` | builds the program twice from the same source and runs each 20 times | - |
| `normal`, `aligned` | the two programs (64-bit Arm): normal build, and every loop at the start of a 64-byte line | `gcc -O2`; plus `-falign-loops=64 -falign-functions=64` |
| `normal-random-<i>.csv` | normal build | `lookup_test.sh` |
| `normal-fixed-<i>.csv` | normal build without address randomisation (`setarch -R`) | `lookup_test.sh` |
| `aligned-random-<i>.csv` | aligned build | `lookup_test.sh` |
| `compare_methods.py` | the table below | - |

**Setup:** Raspberry Pi 5, commit `edc8a1f`, GCC 14.2 for the board. The text output and the prices of these 60 runs were not saved.

## Results (measured)

| Runs | FRONT-END | MEMORY | time per call (ms) |
|---|---:|---:|---:|
| normal build | 13.5 to 14.1% | 77.6 to 78.4% | 0.2501 to 0.2547 |
| normal build, fixed addresses | 13.4 to 14.8% | 77.2 to 78.7% | 0.2498 to 0.2542 |
| aligned build | 0.0 to 0.1% | 90.0 to 91.9% | 0.2503 to 0.2559 |

Machine code of the loop (`objdump -d normal`, `aligned`): 6 instructions, 24 bytes. It starts at `0x1c4c` in the normal build, so its last instruction lies in
the next 32-byte block; it starts at `0x1c80` in the aligned build and stays inside one block.

## Analysis

- **The position decides how the waiting is counted, not how long it takes (measured).** Address randomisation is not the reason: it moves a program by whole
  pages, so a loop keeps its position inside a block.
- **The front-end stalls are waits for memory (inferred).** The misses of `lookup`, each at its lowest possible price, need 90 to 96% of its cycles in all
  85 saved runs. In the normal build only 79 to 80% are back-end stalls. The rest of the memory wait must be among the front-end stalls.
- **Not explained:** one run of the normal build ([`checkpoints1`](../acceptance/commit-edc8a1f-repeat/checkpoints1.csv) of the repeated acceptance test)
  had 24% front-end stalls instead of 14%, 1 of 60 such runs. Its misses, instructions and time were as in the others.

## What the corrected method makes of the same counts

Output of `python3 experiments/raspberry-pi-5/loop-position/compare_methods.py`:

| Runs | number | MEMORY before (%) | FRONT-END before (%) | MEMORY now (%) | front-end stalls without a cause now (%) | labels now |
|---|---:|---:|---:|---:|---:|---|
| commit-2541d6d | 5 | 91.4 to 91.9 | 0.0 to 0.1 | 91.4 to 91.9 | 0.0 to 0.0 | MEMORY / off-chip |
| commit-2c54a64 | 5 | 77.8 to 78.6 | 13.6 to 14.1 | 90.6 to 92.2 | 0.0 to 1.6 | MEMORY / off-chip |
| commit-d3ab4b0 | 5 | 77.6 to 78.1 | 13.7 to 14.2 | 91.1 to 91.9 | 0.0 to 0.4 | MEMORY / off-chip |
| commit-edc8a1f-first | 5 | 77.3 to 78.5 | 13.5 to 14.5 | 90.3 to 92.0 | 0.0 to 1.4 | MEMORY / off-chip |
| commit-edc8a1f-repeat | 5 | 67.6 to 78.4 | 13.6 to 23.8 | 91.0 to 92.0 | 0.0 to 0.8 | MEMORY / off-chip |
| normal-random, prices 1 | 20 | 77.6 to 78.4 | 13.5 to 14.1 | 91.3 to 92.0 | 0.0 to 0.6 | MEMORY / off-chip |
| normal-fixed, prices 1 | 20 | 77.2 to 78.7 | 13.4 to 14.8 | 91.3 to 92.2 | 0.0 to 0.7 | MEMORY / off-chip |
| aligned-random, prices 1 | 20 | 90.0 to 91.9 | 0.0 to 0.1 | 90.7 to 92.0 | 0.0 to 0.1 | MEMORY / off-chip |
| normal-random, prices 3 | 20 | 77.6 to 78.4 | 13.5 to 14.1 | 91.3 to 92.2 | 0.0 to 0.0 | MEMORY / off-chip |
| normal-fixed, prices 3 | 20 | 77.2 to 78.7 | 13.4 to 14.8 | 91.5 to 92.2 | 0.0 to 0.0 | MEMORY / off-chip |
| aligned-random, prices 3 | 20 | 90.0 to 91.9 | 0.0 to 0.1 | 91.4 to 92.0 | 0.0 to 0.0 | MEMORY / off-chip |
| normal-random, prices 5 | 20 | 77.6 to 78.4 | 13.5 to 14.1 | 90.4 to 91.3 | 0.5 to 1.5 | MEMORY / off-chip |
| normal-fixed, prices 5 | 20 | 77.2 to 78.7 | 13.4 to 14.8 | 90.5 to 91.4 | 0.6 to 1.6 | MEMORY / off-chip |
| aligned-random, prices 5 | 20 | 90.0 to 91.9 | 0.0 to 0.1 | 89.9 to 91.2 | 0.0 to 0.1 | MEMORY / off-chip |

MEMORY was between 67.6 and 91.9% before and is between 89.9 and 92.2% now. The label did not change.

**Certainty.** The method was corrected *after* these runs were seen, so the table shows that it explains them, not that it is right elsewhere. The next
acceptance test measures what was not available here: `workload.c` in both builds, the front-end events, and a program with real
instruction-cache misses.

**Decision:** [`CHANGES.md`](../../../pmu_harness/CHANGES.md#the-fourth-and-fifth-acceptance-runs).
