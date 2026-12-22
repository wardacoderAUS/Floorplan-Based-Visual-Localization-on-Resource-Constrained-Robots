# Test programs (first try)

| File or folder | What it is | Made by |
|---|---|---|
| `system.txt` | kernel, CPU, governor, compiler, temperatures | `run_linux.sh` |
| `1-board-only/output.txt` | the harness alone, 3 start-ups: counters, prices, memory latencies | `pmu_init` in `pmu.c` |
| `2-test-program/output.txt`, `run1..3.csv` | `workload.c` under `pmurun`: every thread | `report_run` in `pmu.c` |
| `3-checkpoints/output.txt`, `run1..3.csv` | `checkpoints_example.c`: `init`, `compute`, `lookup` | `report_thread` in `pmu.c` |

Command: `bash reproducibility/run_linux.sh raspberry-pi-5 3`. In the CSVs, a count near 1.8e19 is a negative number that wrapped, and
`memory-stall-cycles` is the event `STALL_BACKEND`, which counts all back-end stalls. Tables and analysis: [`../../README.md`](../../README.md).
