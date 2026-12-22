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
| test programs | floating-point multiplies in the machine code of `workload.c`, `demo.c`, `checkpoints_example.c` | exactly 4, 4 and 3 per pass | the compiler had removed one chain, so the "known" answer was wrong |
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
| Raspberry Pi 5, commit `2541d6d` | **FAIL: 32 of 33 lines passed**, none skipped. `compute` gave 120 M fp operations, 160 M were expected. The harness was right, the expected value was wrong (below) |
| Raspberry Pi 5, corrected test programs | **to be repeated.** The test now has 36 lines |

### The line that failed

The compiler had removed one of the four chains in `workload.c`, because it started at 1 and 1 x 0.9999 + 0.0001 is exactly 1. The program really did
3 x 40 M = 120 M operations, and the harness counted them. The programs were corrected, and the first three lines of the test now check the
machine code. Evidence and changes: [`../pmu_harness/CHANGES.md`](../pmu_harness/CHANGES.md#the-first-acceptance-run).

This run is not counted as a pass. The harness is confirmed on this board only when the whole test passes there.

### What we expect from the repeated run (written before it)

| Line | Expected | Basis |
|---|---|---|
| `compute` fp operations | 160 M | machine code |
| `compute` cycles per pass | about 4.0, as before | each chain waits 4 cycles for its previous result |
| `compute` label | COMPUTE / waiting on results, **but near the border** | below |
| checkpoint `compute` label | COMPUTE / waiting on results | its loop now has 3 fp operations and 5 instructions, as `compute` had when it passed |

The label is *waiting on results* while the core is stalled for more than half of the cycles. With three chains it was stalled for 56.2% (measured). Two
estimates for four chains:
- LLVM's pipeline model of the Neoverse N1, a core closely related to the Cortex-A76 (`llvm-mca` 18), gives the same stalled cycles for three and
  four chains: 50% for both. The model is therefore about 6 points below the measurement, but it predicts no change.
- If the cycles without a stall grew in proportion to the instructions (1.75 x 6 / 5 = 2.1 of 4), it would be about 47%, and the label would be
  *issue*.

If only this label fails, the program lies on the border between two answers; that would not be an error of the harness. A program with fewer chains
would then be the better test. The limit must not be moved to make the line pass.

If a line fails, the harness is not to be used on that board until the cause is known. The folder with the output of
the runs is what is needed to find it.
