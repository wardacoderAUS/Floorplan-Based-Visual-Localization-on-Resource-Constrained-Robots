# Acceptance test, commit `2541d6d`: 32 of 33 lines passed (FAIL)

**Failed line:** `compute` counted 120 M floating-point operations where 160 M were expected. The compiler had removed one chain of the test program; the count was right ([explanation](../../../../pmu_harness/CHANGES.md#the-first-acceptance-run)).

Raw output, unchanged. Start with [`acceptance.txt`](acceptance.txt). The other files are the runs behind it: `.txt` is what was printed, `.csv` one row per
thread or section, `-sweep.csv` the raw calibration (names: [`../../../README.md`](../../../README.md#layout-of-a-board)). Overview of all runs: [`../`](../).
