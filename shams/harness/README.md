# Counter-Based Performance Attribution Harness

**Goal:** for any program, on any board, say where the time of every thread, or of any marked part, goes and why.

A small, portable C harness that profiles **how a board runs any program**: for every thread,
what the code did (instructions, loads, stores, arithmetic, branches, cache misses), where
its time went, and why. Time is divided into categories that are the same on every board:

| Category | Sub-categories (where the board can tell them apart) |
|---|---|
| **COMPUTE** | issue, waiting on results |
| **MEMORY** | on-chip (caches), off-chip (main memory) |
| **FRONT-END** | instruction fetch, mispredicted branches, as far as counted events support it |
| **SYSTEM** | page faults, other work of the operating system |
| **WAITING** | preempted (another thread had the core), blocked (sleep, I/O), device |
| **UNEXPLAINED** | time the board's counters cannot attribute |

Every value is marked as measured, an estimate, or not measured on this board. Memory time is given with the least and the
most it can be, because overlapping misses hide part of their latency.
Running the same program on different boards shows how their hardware differs.

Targets: Raspberry Pi 5, Jetson Nano, ESP32-P4, GAP9 (and any Linux machine).

## Folders

| Folder | What is inside | Read it for |
|---|---|---|
| [`literature-review/`](literature-review/) | the review of existing timing tools and the gap they leave | why this harness is needed |
| [`pmu_harness/`](pmu_harness/) | the code: `pmu.c`, `pmu.h`, `pmurun.c`, checkpoints, the validation programs `workload.c`, `demo.c`, `checkpoints_example.c`, `border_case.c`, `fetch_case.c`, microcontroller projects; `README.md` (method, equations, usage), `CODE_WALKTHROUGH.md` (every part of the code explained), `CHANGES.md` (what changed since the first try, and why) | how it works, how to use it |
| [`acceptance/`](acceptance/) | the acceptance test: known programs, PASS or FAIL per line | whether the harness can be trusted on a board |
| [`orbslam3/`](orbslam3/) | ORB-SLAM3 with harness checkpoints: patch, build, dataset, run and analysis scripts | profiling a real SLAM system, per thread and per function |
| [`report/`](report/) | the report (PDF and LaTeX source) | the full academic description, results and analysis |
| [`experiments/`](experiments/) | one folder per board: raw output, conditions, tables, figures, analysis | the results |
| [`reproducibility/`](reproducibility/) | scripts and the exact procedure for every board | repeating any experiment |

## How it works, in short

1. **Test and price the board (once, at start-up):** loops with known behaviour show which counters work, and measure the
   board's "prices": the cost of data from each memory level, alone and overlapped, of a dependent arithmetic result, a
   mispredicted branch and a page fault.
2. **Measure:** on Linux, `pmurun` launches any program unchanged and attaches the hardware
   counters to every thread before its first instruction; **checkpoints**
   (`pmu_start("name")` / `pmu_stop("name")`, `pmu_checkpoint("name")`, C++ `PMU_SCOPE("name")`)
   measure any part of any program, any number of times, on every board; on microcontrollers
   a whole call can run inside `pmu_profile()`.
3. **Explain:** measured stall cycles, counted work x prices and the scheduler's records give the categories, the
   memory range, the hidden latency and the label.

## Quick start (Linux board)

```bash
cd pmu_harness
sudo sysctl kernel.perf_event_paranoid=2
gcc -O2 pmu.c pmurun.c -o pmurun -pthread -lm
gcc -O2 workload.c -o workload -pthread
./pmurun                       # board only: hardware diagnosis
python3 ../acceptance/acceptance.py   # can it be trusted here?
./pmurun ./workload            # or: ./pmurun ./any_program args
gcc -O2 pmu.c checkpoints_example.c -o checkpoints -pthread -lm && ./checkpoints   # checkpoints
```

To record a complete, repeatable experiment (acceptance test, board only, test program, checkpoints):
`bash reproducibility/run_linux.sh <board> 5`.

## Limitation: shared hardware

Counters of private resources (cycles, instructions, L1, private L2, the core's stall cycles)
are measured per thread. A cache shared by several cores (L3 on the Raspberry Pi 5, L2 on the Jetson Nano) and
whole-core counters (ESP32-P4, GAP9) are reported as shared: per-thread values derived from
them are estimates, never measured facts. Details: `pmu_harness/README.md`, "Counter scope".

## Limitation: a cause is not a cure

The shares say what the core was doing, not always what would make the program faster. Evidence: on the Raspberry Pi 5, a loop with 4 chains
of arithmetic spends half of its cycles issuing instructions, but takes exactly as long as with 2 chains. The wait for each chain's
previous result sets the pace ([`pmu_harness/CHANGES.md`](pmu_harness/CHANGES.md#the-second-acceptance-run)).

## What changed since the first try

The [first try](../archived/harness-first-try/) is kept complete: code, results, logs, analysis and proof. Its times, waiting and accuracy were
right; its split of the running time was not.

| We used to | Now we | Because |
|---|---|---|
| scale the count since the start and subtract unsigned numbers | judge each measured window by itself, signed | 50 misses could become 1.8 x 10^19 |
| open 8 counters on 6 places | open groups that fit, one per run | taking turns turns counts into estimates |
| fit all memory prices at once and accept any result | find one level at a time, twice, and refuse nonsense | the same memory cost 0, 111 or 180 cycles in different runs |
| take memory = min(model, all back-end stalls) | give memory as a range below those stalls | arithmetic was labelled MEMORY |
| leave waiting for arithmetic unexplained | name it: COMPUTE / waiting on results | it was 56% of a pure arithmetic thread |
| trust the kernel's list of events | test every counter on loops with known answers | five counters were never used |
| trust the output | run an acceptance test first | complete-looking tables were wrong |
| not count front-end stalls | call them a cause only as far as mispredicts and instruction misses support it | the position of a loop moved 14% of the cycles, in the same time (found by the acceptance test) |
| name one cause, however close the second is | name both when they are within 6 points | a tie was decided by 0.01% of the cycles (found by the acceptance test) |

Every change with its code, before and after: [`pmu_harness/CHANGES.md`](pmu_harness/CHANGES.md).

## What we expect

| Program | Part | Expected | First try said |
|---|---|---|---|
| `workload.c` | `compute` | COMPUTE / waiting on results | STALLED |
| | `rand-mem` | MEMORY / off-chip, the same in every run | STALLED, MEMORY, STALLED |
| | `seq-mem` | COMPUTE / issue, with some MEMORY | COMPUTE / issue |
| | `sleeper`, main | WAITING / blocked | WAITING / blocked |
| | `shared1..3` | WAITING / preempted, 2/3 | WAITING / preempted, 65-66% |
| `checkpoints_example.c` | `init` | SYSTEM / page faults | KERNEL |
| | `compute` | COMPUTE / waiting on results | MEMORY |
| | `lookup` | MEMORY / off-chip | MEMORY |
| ORB-SLAM3 | times, accuracy | as in the first try | `orb-extract` 12.4-14.5 ms, `local-ba` 322 ms, ATE 2.0-3.5 cm |
| | causes | not known in advance; the same in all 5 runs | changed from run to run |

## Results and analysis

**Pending.** On the Raspberry Pi 5 the acceptance test ran five times: 32 of 33 lines passed (a test program was wrong), 35 of 36 (a label was
decided by a tie), 38 of 39 (a check blamed the harness for the operating system), 42 of 42, and 41 of 42 with the same code (the method took front-end stalls for a
cause). The counts were right each time. All four faults are corrected; the test has to be repeated ([`acceptance/`](acceptance/README.md#status)). After it passes and the experiments are done, this section will hold the results, their
analysis, and the comparison with the first try (`reproducibility/compare_tries.py`). The files will be in
[`experiments/raspberry-pi-5/`](experiments/).

## The story so far

| Step | Result | Where |
|---|---|---|
| 1. Literature review | no tool explains time per part of a program on all four boards | [`literature-review/`](literature-review/) |
| 2. Laptop, no counters | threads, preempted / blocked and memory latencies confirmed | [`experiments/laptop/`](experiments/laptop/) |
| 3. First try on the Raspberry Pi 5 | times, waiting and ORB-SLAM3 accuracy good; the split of the running time not reliable | [`../archived/harness-first-try/`](../archived/harness-first-try/) |
| 4. This harness | each error of the first try proved, explained and corrected | [`pmu_harness/CHANGES.md`](pmu_harness/CHANGES.md) |
| 5. Acceptance test on the Raspberry Pi 5 | one pass, then one failure with the same code: **not confirmed**. Each cause found and corrected; **repeat next** | [`acceptance/`](acceptance/) |
| 6. Test programs and ORB-SLAM3 on the Raspberry Pi 5 | after step 5 passes | `experiments/raspberry-pi-5/` |
| 7. Jetson Nano, ESP32-P4, GAP9 | planned | |

**State of the code:** checked on recorded counts, on emulated Arm boards and on x86-64; the acceptance test on the Raspberry Pi 5 has not passed
completely yet.
