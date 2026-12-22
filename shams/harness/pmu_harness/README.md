# Counter-Based Performance Attribution Harness: the code

This folder holds the source code and its documentation. The report is in `../report`,
the experiments and their results in `../experiments`, and the exact procedure to repeat
them in `../reproducibility`.

We built a small, portable C harness that profiles **how a board runs any program**: for
every thread, what the code did (instructions, loads, stores, arithmetic, branches, cache
misses), where its time went (computation, memory, front end, the operating system, waiting),
how much memory latency was hidden by overlap, and a label that names the main cause. The output has the same categories on every board, so running the same program
on different boards shows how their hardware differs.

Targets: Raspberry Pi 5, Jetson Nano, ESP32-P4, GAP9, and any other Linux machine.

**Before this.** The [first try](../../archived/harness-first-try/) ran on the Raspberry Pi 5, and its split of the running time was not reliable. It is kept complete
in the archive; [`CHANGES.md`](CHANGES.md) says what we used to do, what we do now and why. **No result of this code counts until the acceptance test
([`../acceptance/`](../acceptance/)) has passed on the board.**

---

## Goal

When the same program runs on different boards, it slows down for different reasons: one
board is limited by arithmetic, another by slow external memory, another by a small cache or
by the scheduler sharing a core. A run time alone cannot tell these apart. The tools we
reviewed either report times without causes, or explain causes but are tied to one platform,
add large overhead, or need the program analysed beforehand.

This harness:

- works with **any program, unchanged**: on Linux it launches the program and finds every
  thread by itself; on microcontrollers the code is compiled with it and run in one call;
- works on **any board**, using the most detail each board's counters can provide;
- explains, **for every thread**, what the code did and where its time went, separating
  **visible** delays (the core stopped, or the thread was not running) from **hidden** ones
  (memory latency covered by other work);
- uses **categories that are the same on every board** (COMPUTE, MEMORY, FRONT-END, SYSTEM,
  WAITING, UNEXPLAINED), with **sub-categories** where a board can tell them apart;
- says for every value whether it is **measured**, an **estimate** (`~`), or **not measured** (`n/m`).

---

## How to use it

| Way | Program changes | Boards | Result |
|---|---|---|---|
| **Board only**: `./pmurun` | no program | Linux (Pi 5, Jetson) | the hardware diagnosis: which counters work, prices, memory levels, counter scope |
| **Run mode**: `./pmurun ./program args` | none | Linux (Pi 5, Jetson) | every thread, from its first instruction to its exit |
| **Checkpoints**: `pmu_start("name")` / `pmu_stop("name")`, `pmu_checkpoint("name")`, C++ `PMU_SCOPE("name")` | add one line per part | all | each part (function, stage, chunk) of each thread, every run added up |
| **Profile one call**: `pmu_profile("name", fn)` | compile with the harness | all (the way to profile any code on ESP32-P4, GAP9) | the whole call; every task that used the core |

### Checkpoints: diagnose each part of a program

A whole-program profile says which **thread** is slow; checkpoints say which **part** of it
is slow and why. Any part of any program can be measured by adding calls around it:

```c
#include "pmu.h"

pmu_start("load-map");   load_map();   pmu_stop("load-map");      /* one named section */

pmu_checkpoint("init");                 /* consecutive parts: each checkpoint ends the previous one */
build_tables();
pmu_checkpoint("compute");
run_filter();
pmu_checkpoint(NULL);                   /* end the last part */
```

```cpp
void Tracking::Track() { PMU_SCOPE("track"); ... }     /* C++: the whole function, one line */
```

- **Any place, any number of times.** A section can be started and stopped as often as
  needed (every frame, every call of a function); each run is added to its totals and the
  report shows the **average per run** and the number of runs.
- **Nesting** is allowed (`frame-total` containing `orb-extract` and `track`); an outer
  section's time includes its inner sections.
- **Per thread.** Each thread keeps its own sections; `pmu_thread("name")` names a thread
  in the report (otherwise `threadN`).
- **No set-up needed.** The first call runs the hardware sweep (or call `pmu_init()` early,
  before the program's threads start, so the sweep is not inside a section). On Linux the
  report is printed when the program exits; `pmu_report()` prints it at any time.
- `PMU_CSV=file.csv` also saves one CSV line per thread and section (empty cell = not measured).
- `PMU_SWEEP=file.csv` saves the raw calibration behind the prices (cycles and misses per read for every buffer size).
- `PMU_PASS=2` (3, ...) counts the next group of counters instead of the first (see "Passes").
- `PMU_CAUSES=pass2.csv:pass4.csv` gives pass 1 the front-end events that the detail passes of the same program counted (see "FRONT-END").
- `PMU_MAPS=file` saves where the program, its libraries, heap and stacks lay in memory (checkpoints only).
- A section whose name starts with `device:` marks a wait for a GPU, accelerator or DMA transfer. Its time is
  reported as WAITING / device, also if the program polls instead of sleeping.
- `PMU_OFF=1` switches every checkpoint off at run time, so one build serves both the
  whole-program and the checkpoint experiments. `PMU_WHO=0` skips the "who used the core"
  table, which reads every thread's clock at each checkpoint (less overhead in programs with
  many short sections).
- Cost: each checkpoint takes four system calls on Linux (all counters are read by one of them); sections of
  only a few microseconds should be grouped into a larger one.

Example: `checkpoints_example.c` (an `init` that touches new
memory, an arithmetic `compute`, and a `lookup` called 30 times). ORB-SLAM3 with checkpoints: `../orbslam3`.

---

## How it works

### 1. Test the counters (at start-up)

Which counters exist, and whether they count what their name says, differs between cores. Every counter is opened and
run on loops whose answer is known; only those that pass are used, the others are printed with the reason.

| Counter | Must stay near 0 | Must move |
|---|---|---|
| L1, L2, L3 misses | loop of additions | random reads in 64 MB (at least 0.5 per read) |
| back-end stalls | loop of additions | random reads in 64 MB (at least half of the cycles) |
| memory stalls | loop of additions **and** a chain of fp operations | random reads |
| front-end stalls, mispredicts | easy branches | random branches |
| fp, SIMD, load, store, integer, branch operations | loops without them | loops with a known number |
| page walks, instruction misses | loop of additions | data / code spread over more pages / lines than the core can hold |

The number of counters that can run at once is found by trying (`counters: cycles + 6 at a time`).

### 2. Passes: groups of counters that fit

A core has few counters. The first try asked for more and let Linux take turns, which made the counts estimates.
Now the counters of a thread are opened as **one group that fits**: they always count together, for the same instants.

- **Pass 1** (default) holds what splits the time: L1, L2, L3 misses, back-end stalls, front-end stalls, instructions.
  On cores without stall counters: instructions, misses, mispredicts, fp and SIMD operations.
- **Passes 2, 3, ...** add details, each in a separate run of the program: mispredicts, instruction mix, page walks,
  instruction-cache misses. The harness prints how many there are (`pass: 1 of 4`).
- GAP9 counts one event at a time; `pmu_profile()` runs the program once per event and joins the counts.

### 3. Prices

| Price | How it is measured |
|---|---|
| length of a cycle, peak instructions per cycle | loop of independent additions |
| waiting for an fp result | chain of dependent multiply-adds |
| an instruction-cache miss | jumps through 256 KB of code, minus jumps through 16 KB |
| mispredicted branch | the same loop with random and with easy branches |
| page fault | first use of 64 MB of new memory (Linux) |
| page-table walk | the same lines side by side, and one per page |
| **data from each level, alone** | random pointer chase: one access at a time, the most an access can cost |
| **data from each level, overlapped** | independent random reads, as many at once as the core allows: the least it costs |

The two level prices are found **one level at a time**. For each level the sweep (4 KB to 64 MB, every power of two)
has a buffer size at which that level is used and the next one is not; the cycles left after the nearer levels are its
price. The whole sweep is done twice. If a level cannot be isolated, if the prices do not increase from level to level,
or if the two sweeps differ by more than 15%, the harness prints `CALIBRATION FAILED` and no MEMORY value.

On 64-bit Arm the loops that set prices are assembly, so they do not depend on compiler options.

### 4. Measure

- **Run mode (Linux).** `pmurun` starts the program under `ptrace`. Linux stops every new thread before its first
  instruction; the harness attaches that thread's counters, then lets it run. When a thread exits, the harness reads its
  counters, its running time, how long it waited to run (`/proc/<pid>/task/<tid>/schedstat`), its page faults and how
  often it was switched out.
- **Checkpoints, one call (all boards).** Counters and clocks are read before and after; the cost of reading them lies
  outside the counted window. On microcontrollers every task's running time comes from FreeRTOS.
- **Each window is judged by itself.** If the counters ran only part of a window, that window is scaled and reported as
  *scaled*; if they never ran, as *lost*; a count that went backwards, as *backwards*. The `quality:` line shows all
  three, and whether the clock speed has changed since the prices were measured (SYSTEM depends on it).

### 5. Explain

Every moment of a thread's time gets exactly one category, found by asking in this order:

| Question | Category | Sub-categories |
|---|---|---|
| is the thread off the core? | **WAITING** | preempted (ready, another thread had the core) / blocked (sleep, I/O, locks) / device |
| is the operating system working for it? | **SYSTEM** | page faults / other (system calls, interrupts) |
| are instructions being issued? | **COMPUTE** | issue |
| has the next instruction not arrived, and was the reason counted? | **FRONT-END** | instruction fetch / mispredicts |
| is it waiting for data? | **MEMORY** | on-chip (caches) / off-chip (main memory) |
| is it waiting for an earlier result or a busy unit? | **COMPUTE** | waiting on results |
| none of these, or can the board not tell? | **UNEXPLAINED** | front-end stalls without a counted cause / other |

The four pipeline questions are the ones of the top-down method used by Intel and Arm (retiring, front end, bad
speculation, back end); MEMORY and "waiting on results" divide its back-end part, and SYSTEM and WAITING add the time
outside the program's own code. The rows of a table add up to 100%.

With `C` cycles, `F` front-end stalls and `B` back-end stalls (cores that count them):

$$C_{issue} = C - F - B \qquad C_{memory} + C_{results} + Q = B + Q_0$$

**FRONT-END.** `F` counts cycles in which no instruction had arrived. That is a symptom: while the core waits for memory anyway, a gap in the supply of
instructions costs nothing. How many such gaps are counted depends on where the compiler put the loop
([`../experiments/raspberry-pi-5/loop-position/`](../experiments/raspberry-pi-5/loop-position/)). FRONT-END is therefore only what counted events can cost, with `r` events
per instruction, `I` instructions and `p` the price of one event:

$$C_{frontend} = \min\big(F,\ I\,(r_{mispredict}\, p_{mispredict} + r_{imiss}\, p_{imiss} + r_{iwalk}\, p_{walk})\big) \qquad Q_0 = F - C_{frontend}$$

The events do not fit into pass 1. Run the detail passes first and give their CSVs to pass 1; the events are then matched by thread and section:

```bash
for p in 2 3 4; do PMU_PASS=$p PMU_CSV=pass$p.csv ./pmurun ./program; done
PMU_CAUSES=pass2.csv:pass3.csv:pass4.csv PMU_CSV=run1.csv ./pmurun ./program
```

Without `PMU_CAUSES`, FRONT-END is `n/m`. `Q_0` may hide a wait for memory, so it is added to the ceiling of MEMORY; what MEMORY does not take, `Q`, is UNEXPLAINED / front-end
stalls. If it could change the label, the label says `(depends on front-end stalls)`. The scripts in `../reproducibility/` and `../orbslam3/` do all of this.

**MEMORY.** Misses are named by where the data came from: `n_1 = M_1 - M_2`, `n_2 = M_2 - M_3`, `n_3 = M_3`, with
`M_{k+1}` limited to `M_k` (what missed level 2 is part of what missed level 1). Lines beyond that, `X`, were fetched
ahead by the prefetcher. With the prices alone `a_k` and overlapped `o_k`:

$$C_{lo} = \min\Big(\sum_k n_k o_k,\ B + Q_0\Big) \qquad C_{hi} = \min\Big(\sum_k n_k a_k + X o_3,\ B + Q_0\Big) \qquad C_{memory} = \frac{C_{lo} + C_{hi}}{2}$$

The range is always printed. A narrow range means the answer is sure; if a category that the label does not name would be
the largest at one of its ends, the label says `(uncertain)`. Cores that count memory stalls separately (`STALL_BACKEND_MEM`) need no range.

**Cores without stall counters** (Cortex-A57, ESP32-P4): issue is `instructions / peak`, and the rest is shared between
MEMORY, waiting on results (fp and SIMD operations x their wait) and FRONT-END (mispredicts and instruction misses x
prices). If these demands exceed the time left, each keeps its proportion; if they fall short, the remainder is
UNEXPLAINED. All of these are estimates.

**Time.** With `tau` the length of a cycle: `T_user = tau C`, `SYSTEM = T_run - T_user`, `WAITING = T_wall - T_run`.

**Label.** The largest category and its largest sub-category. Every other one within 6 points of the largest is named too: each share may vary by 3
points between runs, so the order of two closer shares could change with the run. Two names mean *too close to order*. When the operating system takes the core
away for a moment, WAITING can change by more than that. Detail passes do not divide the time and give no label.

**What a share does not say.** Shares of cycles show what the core was doing, not always what would make the program faster. With 4 chains of
arithmetic, the Cortex-A76 issues instructions in half of the cycles, yet a pass takes the same 4 cycles as with 2 chains: the wait for the
previous result sets the pace ([`CHANGES.md`](CHANGES.md#the-second-acceptance-run)). To find out what limits a program, change it and measure again.

**Hidden latency** = every miss at its price alone, minus the upper end of the MEMORY range: the part that certainly cost
nothing, because misses overlapped each other or other work.

### Output

1. **what the code did**: instructions, IPC, operations as % of instructions, misses and mispredicts per 1000 instructions;
2. **categories** as % of the wall time, with the label: largest category / largest sub-category, or both names when two are within 6 points (`COMPUTE / waiting on results + issue`; `COMPUTE / issue and MEMORY / off-chip`);
3. **sub-categories** and the memory range;
4. **delays** in ms: memory alone / exposed / hidden, preempted, blocked, switches, page faults;
5. **quality** of the counts.

Column names with `~` are estimates on this board; `n/m` is not measured, and its time is then inside another column.
Detail passes print table 1 and the front-end details. Run mode adds an `ALL` row (the program's threads added up);
threads with the same name get their thread id added (`name:tid`). Checkpoints add, for the thread that called
`pmu_init`, **who used the core** during each section.

### Counter scope: shared hardware

Not every hardware counter belongs to one thread. The harness reports, at start-up, which
values are **measured per thread** and which can only be **estimated** per thread:

| Scope | Boards | Per thread |
|---|---|---|
| Counter saved and restored with the thread (Linux `perf` per-thread counters: cycles, instructions, the core's own cache refills, stall cycles) | Pi 5, Jetson | **measured** |
| Private cache (L1; L2 on the Cortex-A76) | Pi 5, Jetson | **measured**: only this thread's accesses use it while it runs |
| Cache shared by several cores (Pi 5: L3; Jetson Nano: L2; named in the `scope:` line) | Pi 5, Jetson | the thread's **own misses are measured**, but how many of them are caused by other threads evicting its data cannot be separated: that part is an **estimate** |
| Counter of the whole core (counts every task on the core) | ESP32-P4 (cycles, instructions, cache counters), GAP9 | **estimated**: per-task values are the core's counts during the section, split by each task's running time from FreeRTOS |

Cache sharing is read from `/sys/devices/system/cpu/cpu0/cache/index*/shared_cpu_list` on
Linux and is fixed in the code for the ESP32-P4 (the L1 data cache and the L2 cache serve both cores). Locking the cache
or the core so that only one thread runs was rejected: it slows the program and changes the
very behaviour being measured, and most boards give no control over the shared hardware.

---

## What each board can tell

| | Raspberry Pi 5 | Jetson Nano | ESP32-P4 | GAP9 (main core) |
|---|---|---|---|---|
| Core | Cortex-A76, out-of-order | Cortex-A57, out-of-order | RISC-V, in-order | RISC-V, in-order |
| Counters at once | cycles + 6 | cycles + 6 | all | cycles + 1 (one run per event) |
| COMPUTE | issue measured, results estimate | estimate | estimate | issue estimate, load waits measured |
| MEMORY | estimate with a range | estimate with a range | estimate | n/m (no data cache) |
| FRONT-END | stalls measured, causes estimated | mispredicts, estimate | instruction misses, estimate | fetch waits measured |
| SYSTEM | measured | measured | n/m | n/m |
| WAITING | preempted / blocked, measured | preempted / blocked, measured | measured per task | measured (core asleep) |

This is what the event lists promise; the acceptance test shows what is true on the board. The harness also uses
`STALL_BACKEND_MEM` where a core has it (for example the Cortex-A78AE); MEMORY is then measured.

Arm event numbers (Linux): L1D refill `0x03`, L2D refill `0x17`, L3D refill `0x2A`, `STALL_FRONTEND 0x23`,
`STALL_BACKEND 0x24`, `STALL_BACKEND_MEM 0x4005`, `BR_MIS_PRED 0x10`, `BR_RETIRED 0x21`, `LD_SPEC 0x70`, `ST_SPEC 0x71`,
`DP_SPEC 0x73`, `ASE_SPEC 0x74`, `VFP_SPEC 0x75`, `DTLB_WALK 0x34`, `ITLB_WALK 0x35`, L1I refill `0x01`. Sources: `CHANGES.md`.

**What no counter shows.** A program that waits by spinning (on a lock, or polling a device) is executing instructions, so
it looks like COMPUTE; only a checkpoint around the wait can reveal it.

---

## Why it generalizes

- **Any code:** the program is never inspected or changed. In run mode the harness finds
  every thread itself; expected time comes only from work the hardware counted.
- **Any hardware:** `pmu.c` has a small platform layer (counters, clocks, threads, memory
  regions), chosen automatically at compile time, and a method that is identical everywhere.
- **Same categories everywhere, detail where available:** the six categories exist on every
  board; how well each is known is stated (measured, estimate, `n/m`).
- **In-order and out-of-order cores:** each level has a price alone and a price overlapped, both measured. On an in-order
  core they are nearly equal, so the range closes by itself.
- **Every counter is tested at start-up** on loops with known answers; one that fails is not used, and the reason is
  printed. The output says less rather than something wrong.
- **Prices are measured** on the board, never taken from a datasheet.
- **Memory probed by kind and size:** caches by working-set size on Linux; TCM / SRAM / PSRAM / L2 measured separately on microcontrollers.
- **Tiers need no counters**, so even a counter-less board shows its memory structure.
- 32-bit counter wrap-around, counters held by another program and small memories are handled.

---

## Validation workloads

**`workload.c`: an ordinary multi-threaded program with no harness calls.** The harness has
to find its threads and explain them. Each thread has one known personality:

| Thread | What it does | Expected label |
|---|---|---|
| `compute` | floating-point arithmetic in registers: 2 independent chains | COMPUTE / waiting on results |
| `rand-mem` | reads a large buffer (64 MB on Linux, 4 MB PSRAM on ESP32-P4) at random positions | MEMORY / off-chip |
| `seq-mem` | reads the same buffer in order | COMPUTE / issue, with some MEMORY: the prefetcher brings the data early |
| `sleeper` | sleeps 2 ms, then a little work, 50 times | WAITING / blocked |
| `shared1..3` | the compute work, all three forced onto one core | WAITING / preempted (about 2/3 each) |
| main thread | starts the threads and waits | WAITING / blocked |

**`demo.c`: checkpoints with known answers** (`wait`, `compute`, `seq-mem`, `rand-mem`, `branchy` = random branches,
`shared-cpu`), which also exercises per-thread section tables (`comp-work` in two competitor threads) and the "who used
the core" table.

**`checkpoints_example.c`: checkpoints in an ordinary program** (`init` = SYSTEM / page faults, `compute` = COMPUTE /
waiting on results, `lookup` = MEMORY / off-chip, called 30 times).

**`border_case.c`: two causes of the same size.** One thread, `compute-4`, with 4 chains instead of 2. On the Raspberry Pi 5 *issue* and *waiting on
results* are equal, so it has no expected label; its counts and cycles are checked.

**`fetch_case.c`: a real front-end cause.** One thread, `fetch`, calls 4096 small functions spread over 256 KB of code. Expected: FRONT-END / instruction fetch.

`../acceptance/` runs all five on the board and checks the answers; `tests/` checks the method without a board.

---

## Files

| File | Purpose |
|---|---|
| `pmu.h` | the API (checkpoints, run mode, C++ `PMU_SCOPE`) |
| `pmu.c` | board layer, counter tests, passes, prices, measurement, explanation, run mode |
| `pmurun.c` | the `pmurun` launcher (Linux): board only, or a program |
| `workload.c` | validation program with no harness calls |
| `border_case.c` | two causes of the same size: counts and cycles are checked, no expected label |
| `fetch_case.c` | instruction-cache misses: FRONT-END / instruction fetch |
| `mcu_main.c` | microcontroller entry: `pmu_profile("workload", ...)` |
| `demo.c` | checkpoint validation with known answers |
| `checkpoints_example.c` | how to add checkpoints to a program |
| [`esp/`](esp/) | ESP-IDF project (ESP32-P4) |
| [`gap/`](gap/) | GAP SDK project (GAP9) |
| [`tests/`](tests/) | test of the method, no counters needed |
| `CODE_WALKTHROUGH.md` | what each part of the code does |
| `CHANGES.md` | what changed since the first try: we used to / now we / why / where in the code |


---

## Build and run

**Linux (Raspberry Pi 5, Jetson Nano, any Linux machine)**

```bash
sudo sysctl kernel.perf_event_paranoid=2          # allow reading hardware counters
gcc -O2 pmu.c pmurun.c -o pmurun -pthread -lm      # the launcher
./pmurun                                           # board only: the hardware diagnosis
gcc -O2 workload.c -o workload -pthread            # the validation program (or any program)
./pmurun ./workload                                # profile it
./pmurun python3 my_script.py                      # ... or anything else
PMU_PASS=2 ./pmurun ./workload                     # details: the next group of counters (front-end events: see "FRONT-END")
```

For the most accurate times, fix the clock speed while measuring:
`sudo cpupower frequency-set -g performance` (or set the `performance` governor).

Checkpoints: `gcc -O2 pmu.c checkpoints_example.c -o checkpoints -pthread -lm && ./checkpoints`
(add `PMU_CSV=out.csv` to save a CSV). In a C++ program, compile `pmu.c` as C and link it.

**ESP32-P4** (ESP-IDF installed; a recent version provides the cache counters). Builds
`workload.c` + `mcu_main.c`; replace `workload_main` with any code to profile it.

```bash
cd esp && idf.py set-target esp32p4 && idf.py build flash monitor
```

**GAP9** (GAP SDK installed)

```bash
cd gap && cmake -B build && cmake --build build --target run
```

**Status.** The Linux version was run on emulated Cortex-A57 and Cortex-A76 boards (kernels 6.12 and 4.9) and on x86-64.
The ESP32-P4 and GAP9 sections were compiled against stand-in headers only. On the Raspberry Pi 5 the
acceptance test passed once and failed when repeated with the same code; it has to be repeated ([`../acceptance/`](../acceptance/README.md#status)).
