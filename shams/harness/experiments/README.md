# Experiments

One folder per board, named after the board, with the same subfolders on every board. Results are never overwritten, and
every number in a README or in the report can be traced to a raw file here.

## Boards

| Folder | Board | Counters | What was run | Status |
|---|---|---|---|---|
| [`laptop/`](laptop/) | MacBook Air, Linux in Docker | none | test program: finding threads, running / preempted / blocked, memory latencies | done |
| [`raspberry-pi-5/`](raspberry-pi-5/) | Raspberry Pi 5 (Cortex-A76) | cycles + 6 | test programs, ORB-SLAM3 | acceptance test: passed once, failed when repeated; experiments wait until it is confirmed; the first try is complete in [`archived/harness-first-try/`](../../archived/harness-first-try/) |
| `jetson-nano/` | Jetson Nano (Cortex-A57) | cycles + 6, no stall counters | test programs, ORB-SLAM3 | planned |
| `esp32-p4/` | ESP32-P4 | cycles, instructions, cache line fills | test programs | planned |
| `gap9/` | GAP9 | cycles + 1 | test programs | planned |

A folder is created when it has results, not before.

## Layout of a board

```
<board>/
  README.md                   what we expected, results, analysis, comparison with the first try
  acceptance/                 acceptance tests that were run on their own, one folder per commit of the code
  test-programs/              acceptance test, board check, workload.c, checkpoints_example.c
  orbslam3/                   ORB-SLAM3 on EuRoC MH_01_easy
```

This folder holds the results of the current harness. Earlier tries, with their own results and logs, are in
[`shams/archived/`](../../archived/). To put two tries side by side:

```bash
python3 reproducibility/compare_tries.py ../archived/harness-first-try/results/test-programs \
  experiments/raspberry-pi-5/test-programs experiments/raspberry-pi-5/first-try-vs-now-test-programs.md
```

| In `test-programs/` | What it is | Made by |
|---|---|---|
| `system.txt` | conditions before and after: OS, CPU, page size, governor, clocks, temperature, throttling, swap | `reproducibility/conditions.sh` |
| `code-used.txt` | commit and checksums of the code that made the result; `code-uncommitted.diff` if anything was not committed | `reproducibility/conditions.sh` |
| `sweep*.csv` (in every part) | the raw calibration: cycles and misses per read for every buffer size, both sweeps | `save_sweep` in `pmu.c` |
| `acceptance/acceptance.txt` | PASS / FAIL per line; the runs behind it are beside it | `acceptance/acceptance.py` |
| `1-board-only/` | the harness alone: working counters, prices, memory levels | `pmurun` |
| `2-test-program/` | `workload.c`, unchanged, every thread explained | `pmurun ./workload` |
| `3-checkpoints/` | `checkpoints_example.c`, each part explained | `checkpoints_example.c` |

| In `orbslam3/` | What it is | Made by |
|---|---|---|
| `1-whole-program/`, `2-checkpoints/` | per thread / per section; output, CSVs, trajectories | `orbslam3/run_orbslam3.sh` |
| `results.md`, `summary.csv`, `fig_*.png` | tables, medians and ranges, figures | `orbslam3/analyse_orbslam3.py` |

In each part, `output.txt` and `run<i>.csv` belong to pass 1 (the split of the time); `detail.txt` and `pass<p>.csv` to the
further groups of counters (instruction mix, front end).

| In `acceptance/commit-<id>/` | What it is |
|---|---|
| `acceptance.txt` | PASS / FAIL per line |
| `workload<i>`, `checkpoints<i>`, `border<i>`, `demo1`, `board-O3-<i>` | output (`.txt`), one row per thread or section (`.csv`), raw calibration (`-sweep.csv`) of each run |
| `workload-pass<p>`, `border-pass<p>`, ... | the same for the further groups of counters |
| `fetch<i>`, `aligned-workload<i>`, `aligned-checkpoints<i>` | instruction-cache misses; the build with aligned loops (from the sixth run on) |
| `system.txt`, `code-used.txt` | the machine and the code (not saved by the first three runs) |

## Adding a result

```bash
cd shams/harness
bash reproducibility/run_linux.sh raspberry-pi-5 5                        # -> raspberry-pi-5/test-programs/
bash orbslam3/run_orbslam3.sh raspberry-pi-5 ~/datasets/MH_01_easy 5      # -> raspberry-pi-5/orbslam3/
python3 orbslam3/analyse_orbslam3.py experiments/raspberry-pi-5/orbslam3 ~/datasets/MH_01_easy
```

Both scripts stop if the folder already holds a result: archive the old try first (`shams/archived/README.md`), or give another folder with
`OUT=`. The full procedure is in [`../reproducibility/`](../reproducibility/).

Each README states, in this order: what we wanted to know and expected; setup and commands; results, traced to the raw files;
whether the numbers make sense and compared with what; why, with the alternatives considered; what we decided. Statements are
marked measured, inferred or hypothesis.
