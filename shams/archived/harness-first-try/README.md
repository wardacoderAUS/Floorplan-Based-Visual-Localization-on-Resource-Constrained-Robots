# Harness, first try

The first complete version of the harness and everything it produced on the Raspberry Pi 5. It is kept unchanged. Its times,
its thread discovery and its waiting times are correct; its explanation of the *running* time (computation, memory, other
stalls) is not. This page explains what it did, what came out, why some of it looked wrong and compared with what, how we
proved it, and what we changed.

**Do not use this code for new measurements.** The current harness is in [`../../harness/`](../../harness/).

Statements are marked **measured** (read from a raw file or a source file), **proved** (reproduced with the unmodified code),
**inferred** (follows from measurements) or **hypothesis** (not tested).

1. [What is in this folder](#1-what-is-in-this-folder)
2. [Goal and expectations](#2-goal-and-expectations)
3. [How it worked: what was measured, and the rules](#3-how-it-worked-what-was-measured-and-the-rules)
4. [Setup and commands](#4-setup-and-commands)
5. [Results](#5-results)
6. [Which results seem off, and compared with what](#6-which-results-seem-off-and-compared-with-what)
7. [Proof and causes](#7-proof-and-causes)
8. [What we keep, what we change](#8-what-we-keep-what-we-change)

## 1. What is in this folder

| Folder or file | What it is | Origin |
|---|---|---|
| [`harness/`](harness/) | **the whole harness folder as it was**, nothing left out: | unchanged from commit `bb2dddc` |
| - `harness/pmu_harness/` | the code: `pmu.c` (harness), `pmu.h`, `pmurun.c` (launcher), `workload.c`, `checkpoints_example.c`, `demo.c` (test programs), ESP32-P4 and GAP9 projects, method and code walkthrough | |
| - `harness/orbslam3/`, `harness/reproducibility/` | the scripts that built, ran and analysed the experiments | |
| - `harness/report/`, `harness/literature-review/` | the report (PDF and source) and the review, as they were | |
| - `harness/experiments/` | the experiment folders as they were, with the laptop test | |
| [`results/`](results/) | **every result and log of the Raspberry Pi 5 runs**: complete outputs, CSVs, system conditions, all 20 trajectories, tables, figures | the scripts above, on the board |
| [`proof/`](proof/) | two programs that check the results and prove the errors, with their outputs | written afterwards |
| `shams-README-at-that-time.md` | the overview page of that time | commit `bb2dddc` |
| `MANIFEST.sha256` | every file here with its checksum | `../make_manifest.sh` |

Check that everything is there and unchanged:

```bash
bash archived/make_manifest.sh harness-first-try --check                                       # from shams
git diff bb2dddc:shams/harness HEAD:shams/archived/harness-first-try/harness                  # prints nothing
```

**Not recorded at the time**, and therefore not here: the raw counts of the calibration sweep (only the prices and latencies were printed); throttling
during the test programs (the temperature was 49.6 degrees C before and after); the memory page size. The current harness records all three.
What is needed to repeat the runs is known: the harness commit, ORB-SLAM3's commit and the dataset's fingerprint (`results/orbslam3/system.txt`).

## 2. Goal and expectations

**Goal:** for any program on any board, say how the time of every thread, or of any marked part of a program, divides into
causes: computation, memory, other stalls, the operating system, waiting.

The test programs are written so that the right answer is known before the run:

| Program | Part | What it does | Expected |
|---|---|---|---|
| `workload.c` (no harness calls) | `compute` | 40 M passes over four floating-point chains, no memory | COMPUTE |
| | `rand-mem` | 8 M random reads in 64 MB | MEMORY |
| | `seq-mem` | reads the same 64 MB in order, 8 times | MEMORY, mostly hidden |
| | `sleeper` | sleeps 2 ms, 50 times | WAITING / blocked |
| | `shared1..3` | the `compute` work, three threads on one core | WAITING / preempted, 2/3 of the time |
| `checkpoints_example.c` | `init` | fills a new 64 MB table | MEMORY |
| | `compute` | dependent multiplications on two variables | COMPUTE |
| | `lookup` | random reads in the table, 30 calls | MEMORY |
| ORB-SLAM3 (EuRoC MH_01_easy) | 16 functions, 3 threads | a real SLAM system | not known; checkpoints must not change its accuracy or speed |

## 3. How it worked: what was measured, and the rules

**Measured for every thread:** cycles, instructions, L1 / L2 / L3 data-cache misses, back-end stall cycles, branches,
mispredicted branches (hardware counters, Linux `perf_event_open`); running time, time ready but without a core, switches
(Linux scheduler); wall time.

| Step | Rule | Function in `pmu.c` |
|---|---|---|
| choose counters | open an event only if the kernel lists it under `/sys/.../events/` | `arm_has`, `counters_open` |
| read a counter | total since the start x (time enabled / time running), because Linux lets 8 counters take turns on 6 places | `perf_value` |
| count a section | total at the end - total at the start, unsigned | `sub` |
| price of a miss | read chains of 4 KB, 16 KB, ... 64 MB; fit `cycles per read = c0 + p1 L1 + p2 L2 + p3 L3` by least squares; set negative prices to 0 | `fit_costs` |
| MEMORY | `min(p1 L1 + p2 L2 + p3 L3, back-end stall cycles)` | `explain` |
| COMPUTE | instructions / peak instructions per cycle, plus waiting for fp results where fp operations are counted | `explain` |
| STALLED | the remaining cycles | `explain` |
| KERNEL | running time - cycles x length of a cycle | `split_time` |
| WAITING | wall time - running time, split into preempted and blocked by the scheduler's records | `split_time` |
| label | the largest category and its largest part | `label_of` |

The full description is in `harness/pmu_harness/README.md`, the code walkthrough beside it.

## 4. Setup and commands

| Item | Value | Source |
|---|---|---|
| Board | Raspberry Pi 5, 4 x Cortex-A76 at 2.4 GHz; L1 64 KB and L2 512 KB per core, L3 2 MB shared | `results/*/system.txt` |
| Software | Debian 13, kernel 6.18.65, GCC 14.2 | same |
| Conditions | governor `performance`; 49-57 degrees C; `throttled=0x0` (recorded for ORB-SLAM3 only) | same |
| Runs | test programs: 3 each; ORB-SLAM3: 5 per mode; 19 start-ups of the harness in total | `results/` |

```bash
cd shams/harness                       # as it was at commit bb2dddc
sudo sysctl kernel.perf_event_paranoid=2
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
bash reproducibility/run_linux.sh raspberry-pi-5 3
bash orbslam3/run_orbslam3.sh raspberry-pi-5 ~/datasets/MH_01_easy 5
python3 orbslam3/analyse_orbslam3.py <result folder> ~/datasets/MH_01_easy
```

## 5. Results

All numbers are measured. The categories are given as the harness printed them, right or wrong.

### The board (all 19 start-ups)

| Buffer | 4-64 KB | 256 KB | 1 MB | 4 MB | 16 MB | 64 MB |
|---|---:|---:|---:|---:|---:|---:|
| ns per read | 2.1 | 4.6-4.7 | 15.0-15.7 | 66.3-68.9 | 99.7-102.3 | 113.7-114.2 |

| Price of a miss (L1, L2, L3) in cycles | Start-ups |
|---|---:|
| (98 to 175, 0, 0) | 12 |
| (0, 0, 0) | 5 |
| (0, 180.3, 0) | 1 |
| (15.6, 0, 245.1) | 1 |

### Test program (`results/test-programs/2-test-program/`)

| Thread | Time (ms) | COMPUTE | MEMORY | STALLED | KERNEL | WAITING | Label in runs 1 / 2 / 3 | As expected? |
|---|---:|---:|---:|---:|---:|---:|---|---|
| main | 221.6-222.9 | 2 | 0 | 1 | 5 | 92 | WAITING / blocked (3x) | yes |
| `compute` | 67.0-67.1 | 43 | 0 | 56-57 | 0 | 0 | STALLED (3x) | **no** |
| `rand-mem` | 124.4-125.4 | 7 | **0 / 92 / 0** | **92 / 0 / 92** | 0 | 0 | STALLED / MEMORY / STALLED | **1 of 3** |
| `seq-mem` | 98.0-98.1 | 79-80 | 0 / 19 / 0 | 20 / 1 / 21 | 0 | 0 | COMPUTE / issue (3x) | no, see section 7 |
| `sleeper` | 113.1-114.5 | 0 | 0 | 0 | 0 | 99.5 | WAITING / blocked (3x) | yes |
| `shared1..3` | 191.8-199.1 | 15 | 0 | 19-20 | 0 | 65-66 | WAITING / preempted (3x) | yes |

### Checkpoints (`results/test-programs/3-checkpoints/`)

| Section | Time (ms) | COMPUTE | MEMORY | STALLED | KERNEL | Label (3x) | As expected? |
|---|---:|---:|---:|---:|---:|---|---|
| `init` | 16.1-16.7 | 9-11 | 29-30 | 0 | 60-63 | KERNEL | no, see section 7 |
| `compute` | 5.02-5.03 | 21-27 | **66** | 6-12 | 1-2 | **MEMORY / L1 misses** | **no** |
| `lookup` | 0.25-0.26 | 6 | 92 | 0 | 2 | MEMORY / L1 misses | yes |

### ORB-SLAM3 (`results/orbslam3/results.md`: every thread and section)

| Quantity (5 runs per mode) | Whole program | With checkpoints |
|---|---:|---:|
| Trajectory error (ATE), mean (range), cm | 2.84 (2.65-3.52) | 2.59 (2.01-3.13) |
| Frames with a pose | 3638 of 3682 | 3638 of 3682 |
| Mean tracking time per frame, ms | 27.33 | 27.25 (-0.3%) |

| Thread | Section | Calls | ms per call | Total (s) | Label |
|---|---|---:|---:|---:|---|
| Tracking | `frame-total` (contains the next two) | 3682 | 26.88 | 98.97 | COMPUTE / issue |
| | **`orb-extract`** | 3682 | 14.51 | 53.41 | COMPUTE / issue |
| | `track` | 3682 | 11.78 | 43.38 | MEMORY / L1 misses |
| | `track-localmap` (inside `track`) | 3678 | 7.81 | 28.71 | MEMORY / L1 misses |
| | `track-motion` (inside `track`) | 3677 | 2.16 | 7.94 | COMPUTE / issue |
| LocalMapping | **`local-ba`** | 349 | 321.62 | 112.49 | MEMORY / L1 misses |
| | `lm-kf-cull` | 349 | 34.66 | 12.10 | MEMORY / L1 misses |
| | `lm-neighbors` | 350 | 22.74 | 7.95 | MEMORY / L1 misses |
| | `lm-new-points` | 351 | 22.58 | 7.92 | COMPUTE / issue |
| | `lm-process-kf` | 351 | 10.19 | 3.58 | MEMORY / L1 misses |
| LoopClosing | `lc-detect` | 349 | 5.26 | 1.84 | MEMORY / L1 misses |

![Where each section's time went, as printed by the first try](results/orbslam3/fig_sections.png)

*The MEMORY, COMPUTE and STALLED parts of this figure are not reliable (section 6).*

## 6. Which results seem off, and compared with what

No error message appeared. We noticed the errors because results contradicted something we know independently. Each result was
compared with a reference; [`proof/check_results.py`](proof/check_results.py) computes every line from the raw files, and its
output is [`proof/check_results_output.txt`](proof/check_results_output.txt).

**Agree with their reference**

| Result | Reference | Measured |
|---|---|---|
| memory latencies | cache sizes from `lscpu`; 19 repetitions | steps between 64 and 256 KB, 512 KB and 1 MB, 2 and 4 MB; spread at most 5% |
| `shared1..3` waiting | three equal threads on one core each wait 66.7% | 65.1-66.4% |
| `sleeper` waiting | the source code: 50 x 2 ms asleep | 99.5% |
| `rand-mem` L1 misses | the source code: 8.00 M random reads | 7.97-8.01 M |
| ORB-SLAM3 accuracy | the same program without checkpoints | ATE ranges overlap; the same number of frames |

**Seem off**

| # | Result | Reference: what we compare with | Why it cannot be right |
|---|---|---|---|
| 1 | 1.8 x 10^19 misses in a 5 ms section; also impossible instruction and mispredict counts, 9 kinds of rows | a core cannot do more than a few operations per cycle; the section has 11.8 M cycles | 10^12 misses per cycle |
| 2 | a miss costs 0, 111, 175 or 180 cycles, depending on the start-up | the latencies measured in the same start-ups, which did not change | the same memory cannot be free in one start-up and expensive in the next |
| 3 | `rand-mem` is STALLED, MEMORY, STALLED | its source code (only random reads), and the other runs (cycles within 1%) | the same work must get the same answer |
| 4 | LocalMapping's MEMORY: 40.7 / 0 / 0 / 37.0 / 39.7% | five runs of the same program and input, 194.1-194.4 s each | same as 3 |
| 5 | checkpoint `compute` is 66% MEMORY | its source code: two variables, no array | there is no memory access to wait for |
| 6 | thread `compute` is STALLED | its source code: each step needs the previous result; 4.00 cycles per pass in every run | the cause is known, waiting for arithmetic, and the harness does not name it |
| 7 | loads, stores, integer, fp and SIMD operations are empty in all runs | Linux's own event list for the Cortex-A76 contains them | the core can count them |
| 8 | `seq-mem`: 0.50 M L1, 0.19 M L2, 8.2 M L3 misses | a read reaches L3 only after missing L1 and L2 | L3 cannot have more misses than L1 for the program's own reads |
| 9 | one price per miss | a single read from 64 MB takes 274 cycles, but `rand-mem` spends 37 cycles per read | about 7 reads overlap, so misses x price is about 7 times too much |
| 10 | peak speed 2.9 or 3.1 instructions per cycle | it is a property of the core | it cannot depend on the program |

**Found later:** `compute` and `shared1..3` ran three chains, not the four in the source code, and the checkpoint `compute` one operation per pass. The
compiler had removed a chain that starts at 1 and stays 1. The sign was in these results: 5.0 instructions per pass, which is three
multiply-adds and two for the loop. The conclusions above do not change, because the programs still only wait for arithmetic. Details:
[`CHANGES.md`](../../harness/pmu_harness/CHANGES.md#the-first-acceptance-run).

## 7. Proof and causes

[`proof/prove_errors.c`](proof/prove_errors.c) calls the functions of the **unmodified** `pmu.c` with inputs whose right answer is
known. Its output is [`proof/prove_errors_output.txt`](proof/prove_errors_output.txt).

**Counts (1): proved.** A counter has seen 1,000,000 misses while it had the hardware 60% of the time; then it has it all the time
for 5 ms and sees 50 more. `perf_value` returns 1,666,666 before and 1,615,465 after: the scaled total went *down*. `sub`
subtracts unsigned numbers and returns 1.8 x 10^19 instead of 50. The condition for this, counters taking turns, was given: eight
counters were open (measured), and the core is reported to have six places besides the cycle counter.

**Prices (2, 3, 4): proved that it is sufficient, inferred that it happened.** `fit_costs` gives sensible prices for a clean sweep with
the measured latencies: (6.9, 22.5, 218.8). With one to three wrapped windows in the smallest buffers it gives exactly the kinds of
wrong prices seen on the board:

| Wrapped windows in the sweep | Prices from the unmodified code | Seen on the board |
|---|---|---|
| none | (6.9, 22.5, 218.8) | never |
| L2 | (17.0, 0, 232.3) | (15.6, 0, 245.1), once |
| L3 | (0, 225.3, 0) | (0, 180.3, 0), once |
| L2 and L3 | (158.4, 0, 0) | (98 to 175, 0, 0), 12 times |
| L1, L2 and L3 | (0, 0, 0) | (0, 0, 0), 5 times |

The sweep's own counts were not saved, so that this happened on the board is inferred. With the prices of run 1, `split_time` labels
the counts of `rand-mem` STALLED; with those of run 2, MEMORY (proved): the label depended on the start-up, not on the program.

**Arithmetic as MEMORY (5, 6): proved and measured.** The event used as "memory stall cycles" is `STALL_BACKEND` (0x24). The `compute`
thread has 90.0 M such cycles with 186 L1 misses (measured), so the event also counts waiting for arithmetic. MEMORY was the smaller
of this counter and the miss model; with a wrapped count the model is enormous, so MEMORY is simply the counter: 66.6-66.9% of the
cycles are back-end stalls, and MEMORY is 65.5-65.7% of the time. With a correct count the same code says STALLED: even then the
right answer, COMPUTE, does not come out.

**Missing operations (7): measured in the source.** `armv8pmu_event_attr_is_visible` in Linux's `drivers/perf/arm_pmuv3.c` lists only events
below 0x40 and from 0x4000. The operation counters are 0x70-0x75, so `arm_has` rejected them on every core.

**Levels that do not nest (8): hypothesis.** The prefetcher fetches lines ahead; they seem to be counted at L3 but not at L1 and L2. It fits
that only the sequential thread shows this. Not tested.

**Overlap (9): measured.** An out-of-order core waits for several misses at once.

**Peak speed (10): measured.** ORB-SLAM3 compiled `pmu.c` with `-O3 -march=native`, everything else used `-O2`.

**Two expectations were wrong, not the results.** `init` spends about 60% in the kernel because the operating system provides every
page of a new table on first use (inferred from user cycles and running time). `seq-mem` is limited by issuing instructions: only 19% of
its cycles are back-end stalls, because the prefetcher brings the data early.

**Alternatives that we considered and rejected.** *Throttling or heat:* times and latencies repeat within a few percent, and
`throttled=0x0`. *Other programs using the memory:* the 64 MB latency stays within 0.5%. *A broken board or kernel:* long counts agree
with the source code within 1%.

**Not explained.** `orb-extract` runs at one of two speeds, fixed for a whole run: 14.5 ms in runs 1, 3, 4 and 12.4 ms in runs 2, 5, with the
same instructions and mispredicts, and *fewer* back-end stalls in the slow runs (7.3 against 7.9 M). Hypothesis: the placement of code
and data in memory, which changes at every start.

## 8. What we keep, what we change

| Keep as valid | Do not use |
|---|---|
| all times, calls, runs; the ranking of ORB-SLAM3's sections by time | COMPUTE, MEMORY, STALLED shares and labels, for every program |
| preempted / blocked, thread discovery | miss prices, hidden and exposed memory delays |
| memory latencies | misses, instructions and mispredicts of short sections |
| ORB-SLAM3's accuracy and the cost of the checkpoints | |

| # | The first try did | The harness now does |
|---|---|---|
| 1 | scale the total since the start, subtract unsigned | judge each window by itself, signed; report anything unusual |
| 1 | open eight counters on six places | groups that fit; further groups in further runs |
| 2-4 | fit all prices at once, set negative ones to 0 | one level at a time, twice; refuse prices that do not make sense |
| 5, 6, 9 | MEMORY = min(model, all back-end stalls) | MEMORY is a range below the back-end stalls; the rest is waiting on results |
| 7 | trust the kernel's event list | test every event on loops with known answers |
| 8 | charge every miss at every level | charge only the program's own, nested misses |
| 10 | calibration loops in C | in assembly on 64-bit Arm |
| all | no check of the results | an acceptance test with known answers before any experiment |

Details, code locations and tests of each change: [`../../harness/pmu_harness/CHANGES.md`](../../harness/pmu_harness/CHANGES.md).

**How we will know that it worked:** the [acceptance test](../../harness/acceptance/) passes on the Raspberry Pi 5, and the repeated
experiments give the same explanation in every run.

## Sources opened and checked

Linux at commit `f0457033`: `drivers/perf/arm_pmuv3.c` (event list) and `tools/perf/pmu-events/arch/arm64/arm/cortex-a76/*.json` (events of the
core). Everything else on this page comes from the files in this folder.

## Questions this page answers

| Question | Where |
|---|---|
| What did the first try use and measure? | section 3; code in `harness/pmu_harness/` |
| What were the results? | section 5; raw files in `results/` |
| How did we conclude that some are wrong? | section 6: each compared with an independent reference |
| How was it proved? | section 7; `proof/` |
| What changed in the code? | section 8; line by line in [`CHANGES.md`](../../harness/pmu_harness/CHANGES.md) |
| How do both tries compare? | `python3 reproducibility/compare_tries.py ../archived/harness-first-try/results/test-programs experiments/raspberry-pi-5/test-programs` (from `shams/harness`, once the new runs exist) |

**Before this:** [the laptop test](../../harness/experiments/laptop/), without hardware counters. **Next:** [the current harness](../../harness/).
