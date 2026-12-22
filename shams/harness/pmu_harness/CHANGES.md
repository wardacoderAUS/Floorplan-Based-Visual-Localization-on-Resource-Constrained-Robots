# What changed since the first try

The first try of the harness ran on the Raspberry Pi 5 and explained part of the time wrongly. Its code, results, logs, analysis and
proof are kept complete in [`archived/harness-first-try/`](../../archived/harness-first-try/). This page is the bridge between the two: for each change,
what we used to do, why it was wrong, what the harness does now, where it is in both codes, and how it is checked.

Line numbers: *before* = `archived/harness-first-try/harness/pmu_harness/pmu.c`, *now* = [`pmu.c`](pmu.c). To see every difference:
`diff ../../archived/harness-first-try/harness/pmu_harness/pmu.c pmu.c` (from this folder). To compare results:
[`../reproducibility/compare_tries.py`](../reproducibility/compare_tries.py).

**State.** The current method was checked on recorded and made-up counts (`tests/`), and the Linux counter code on emulated Cortex-A57
and Cortex-A76 boards (kernels 6.12 and 4.9; the emulator provides cycles and instructions only). On the Raspberry Pi 5 the
acceptance test ran five times: four failed by one line, one passed. The counts were right each time. A test program was wrong
([first run](#the-first-acceptance-run)), a label was decided by a tie ([second](#the-second-acceptance-run)), a check blamed the harness for the
operating system ([third](#the-third-acceptance-run)), and the method took a symptom for a cause ([fourth and
fifth](#the-fourth-and-fifth-acceptance-runs)). The raw output is in [`../experiments/raspberry-pi-5/acceptance/`](../experiments/raspberry-pi-5/acceptance/). **The harness counts as confirmed on that board only when the repeated test passes** ([`../acceptance/`](../acceptance/)).

## Overview

| # | We used to | Now we | Before (line) | Now (line) | Checked by |
|---|---|---|---|---|---|
| 1 | scale the total since the start, subtract unsigned | judge each window by itself, signed | `perf_value` 299, `sub` 400 | `sub` 470 | `tests/` windows; acceptance: no wrapped count |
| 2 | open 8 counters on 6 places and let them take turns | open groups that fit, one per run | `counters_open` 343 | `group_open` 416, `plan_passes` 711 | acceptance: no counter took turns |
| 3 | fit all miss prices at once; set negative ones to 0 | find one level at a time, twice; refuse prices that make no sense | `fit_costs` 489 | `solve_levels` 756, `find_prices` 826 | `tests/` prices; acceptance: prices stable |
| 4 | MEMORY = min(misses x price, all back-end stalls) | MEMORY = a range below the back-end stalls | `explain` 664 | `explain` 1129 | `tests/`; acceptance: `rand-mem`, `lookup` |
| 5 | show waiting for arithmetic as STALLED | call the back-end stalls that are not memory *waiting on results* | `explain` 664 | `explain` 1129 | acceptance: `compute` (thread and checkpoint) |
| 6 | open an event if the kernel lists it | test every event on loops with known answers | `arm_has` 306 | `test_one` 660 | acceptance: fp operations |
| 7 | charge every miss at every level | charge only the program's own, nested misses | `explain` 664 | `explain` 1164 | `tests/` `seq-mem` |
| 8 | write calibration loops in C | write them in assembly on 64-bit Arm | `busy_loop` 448 | `busy_loop` 503 | acceptance: peak speed the same |
| 9 | count instruction and data misses of the ESP32-P4 together | keep them apart | `counters_read` (ESP) | `group_read` (ESP) 182 | stand-in headers only |
| 10 | print 0 for what was not measured | print `n/m` | `print_tables` | `NM` | `tests/`: calibration failed |
| 11 | keep only the prices | also save the raw sweep behind them (`PMU_SWEEP`) | - | `save_sweep` 805 | - |
| 12 | trust the output | run an acceptance test before any experiment | - | [`../acceptance/`](../acceptance/) | - |
| 13 | name one cause, however close the second one is | name both when they are within 6 points | - | `label_of` 1275 | `tests/` causes of the same size |
| 14 | not count front-end stalls | call them a cause only as far as counted events support it; the rest may hide a wait for memory | - | `explain` 1129, `causes_load` 1341 | acceptance: loops at other positions, `fetch_case.c`, random branches |

## 1. Counting a section

**We used to** scale the count since the thread started by (time wanted / time counted) at every reading, and subtract two such totals:

```c
return r[2] < r[1] ? (uint64_t)((double)r[0] * r[1] / r[2]) : r[0];       /* perf_value, before */
d.c[k] = (double)(b->c[k] - a->c[k]);                                      /* sub, before        */
```

**The problem:** the scaled total can fall between two readings; the unsigned difference is then about 1.8 x 10^19. Proved with the
unmodified code ([proof](../../archived/harness-first-try/proof/)).

**Now we** subtract the raw counts, signed, and scale only by this window's own times:

```c
if (want > 0 && ran <= 0) { d->lost = 1; return; }            /* never counted: not measured, not 0 */
if (want > 0 && ran < 0.999 * want) { d->mux = 1; scale = want / ran; }
double v = (double)(int64_t)(b->c[k] - a->c[k]);  if (v < 0) d->neg++;  d->c[k] = v * scale;
```

Scaled, lost and backwards windows are printed in the `quality:` line and saved in the CSV; nothing is hidden or clamped.

## 2. Which counters run together

**We used to** open one counter per event, eight in all. The Cortex-A76 has fewer places, so Linux let them take turns and every count
became an estimate. **Now we** find the number of places by trying (`group_size`), and open each thread's counters as one group: Linux
counts all of them or none, and one reading returns all of them for the same instant. Pass 1 holds what divides the time; the instruction
mix, mispredicts, page walks and instruction-cache misses come from further runs (`PMU_PASS=2, 3, ...`). If another program holds counters,
the groups get smaller instead of taking turns (checked on the emulated board).

**What this costs:** one extra run of the program per detail pass, and details that describe another run of the same work.

## 3. The price of memory

**We used to** fit `cycles = c0 + p1 L1 + p2 L2 + p3 L3` over 8 buffer sizes. With clean counts the fit gives usable prices (6.9 / 22.5 /
218.8 cycles). Its weakness is that it accepts anything: with one to three wrapped windows it returns (0, 0, 0), (158, 0, 0), (0, 225, 0) or
(17, 0, 232), the patterns seen on the board, without a warning (proved).

**Now we**
- use 15 sizes, keep the cleanest of three runs per size, and throw away windows that were scaled, lost or went backwards;
- find one level at a time, from the size that uses this level and not the next;
- do the whole sweep twice, and print `CALIBRATION FAILED` and no MEMORY value if the prices do not increase from level to level or differ by
  more than 15%;
- measure **two** prices per level: *alone* (one read at a time, the most it can cost) and *overlapped* (as many reads at once as the core
  allows, the least it costs). One read from main memory costs about 270 cycles alone, but `rand-mem` spends 37 cycles per read.

## 4. and 5. Memory and waiting on results

**We used to** take `MEMORY = min(model, S)`, where `S` was called "memory stall cycles". On the Cortex-A76 it is `STALL_BACKEND`: every wait of
the back end, also for arithmetic.

```c
if (have[STL] && c[STL] < e.mem) e.mem = c[STL];            /* explain, before */
```

**Now we** treat it as what it is, the sum of both waits. The misses give the least and the most that can be memory; the rest is waiting on
results:

```c
e.lo = least(lo, B); e.hi = least(hi, B); e.mem = (e.lo + e.hi) / 2;  ...  e.res = B - e.mem;      /* today with B + Q instead of B: see the fifth run */
```

The range is always printed, and the label says `(uncertain)` if the largest category would change between its two ends. A core that counts
memory stalls separately is used directly.

## 6. Which counters can be trusted

**We used to** ask the kernel's list under `/sys/.../events/`. That list leaves out the event numbers 0x40-0x3FFF on every core, so loads, stores,
integer, fp and SIMD operations were never counted. **Now we** open every event and run it on loops with known answers; the ones that fail are
printed with the reason (`rejected:`).

## 7. Prefetched lines

**We used to** charge each miss at each level. Reading memory in order gives 0.50 / 0.19 / 8.2 M misses at levels 1 / 2 / 3, so most L3 misses
are not the program's own; the likely reason is the prefetcher (hypothesis). **Now we** let the counts nest (what missed level 2 is part of what
missed level 1); the extra lines only raise the upper end of the MEMORY range.

## 8. to 12. Smaller changes

- **Assembly loops:** the peak speed was 2.9 or 3.1 instructions per cycle depending on compiler options. On boards that count stalls it is no
  longer used: issue = cycles without a stall.
- **ESP32-P4:** each core has its own instruction cache, the L1 data cache is shared by both cores; the first try mixed the two and called the
  data cache private. Found in ESP-IDF's `cache_periph.c`, not yet run on the board.
- **Not measured is not zero:** `n/m` in the tables, an empty cell in the CSV.
- **Raw calibration is saved:** the first try did not keep it, so which of its windows went wrong cannot be recovered. Every run now writes
  `sweep*.csv`, and every result folder records the checksums of the code that made it (`code-used.txt`).

## Categories

| First try | Now | Why |
|---|---|---|
| COMPUTE | COMPUTE: issue / waiting on results | arithmetic waits are named on every core |
| MEMORY: L1 / L2 / L3 misses | MEMORY: on-chip / off-chip, with a range | the Jetson Nano has no L3, GAP9 no data cache |
| (inside STALLED) | FRONT-END: instruction fetch / mispredicts | a cause of its own, if events support it |
| KERNEL | SYSTEM: page faults / other | microcontrollers have an RTOS, not a kernel |
| WAITING: preempted / blocked | WAITING: preempted / blocked / device | waits for a GPU, accelerator or DMA, marked by the program |
| STALLED | UNEXPLAINED: front-end stalls without a counted cause / other | says what it is |

**Expectations corrected:** `init` is SYSTEM / page faults, not MEMORY; `seq-mem` is COMPUTE / issue with some MEMORY.

## What did not change

Finding threads (`ptrace`), running / preempted / blocked, checkpoints and their API, the pointer chase, ORB-SLAM3's 16 sections, the dataset and
the way accuracy is computed. These results of the first try can be compared directly. The test programs are the same except for their
arithmetic, explained next.

## The first acceptance run

Raspberry Pi 5, commit `2541d6d`: 32 lines passed, 1 failed, none skipped.

| | |
|---|---|
| **Expected** | `compute`: 160 M floating-point operations (40 M passes x 4 chains) |
| **Measured** | 120 M |
| **Which one is wrong?** | the expected value. **The harness counted correctly** |

**Cause.** Chain `a` started at 1. In `float`, 1 x 0.9999 + 0.0001 is exactly 1, so `a` never changes, and the compiler replaces it by the constant
1. The program does three chains, not the four in its source code.

**How it was found and checked**
- The machine code (GCC 13.3 and 14.2 for 64-bit Arm, `-O1` to `-O3`) has three multiply-adds in the loop. 3 x 40 M = 120 M. With `a = 5` it has four.
- The first try had measured it too: 5.0 instructions per pass, which is three multiply-adds and two for the loop. Nobody compared this number with
  the source code then.
- The same start value was in two more programs. `demo.c` also lost one chain of four. `checkpoints_example.c` kept one operation per pass of three.

**What changed**

| File | Change |
|---|---|
| `workload.c`, `demo.c`, `checkpoints_example.c` | chain `a` starts at 5 |
| `../acceptance/acceptance.py` | before running, counts the multiplies in the machine code of the three programs (4, 4 and 3 per pass). The old sources give 3, 3 and 1, so this check would have found the error |
| `pmu.c`, `fp_chain` (line 524) | starts at 5 too, and the value is kept in its register on RISC-V cores without separate floating-point registers |

**The calibration loop in `pmu.c`** had the same start value. On the Raspberry Pi 5 it was not affected: the 64-bit Arm loop is written in assembly.
On x86-64 and on RISC-V with floating-point registers (ESP32-P4) a barrier prevents the shortcut. On RISC-V without them there was no barrier, and
the whole loop was removed (seen in the machine code of Clang 18, not on a board). The time to wait for a floating-point result would have
been measured on an empty loop there. This is corrected.

The expected value was not changed to 120 M, because the program would then depend on what a compiler happens to remove.

**Effect on the results of the first try: none on its conclusions.** `compute` still has no memory access and still waits for arithmetic, 4.00 cycles
per pass. For the comparison of both tries:

| Per pass | First try | After this correction |
|---|---|---|
| `compute`, `shared1..3` | 3 fp operations, 5 instructions, 4.00 cycles (measured) | 4 fp operations, 6 instructions, 4.00 cycles (measured in the second run); later reduced to 2 and 4 |
| checkpoint `compute` | 1 fp operation, 3 instructions, 4.00 cycles (measured with this program in the first run) | 3 fp operations, 5 instructions; about 4 cycles were expected, **4.38 to 4.46 measured** in the second and third run |

**Lesson:** a program with a known answer is only known after looking at its machine code.

## The second acceptance run

Raspberry Pi 5, commit `2c54a64`: 35 lines passed, 1 failed, none skipped. `compute` now counts 160 M floating-point operations, as expected.

| | |
|---|---|
| **Expected** | `compute`: COMPUTE / waiting on results |
| **Measured** | COMPUTE / issue, in all 5 runs |
| **Which one is wrong?** | the counts are right; **the label was decided by a tie** |

| `compute`, 40 M passes, 5 runs each | instructions per pass | cycles per pass | back-end stalls |
|---|---:|---:|---:|
| `2541d6d`, 3 chains in the machine code | 5.00 | 4.00 | 56.2% (90,003,749 to 90,010,540 of about 160.04 M cycles) |
| `2c54a64`, 4 chains | 6.00 | 4.00 | 50.0% (80,004,872 to 80,014,250 of about 160.04 M cycles) |

**The prediction, checked.** Two estimates were written down before the run, and neither was right. The pipeline model predicted no change, so still
about 56%. Scaling the busy cycles with the instructions predicted 47%. The measurement lies between them.

**What it means**
- One more instruction per pass added 0.25 busy cycles, removed 0.25 stalled cycles, and cost no time. If issuing instructions limited this program,
  20% more of them would have made it slower. The limit is still the 4-cycle wait of each chain for its previous result (inferred from both runs).
- *Issue* and *waiting on results* had the same share. The label compared them and took the larger one, although they differed by less than 0.01% of
  the cycles.

**What changed**

| | We used to | Now we |
|---|---|---|
| Test program | 4 chains in `compute`, `shared1..3` and `demo.c`: two causes of the same size | 2 chains: one clear cause. The 4 chains are kept in [`border_case.c`](border_case.c), whose counts and cycles are checked, and whose label is only printed |
| Label | name the largest cause, always | name every cause within 6 points of the largest: `COMPUTE / waiting on results + issue`, or `COMPUTE / issue and MEMORY / off-chip` |
| `../orbslam3/analyse_orbslam3.py` | took the label most runs had | applies the same rule to the medians, and says how many runs agree if not all do |
| Acceptance test | accepted a label by its beginning | a label with two causes does not pass where one is expected; 4 chains must take the same cycles as 2 |

The 50% border itself was not moved.

**Why 6 points.** The value does not come from this case. The acceptance test allows each share to vary by 3 points between runs of the same program, and
all of these lines passed on the board in the first two runs (the third run is discussed below). If two shares can each vary by 3 points, their difference can vary by 6. Two causes closer
than that could change places in the next run; two causes further apart cannot. The names always appear in the same order, so the label does not depend
on which one was larger in a run. Any margin has an edge of its own: near 6 points, a second name may come and go between runs, but the first
stays.

**Prediction for 2 chains (written before the run).** Busy cycles per pass = 0.25 x instructions + 0.5, the line through the two measurements above. For
4 instructions this gives 1.5 busy cycles of 4, so 62.5% stalled. Two points always fit a line; a third one is available from the first try, whose
checkpoint `compute` had 3 instructions per pass: 68.3 to 68.4% by the line, 66.6 to 66.9% measured (with counters that took turns, so an estimate).
The pipeline model gives 75%. All of them lead to the same label. *Outcome: the line was wrong and the model right, see the third run.*

**Limitation, shown by this case.** Shares of cycles say what the core was doing. They do not always say what would make the program faster: with 4 chains
half of the cycles are *issue*, and removing a quarter of the arithmetic (3 chains) saved no time at all.

## The third acceptance run

Raspberry Pi 5, commit `d3ab4b0`: 38 lines passed, 1 failed, none skipped.

| | |
|---|---|
| **Expected** | `seq-mem`: every category within 3 points of wall time over 5 runs |
| **Measured** | WAITING differed by 4.4 points |
| **Which one is wrong?** | the check. **The harness reported a real event of the operating system** |

**The event** (run 2 of `workload.c`, [`workload2.txt`](../experiments/raspberry-pi-5/acceptance/commit-d3ab4b0/workload2.txt))
- `seq-mem` was ready but had no core for 4.68 ms, against 0.15 to 0.78 ms in all other runs of the three tests, and was switched out by force 32
  times, against 4 to 10 in the other 4 runs (measured).
- Its running time did not change: 97.65 ms, and 97.57 to 97.65 ms over the 5 runs. As shares of the running time, its categories
  differ by 0.11 points (measured).
- `workload.c` has 7 working threads on 4 cores, so the system has to interrupt some of them. Which thread took the core is not known. The three
  shared threads finished 4.0 ms later than their running times add up to, against -1.7 to +0.8 ms in the other runs. This would fit one time slice
  of `seq-mem` on their core (inferred, not shown).

**What changed.** The purpose of this line is to test how the harness divides the time a thread runs, not how the system schedules.

| Threads | We used to | Now we |
|---|---|---|
| `compute`, `rand-mem`, `seq-mem` | allow 3 points of wall time | allow 3 points of **running** time, and add a line: the running time itself within 2%. Their waiting time is printed, without a limit |
| `sleeper`, `shared1..3` | allow 3 points of wall time | the same: waiting is what they test |

**This check was changed after it had failed.** That needs a justification stronger than the wish to pass:
- The limit is still 3 points. What changed is what it is applied to.
- The old and new numbers of all three runs are printed by [`../acceptance/test_acceptance.py`](../acceptance/test_acceptance.py). The largest spread in running
  time is 0.96 points (`rand-mem`), the largest difference of the running time 0.42%.
- The same script puts 12 changes into the saved runs. The 11 faults, such as 4 points of COMPUTE called MEMORY in one run or 2.5 points of
  running time called WAITING, each fail exactly the line that should fail. Losing the core for 20 ms fails none.
- **What it no longer covers:** how much these three threads wait. A fault that adds the same amount to their wall time and to WAITING would pass here.
  `sleeper` and `shared1..3` still check WAITING.
- Repeating the test until it passes would prove nothing, and `run_linux.sh` runs it before every experiment, so such events would also stop valid ones.

**The predictions, checked**

| | Predicted | Measured (5 runs) |
|---|---|---|
| `compute`, 2 chains | 4.00 instructions, 4.00 cycles; stalled 62.5% (straight line) or 75% (pipeline model) | 4.00, 4.00; **74.98 to 74.99%** |
| `compute-4` | 6.00 instructions, 4.00 cycles, 50.0% | 6.00, 4.00, 50.00% |

The straight line was wrong. Its "third point" had only seemed to confirm it. All measurements of these loops on the board:

| Loop | Instructions | Cycles | Stalled | Busy cycles | Straight line | Pipeline model |
|---|---:|---:|---:|---:|---:|---:|
| checkpoint `compute`, first run (1 fp operation) | 3 | 4.00 | 68.75% | 1.25 | 1.25 | - |
| `compute`, 2 chains | 4 | 4.00 | 74.98% | **1.00** | 1.50 | 1.00 |
| `compute`, 3 chains | 5 | 4.00 | 56.2% | 1.75 | 1.75 | 2.00 |
| `compute-4`, 4 chains | 6 | 4.00 | 50.0% | 2.00 | 2.00 | 2.00 |
| checkpoint `compute`, now (3 fp operations) | 5 | 4.38 to 4.46 | 60 to 61% | 1.75 | - | 1.00 of 4.00 |

Four instructions keep the core busy for *less* time than three. The busy cycles therefore do not follow from the number of instructions alone; how
the instructions fall into groups when they are issued may matter (hypothesis, not tested). The pipeline model is right for two of the four
loops it was used for. **Neither replaces a measurement.**

**The margin of 6 points** was derived from the limit of 3 points of wall time, which this run exceeded. It still holds between causes *inside* the running
time: losing the core makes all of them smaller in the same proportion, and in running time no share moved by more than 0.96 points. It does not
cover WAITING against another cause: one event like this can move that difference further. In the third run no expected label was near a tie:
the smallest gap between two categories was 9.3 points (`init`).

**Labels in detail passes.** Passes 2 to 4 do not count what divides the time, yet some rows were labelled, for example `SYSTEM / page faults + other and
WAITING / preempted + blocked` for shares below 1%. They now say `(detail pass)`. The labels of the experiments were not affected: the acceptance test,
`analyse_orbslam3.py` and `compare_tries.py` read labels from pass 1 only (checked in the code).

**Also new:** the acceptance test saves the state of the machine and the checksums of the code with its output. The first three runs did not.

## The fourth and fifth acceptance runs

Raspberry Pi 5, commit `edc8a1f`: the first run passed 42 of 42 lines. The repeat inside `run_linux.sh` passed 41 and failed 1, so no experiment was run.
**One pass and one failure with the same code: the harness is not confirmed.**

| | |
|---|---|
| **Expected** | checkpoint `lookup`: every category within 3 points over 5 runs |
| **Measured** | MEMORY differed by 10.8 points: 67.6% in one run, 77.2 to 78.4% in the others. FRONT-END 23.8% against 13.6 to 14.5%. The time was the same |
| **What was wrong?** | **the method.** It took front-end stalls for a cause |

**How it was noticed.** The failed run led back to the older ones. MEMORY of `lookup` had already dropped from 91 to 92% (first run) to 78% (second to fourth
run), at the same time per call. The test compares runs of one version with each other, so no line had noticed the change between versions.

**Evidence** (60 further runs, raw data and machine code in [`../experiments/raspberry-pi-5/loop-position/`](../experiments/raspberry-pi-5/loop-position/))
- The same source, built so that every loop starts a 64-byte line: front-end stalls 0.0 to 0.1% instead of 13.5 to 14.1%, in the same time (measured).
- In the normal build the last instruction of the loop lies in the next 32-byte block, in the aligned build it does not (machine code).
- Without address randomisation nothing changes (measured).
- The misses of `lookup`, each at its **lowest** price, need 90 to 96% of the cycles in all 85 saved runs, whatever the position. In the normal build only 79 to 80%
  of the cycles are back-end stalls. So a part of the memory wait is counted at the front end (inferred).

**Why.** The front-end counter counts cycles in which no instruction had arrived. While the core waits for memory anyway, such a gap costs nothing. It is a
symptom, and it needs evidence before it is called a cause.

**What changed**

| | We used to | Now we |
|---|---|---|
| FRONT-END | all front-end stalls | at most what the counted mispredicts, instruction-cache misses and instruction page walks can cost. These events do not fit into pass 1. The detail passes run first and count them; pass 1 reads them as events per instruction, for the same thread and section (`PMU_CAUSES`). Without them FRONT-END is `n/m` |
| MEMORY | a range below the back-end stalls | a range below the back-end stalls **plus** the front-end stalls without a counted cause |
| The rest | - | UNEXPLAINED / front-end stalls: shown on its own, not hidden. The label says `(depends on front-end stalls)` if these could change it |
| Price of an instruction miss | that of a data miss | measured: jumps through 256 KB of code against 16 KB |
| Raw counter | in the CSV | still in the CSV (`stall-frontend`), and two new columns: `backend_stall_pct`, `fe_no_cause_pct` |

```c
double top = B + Q;                                  /* Q: front-end stalls without a counted cause */
e.lo = least(lo, top); e.hi = least(hi, top); e.mem = (e.lo + e.hi) / 2;
```

**MEMORY no longer depends on where a wait is counted:** a cycle that moves from the back-end counter to the front-end counter leaves `B + Q` unchanged. This does
not hold for *waiting on results*, for which there is no count that could prove it; such cycles become UNEXPLAINED, and the output says so.

**Effect on the saved runs** (same counts, current method; [`compare_methods.py`](../experiments/raspberry-pi-5/loop-position/compare_methods.py))

| | Before | Now |
|---|---:|---:|
| MEMORY of `lookup`, all 85 runs | 67.6 to 91.9% | 89.9 to 92.2% |
| the failed run | 67.6% | 91.0% |
| every other row of both runs | | no label changed, MEMORY by at most 0.5 points |

The method was corrected after these runs had been seen. They show that it explains them; only new measurements can show that it is right.

**New lines in the test**, so that such a change is noticed and the correction cannot go too far
- `workload.c` and `checkpoints_example.c` are also built with aligned loops. If the time is the same, the label must be the same and the shares must agree within
  3 points. If the *time* changes (by more than 2%), the position is a real cause for that program, its shares may differ, and the line is skipped with a note.
- [`fetch_case.c`](fetch_case.c) calls 4096 functions spread over 256 KB of code: it must be FRONT-END / instruction fetch. Random branches must keep at least 20%
  FRONT-END, now proved by their mispredicts.
- `test_acceptance.py` puts the old division of `lookup` and a correction that removes FRONT-END into the saved runs: the right lines fail.

**Rejected:** a higher limit, because 10 points can change the label of another program; and aligned loops everywhere, because the harness must explain programs as
they are built.

**What the combination assumes.** The events come from another run of the same program, scaled by instructions. For a program that does different work in each run
they are an estimate.

## Still open

- **`orb-extract` has two speeds**, 14.5 or 12.4 ms, fixed for a whole run, with the same instructions and fewer back-end stalls in the slow runs.
  The effect seen in `lookup` cannot be the reason as it stands: it did not change the time, and the position of a loop inside a 32-byte block is the
  same in every run of one program, because randomisation moves whole pages. What can differ between runs is *which* pages are used: they decide where
  code and data lie in the caches and in the tables of the branch predictor (hypothesis). Test and what is recorded for it:
  [`../orbslam3/README.md`](../orbslam3/README.md#test-does-memory-layout-change-the-speed).
- **One run of `lookup` with 24% front-end stalls** instead of 14%, 1 of 60 runs of that build. It no longer changes the explanation, but its reason is unknown.
- **Work thrown away after a mispredict** is counted as issue. In random branches FRONT-END therefore shows only the stalls, and COMPUTE / issue
  contains instructions that were issued in vain (inferred from what the counters count).
- **Prefetching** (7) is a hypothesis; the acceptance test prints the counts to compare.
- **Address translation:** at 16-64 MB most random reads also need a page-table walk, so the main-memory price includes it. A detail pass counts
  the walks and gives the most they can cost.

## Sources opened and checked

- Linux at commit `f0457033`: `drivers/perf/arm_pmuv3.c`, `include/linux/perf/arm_pmuv3.h`,
  `tools/perf/pmu-events/arch/arm64/arm/cortex-a76/` and `cortex-a57-a72/` (`*.json`).
- ESP-IDF at commit `910013c2`: `components/esp_hal_cache/esp32p4/cache_periph.c`, `components/esp_hw_support/include/esp_cache_cnt.h`.
- PULP SDK at commit `783f3420`: `rtos/pmsis/pmsis_api/include/pmsis/chips/vega/perf.h` (event names used for GAP9; GAP9's own SDK was not
  accessible).
- libpfm manual page `libpfm_arm_ac57`: the Cortex-A57 has 6 counters.
