# What changed since the first try

The first try of the harness ran on the Raspberry Pi 5 and explained part of the time wrongly. Its code, results, logs, analysis and
proof are kept complete in [`archived/harness-first-try/`](../../archived/harness-first-try/). This page is the bridge between the two: for each change,
what we used to do, why it was wrong, what the harness does now, where it is in both codes, and how it is checked.

Line numbers: *before* = `archived/harness-first-try/harness/pmu_harness/pmu.c`, *now* = [`pmu.c`](pmu.c). To see every difference:
`diff ../../archived/harness-first-try/harness/pmu_harness/pmu.c pmu.c` (from this folder). To compare results:
[`../reproducibility/compare_tries.py`](../reproducibility/compare_tries.py).

**State.** The current method was checked on recorded and made-up counts (`tests/`), and the Linux counter code on emulated Cortex-A57
and Cortex-A76 boards (kernels 6.12 and 4.9; the emulator provides cycles and instructions only). **No real board has confirmed it
yet**: [`../acceptance/`](../acceptance/) decides that.

## Overview

| # | We used to | Now we | Before (line) | Now (line) | Checked by |
|---|---|---|---|---|---|
| 1 | scale the total since the start, subtract unsigned | judge each window by itself, signed | `perf_value` 299, `sub` 400 | `sub` 470 | `tests/` windows; acceptance: no wrapped count |
| 2 | open 8 counters on 6 places and let them take turns | open groups that fit, one per run | `counters_open` 343 | `group_open` 416, `plan_passes` 709 | acceptance: no counter took turns |
| 3 | fit all miss prices at once; set negative ones to 0 | find one level at a time, twice; refuse prices that make no sense | `fit_costs` 489 | `solve_levels` 753, `find_prices` 823 | `tests/` prices; acceptance: prices stable |
| 4 | MEMORY = min(misses x price, all back-end stalls) | MEMORY = a range below the back-end stalls | `explain` 664 | `explain` 1093 | `tests/`; acceptance: `rand-mem`, `lookup` |
| 5 | show waiting for arithmetic as STALLED | call the back-end stalls that are not memory *waiting on results* | `explain` 664 | `explain` 1093 | acceptance: `compute` (thread and checkpoint) |
| 6 | open an event if the kernel lists it | test every event on loops with known answers | `arm_has` 306 | `test_one` 658 | acceptance: fp operations |
| 7 | charge every miss at every level | charge only the program's own, nested misses | `explain` 664 | `explain` 1122 | `tests/` `seq-mem` |
| 8 | write calibration loops in C | write them in assembly on 64-bit Arm | `busy_loop` 448 | `busy_loop` 503 | acceptance: peak speed the same |
| 9 | count instruction and data misses of the ESP32-P4 together | keep them apart | `counters_read` (ESP) | `group_read` (ESP) 182 | stand-in headers only |
| 10 | print 0 for what was not measured | print `n/m` | `print_tables` | `NM` | `tests/`: calibration failed |
| 11 | keep only the prices | also save the raw sweep behind them (`PMU_SWEEP`) | - | `save_sweep` 802 | - |
| 12 | trust the output | run an acceptance test before any experiment | - | [`../acceptance/`](../acceptance/) | - |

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
e.lo = least(lo, B); e.hi = least(hi, B); e.mem = (e.lo + e.hi) / 2;  ...  e.res = B - e.mem;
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
| (inside STALLED) | FRONT-END: instruction fetch / mispredicts | a cause of its own |
| KERNEL | SYSTEM: page faults / other | microcontrollers have an RTOS, not a kernel |
| WAITING: preempted / blocked | WAITING: preempted / blocked / device | waits for a GPU, accelerator or DMA, marked by the program |
| STALLED | UNEXPLAINED | says what it is |

**Expectations corrected:** `init` is SYSTEM / page faults, not MEMORY; `seq-mem` is COMPUTE / issue with some MEMORY.

## What did not change

Finding threads (`ptrace`), running / preempted / blocked, checkpoints and their API, the pointer chase, `workload.c`'s work, ORB-SLAM3's 16
sections, the dataset and the way accuracy is computed. These results of the first try can be compared directly.

## Still open

- **`orb-extract` has two speeds**, 14.5 or 12.4 ms, fixed for a whole run, with the same instructions and fewer back-end stalls in the slow runs.
  Hypothesis: placement of code and data in memory. Test: FRONT-END in pass 1, instruction-cache and page-walk counts in the detail passes, and
  runs with `LAYOUT=fixed` ([`../orbslam3/README.md`](../orbslam3/README.md)).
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
