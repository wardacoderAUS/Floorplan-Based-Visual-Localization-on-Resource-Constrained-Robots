# Raspberry Pi 5 (Cortex-A76)

Results of the current harness on this board. The first try, with its own results, is in
[`shams/archived/harness-first-try/`](../../../archived/harness-first-try/).

| Folder | What it is | Status |
|---|---|---|
| [`acceptance/`](acceptance/) | can the harness be trusted on this board? | one pass, then one failure with the same code: **not confirmed**; to be repeated |
| [`loop-position/`](loop-position/) | why the explanation of `lookup` changed although its time did not | done |
| `test-programs/` | board check, `workload.c`, `checkpoints_example.c` | waits until the acceptance test passes |
| `orbslam3/` | ORB-SLAM3 on EuRoC MH_01_easy | waits until the acceptance test passes |

No result here is used for a conclusion about a program before the acceptance test has passed.
