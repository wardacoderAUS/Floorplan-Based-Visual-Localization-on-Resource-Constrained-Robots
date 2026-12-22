# ORB-SLAM3 on EuRoC MH_01_easy (first try)

| File or folder | What it is | Made by |
|---|---|---|
| `system.txt` | conditions, ORB-SLAM3 commit, dataset fingerprint, temperatures, throttling, swap | `run_orbslam3.sh` |
| `1-whole-program/` | 5 runs under `pmurun`, checkpoints off: every thread | `report_run` in `pmu.c` |
| `2-checkpoints/` | 5 runs with checkpoints: every measured function | `report_thread` in `pmu.c` |
| `results.md`, `summary.csv` | tables; median, minimum, maximum over the runs | `analyse_orbslam3.py` |
| `fig_threads.png`, `fig_sections.png` | where the time went, as printed then | `analyse_orbslam3.py` |

**Valid:** times, calls, accuracy, cost of the checkpoints, waiting. **Not valid:** the COMPUTE, MEMORY and STALLED columns of `results.md` and both
figures. Reasons: [`../../README.md`](../../README.md), sections 6 to 8.
