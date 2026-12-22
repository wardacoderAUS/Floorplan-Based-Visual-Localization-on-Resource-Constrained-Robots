# Acceptance test: can the harness be trusted on this board?

The [first try](../../archived/harness-first-try/) on the Raspberry Pi 5 produced complete tables, and part of them was wrong; nothing in the output said
so. This test is the consequence: it runs programs whose answer is known, on the board, **before any experiment**, and
prints PASS or FAIL per line. `../reproducibility/run_linux.sh` runs it first and stops if it fails.

| File | What it is |
|---|---|
| `acceptance.py` | builds the harness, runs the programs, compares with the known answers (Python 3.6 or later, standard library only) |
| `test_acceptance.py` | checks `acceptance.py` itself, without a board: replays saved runs, unchanged and with faults |

```bash
cd shams/harness
sudo sysctl kernel.perf_event_paranoid=2
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
python3 acceptance/acceptance.py            # a few minutes; exit code 0 = nothing failed
```

It makes 5 runs each of `workload.c`, `checkpoints_example.c` and `border_case.c`, one of `demo.c`, one of `workload.c` and `border_case.c` per detail pass, and
two board-only runs of a build with other compiler options. It also saves the state of the machine (`system.txt`) and which code was used
(`code-used.txt`). Everything printed is kept in the output folder.

## What is checked, and why these limits

| Group | Line | Limit | Reason |
|---|---|---|---|
| test programs | floating-point multiplies in the machine code of `workload.c`, `demo.c`, `checkpoints_example.c`, `border_case.c` | exactly 2, 2, 3 and 4 per pass | the compiler had removed one chain, so the "known" answer was wrong |
| counting | no negative or wrapped count; none backwards | none in any run | the main error of the first try |
| | no counter had to take turns | none | scaled counts are estimates |
| | clock stays the same | 2% | SYSTEM is computed with the clock |
| prices | found in all 10 runs, positive, increasing | all | a level further away cannot be cheaper |
| | stable | 10%, or 1 cycle | one cycle is more than 10% of the nearest level's price |
| | peak speed the same for two builds | 3% | the first try differed by 7% |
| known answers | `compute`, `rand-mem`, `sleeper`, `shared1..3`; checkpoints `compute`, `lookup`, `init` | the same label in all 5 runs, with no second cause beside it | each has one known cause |
| | random branches | FRONT-END at least 20% and 4 times that of `compute` | half of them are guessed wrong |
| counts | `rand-mem` L1 misses | 2% of 8 M | 8 M random reads; about 0.1% can hit in the L1 |
| | fp operations of `compute` and `compute-4` | 5% of 80 M and 160 M (twice that if multiply and add are not fused) | 40 M passes x 2 and x 4 |
| two causes of the same size | `border_case.c` takes the same cycles as `compute` | 5% | twice the arithmetic in the same time shows that the wait for results sets the pace. The numbers of both are printed; `compute-4` has no expected label |
| repeatability | `compute`, `rand-mem`, `seq-mem`: every category over 5 runs | 3 points of **running** time | tests how the running time is divided. Largest so far: 0.96 |
| | the same threads: running time | 2% | running time called WAITING, or the reverse, shows here. As for the clock. Largest so far: 0.42% |
| | `sleeper`, `shared1..3` and the checkpoints: every category over 5 runs | 3 points of wall time | the stable values of the first try stayed within this; for the threads, waiting is what they test |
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
| Replay of saved runs with faults put in (`test_acceptance.py`) | PASS: every fault fails the line it should (checks the script, not the harness) |
| Raspberry Pi 5, commit `2541d6d` | **FAIL: 32 of 33 lines passed**, none skipped. `compute` gave 120 M fp operations, 160 M were expected: the harness was right, the expected value was wrong |
| Raspberry Pi 5, commit `2c54a64` | **FAIL: 35 of 36 lines passed**, none skipped. `compute` was labelled COMPUTE / issue in all 5 runs: the counts were right, but two causes had the same size |
| Raspberry Pi 5, commit `d3ab4b0` | **FAIL: 38 of 39 lines passed**, none skipped. `seq-mem` differed by 4.4 points: it had lost its core for 4.68 ms, and the harness reported it correctly |
| Raspberry Pi 5, now | **to be repeated.** The test now has 42 lines |

None of the three runs is counted as a pass, also not the third one replayed with the new check: a replay uses old numbers. The harness is
confirmed on this board only when the whole test passes there. Raw output and analysis:
[`../experiments/raspberry-pi-5/acceptance/`](../experiments/raspberry-pi-5/acceptance/).

| Run | What failed | Decision | Details |
|---|---|---|---|
| first | the compiler had removed one of four chains, so 120 M was the true number of operations | programs corrected; the machine code is checked | [CHANGES.md](../pmu_harness/CHANGES.md#the-first-acceptance-run) |
| second | issue and waiting on results were equal, 50.0% each | `compute` has 2 chains; `border_case.c` keeps 4; labels name close causes together | [CHANGES.md](../pmu_harness/CHANGES.md#the-second-acceptance-run) |
| third | the operating system took the core from `seq-mem` | shares of running time for the threads that should run all the time | [CHANGES.md](../pmu_harness/CHANGES.md#the-third-acceptance-run) |

### A check that was changed after it failed

The third run failed a line, and the line was changed. The reasons, so that this can be judged:
- **Why:** the line tests how the running time is divided. A thread that loses its core for a moment is a fact about the system, not a fault of the harness.
- **What stayed:** the limit of 3 points, and the check on wall time for `sleeper` and `shared1..3`.
- **What was added:** the running time of `compute`, `rand-mem` and `seq-mem` must agree within 2%.
- **What is no longer covered:** how much these three threads wait. It is printed without a limit.
- **How it was tested:** `test_acceptance.py` replays the saved runs with a fault put in; the new lines find it.

A possible next false alarm: WAITING of `shared1..3` differed by up to 2.2 of the allowed 3 points in the third run.

### Predictions

| | Predicted before the run | Measured |
|---|---|---|
| second run, `compute` with 4 chains: stalls | about 56% (pipeline model: no change from 3 chains) or about 47% (scaled with the instructions) | 50.0%; neither was right |
| second run: label | waiting on results, but near the border | issue, in all 5 runs |
| third run, `compute` with 2 chains: stalls | 62.5% (straight line) or 75% (pipeline model) | 74.98 to 74.99%; the line was wrong |
| third run: fp operations, cycles per pass, label | 80 M, 4.00, waiting on results | 80 M, 4.00, waiting on results |
| third run, `compute-4`: fp operations, cycles per pass, stalls | 160 M, 4.00, 50.0% | 160 M, 4.00, 50.00% |

**For the next run** the programs are the same, so the same numbers are expected. In running time, the shares of `compute`, `rand-mem` and `seq-mem` should
differ by at most about 1 point and their running time by less than 0.5%.
