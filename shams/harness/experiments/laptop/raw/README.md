# Raw output of the laptop test

| File | What it is | Made by |
|---|---|---|
| `output.txt` | everything the harness printed in the three runs, unedited: counters (none), memory latencies, and the tables for all 8 threads | `pmurun ./workload` in Docker; `print_tables` and `report_run` in `pmu.c` at commit `3594ceb` |

`../summary.csv` holds the mean, minimum and maximum over the three runs, and `../thread_time_split.png` shows them. Setup,
commands and analysis are in [`../README.md`](../README.md). `-` in this output means "not counted".
