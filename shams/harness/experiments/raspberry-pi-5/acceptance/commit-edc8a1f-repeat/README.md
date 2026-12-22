# Acceptance test, commit `edc8a1f`, repeated by run_linux.sh: 41 of 42 lines passed (FAIL)

**Failed line:** MEMORY of the checkpoint `lookup` differed by 10.8 points. In run 1, 24% of its cycles were front-end stalls instead of 14%, in the same time ([explanation](../../../../pmu_harness/CHANGES.md#the-fourth-and-fifth-acceptance-runs)).

Raw output, unchanged. Start with [`acceptance.txt`](acceptance.txt). The other files are the runs behind it: `.txt` is what was printed, `.csv` one row per
thread or section, `-sweep.csv` the raw calibration (names: [`../../../README.md`](../../../README.md#layout-of-a-board)); `system.txt` and `code-used.txt`
are the state of the machine and the checksums of the code. Overview of all runs: [`../`](../).
