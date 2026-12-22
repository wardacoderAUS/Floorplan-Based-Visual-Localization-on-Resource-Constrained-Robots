# Acceptance test: can the harness be trusted on this board?

The [first try](../../archived/harness-first-try/) on the Raspberry Pi 5 produced complete tables, and part of them was wrong; nothing in the output said
so. This test is the consequence: it runs programs whose answer is known, on the board, **before any experiment**, and
prints PASS or FAIL per line. `../reproducibility/run_linux.sh` runs it first and stops if it fails.

| File | What it is |
|---|---|
| `acceptance.py` | builds the harness, runs the programs, compares with the known answers (Python 3.6 or later, standard library only) |

```bash
cd shams/harness
sudo sysctl kernel.perf_event_paranoid=2
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
python3 acceptance/acceptance.py            # a few minutes; exit code 0 = nothing failed
```

It makes 5 runs of `workload.c`, 5 of `checkpoints_example.c`, one of `demo.c`, one of `workload.c` per detail pass, and
two board-only runs of a build with other compiler options. Everything printed is kept in the output folder.

## What is checked, and why these limits

| Group | Line | Limit | Reason |
|---|---|---|---|
| counting | no negative or wrapped count; none backwards | none in any run | the main error of the first try |
| | no counter had to take turns | none | scaled counts are estimates |
| | clock stays the same | 2% | SYSTEM is computed with the clock |
| prices | found in all 10 runs, positive, increasing | all | a level further away cannot be cheaper |
| | stable | 10%, or 1 cycle | one cycle is more than 10% of the nearest level's price |
| | peak speed the same for two builds | 3% | the first try differed by 7% |
| known answers | `compute`, `rand-mem`, `sleeper`, `shared1..3`; checkpoints `compute`, `lookup`, `init` | the same label in all 5 runs | each has one known cause |
| | random branches | FRONT-END at least 20% and 4 times that of `compute` | half of them are guessed wrong |
| counts | `rand-mem` L1 misses | 2% of 8 M | 8 M random reads; about 0.1% can hit in the L1 |
| | `compute` fp operations | 5% of 160 M (320 M if multiply and add are not fused) | 40 M passes x 4 |
| repeatability | every category over 5 runs | 3 points | the stable values of the first try stayed within this |
| | checkpoint `init` | 5 points | one 16 ms window per run, mostly the operating system: it varied by 3.2 points over 3 runs before |
| | categories add up | 100% +- 1 | every moment has one category |

**SKIP** means that the board lacks the counter. On a board without stall counters (Jetson Nano) the labels are still
checked: they must come out right from the estimates.

`seq-mem` has no expected label: the misses of the three levels are printed for comparison with `rand-mem`, to see whether
the prefetcher explains why levels do not nest (`../pmu_harness/CHANGES.md`, change 7).

## Status

| Where | Result |
|---|---|
| Cloud machine without hardware counters | FAIL, as it must: the first line reports that there are no cycles, the lines that need counters are skipped |
| Made-up correct answers | PASS on every line (checks the script, not the harness) |
| Raspberry Pi 5 | **not run yet** |

If a line fails, the harness is not to be used on that board until the cause is known. The folder with the output of
the runs is what is needed to find it.
