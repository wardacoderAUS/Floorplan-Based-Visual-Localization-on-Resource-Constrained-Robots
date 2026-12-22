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

It makes 5 runs each of `workload.c`, `checkpoints_example.c` and `border_case.c`, one of `demo.c`, one of `workload.c` and `border_case.c` per detail pass, and
two board-only runs of a build with other compiler options. Everything printed is kept in the output folder.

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
| Made-up correct answers | PASS on every line (checks the script, not the harness). With 4 chains in `compute`, a second cause beside MEMORY, or a slower `border_case.c`, the right line fails |
| Raspberry Pi 5, commit `2541d6d` | **FAIL: 32 of 33 lines passed**, none skipped. `compute` gave 120 M fp operations, 160 M were expected: the harness was right, the expected value was wrong |
| Raspberry Pi 5, commit `2c54a64` | **FAIL: 35 of 36 lines passed**, none skipped. `compute` was labelled COMPUTE / issue in all 5 runs: the counts were right, but two causes had the same size |
| Raspberry Pi 5, now | **to be repeated.** The test now has 39 lines |

Neither run is counted as a pass. The harness is confirmed on this board only when the whole test passes there.

### First run: a wrong expected value

The compiler had removed one of the four chains in `workload.c`, because it started at 1 and 1 x 0.9999 + 0.0001 is exactly 1. The program really did
3 x 40 M = 120 M operations, and the harness counted them. The programs were corrected, and the first lines of the test now check the machine
code. Details: [`../pmu_harness/CHANGES.md`](../pmu_harness/CHANGES.md#the-first-acceptance-run).

### Second run: a tie

| `compute` with 4 chains | Predicted before the run | Measured |
|---|---|---|
| fp operations | 160 M | 160 M |
| cycles per pass | about 4.0 | 4.00 |
| back-end stalls | about 56% (pipeline model: no change from 3 chains) or about 47% (scaled with the instructions) | 50.0%; neither estimate was right |
| label | waiting on results, but near the border | issue, in all 5 runs |

**Decision:** the border was not moved. `compute` got 2 chains, which have one clear cause. The 4 chains became `border_case.c`, a program without an
expected label. Labels now name both causes when they are within 6 points. Reasons and evidence:
[`../pmu_harness/CHANGES.md`](../pmu_harness/CHANGES.md#the-second-acceptance-run).

### What we expect from the next run (written before it)

| Program | fp operations | instructions per pass | cycles per pass | back-end stalls | Label |
|---|---:|---:|---:|---:|---|
| `compute`, 2 chains | 80 M | 4.00 | 4.00 | 62.5% | COMPUTE / waiting on results |
| `compute-4`, 4 chains | 160 M | 6.00 | 4.00 | 50.0% | COMPUTE / waiting on results + issue (printed, not checked) |

Operations and instructions come from the machine code. The cycles are those of 3 and 4 chains. The stalls of `compute-4` were measured; those of
`compute` are an extrapolation: busy cycles per pass = 0.25 x instructions + 0.5, a line through only two measurements. LLVM's model of a closely
related core gives 75%, with the same label.

The new rule is stricter for the other programs too: a label that names two causes fails where one is expected. How far apart the two largest causes are
in `rand-mem`, `lookup` and `init` is in the output of the runs on the board, which was not available when this was written. If one of
them now names two causes, that is a finding about the program and has to be explained, not a reason to change the margin.
