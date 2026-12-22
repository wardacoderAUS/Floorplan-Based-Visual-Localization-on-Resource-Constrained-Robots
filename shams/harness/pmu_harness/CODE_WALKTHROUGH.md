# Code walkthrough

This file explains every part of the code, in the order it runs. See `README.md` for the
goal and the equations.

---

## `pmu.h`: the API

| Function | Purpose |
|---|---|
| `pmu_init()` | Run once (later calls do nothing). Tests the board's counters, measures the prices and chooses the pass. The calling thread is registered as `main`. On Linux it also arranges for the report to print at exit. |
| `pmu_start(name)` / `pmu_stop(name)` | **Checkpoints**: start / end a named section of the calling thread. Any number of sections (up to 32 per thread), anywhere, any number of times, nested or not. |
| `pmu_checkpoint(name)` | End the thread's previous checkpoint section (if any) and start `name`; `NULL` only ends it. |
| `PMU_SCOPE(name)` (C++) | An object that calls `pmu_start` when created and `pmu_stop` when its scope ends: one line measures a whole function. |
| `pmu_report()` | Print the tables for every thread's sections (done automatically at exit on Linux). |
| `pmu_save_csv(path)` | One CSV line per thread and section (`PMU_CSV=path` does it at report time). |
| `pmu_run(argv)` | Linux: run a program unchanged and profile every thread it creates (used by `pmurun`). |
| `pmu_profile(name, fn)` | Any board: profile one call of `fn` (the way to profile any code on a microcontroller). |
| `pmu_thread(name)`, `pmu_thread_done()` | Name / register a thread, or stop measuring it (optional: the first checkpoint of a thread registers it as `threadN`). |
| `pmu_spawn(n, name, fn)`, `pmu_join()` | Test helper: start `n` threads/tasks on the current core, named `name1..nameN`; wait for them. |
| `pmu_sleep_us()`, `pmu_big_buffer()` | Test helpers: portable sleep; a buffer in the slowest memory. |

---

## `pmu.c`

Two parts:

- **Part A, platform layer:** the only code that knows which board it is on.
- **Part B, the method:** identical on every board. Run mode is at the end (Linux only).

### Top of the file: shared definitions

| Code | Purpose |
|---|---|
| `enum { CYC, INS, M1, ... NC }`, `cname[]` | The counters by role: cycles, instructions, data-cache misses at levels 1-3, back-end / memory / front-end / dependency stalls, active cycles, then the details (mispredicts, fp, SIMD, page walks, loads, ...). |
| `works[NC]` | The counter passed its test on this board. |
| `on[NC]` | The counter is being counted in this pass. Checked everywhere before a value is used. |
| `NM` | "Not measured" (NaN). Printed as `n/m`, empty in the CSV, never 0. |
| `have_cpu_clock`, `can_system` | Can the board tell running from waiting; the OS from the program? |
| `counters_per_core`, `cache_cpus[]` | Counter scope: do the counters count the whole core, and how many cores share each cache level? |
| `grp_t` | One group of counters that count together. |
| `snap_t` | A photo: all counts, how long the group was wanted and really counted, running time, wall time, time spent ready but without a core, page faults. |
| `delta_t` | The difference of two photos, plus `mux` (scaled), `lost` (never counted) and `neg` (went backwards). |
| `core_t` | A photo of who used the core. |
| `thr_t`, `threads[]`, `me` | Everything kept for one thread using checkpoints; `me` is the calling thread's slot. |

### Part A: platform layer

The compiler keeps one section: `ESP_PLATFORM` -> ESP32-P4; `pmsis.h` present -> GAP9; `__linux__` -> Linux. Each provides:

| Item | Linux | ESP32-P4 | GAP9 |
|---|---|---|---|
| `regions[]` | one "RAM" up to 64 MB (caches are found by size) | TCM, internal SRAM, PSRAM | L2 |
| `now_ns()` wall clock | `CLOCK_MONOTONIC_RAW` | `esp_timer_get_time` | `pi_time_get_us` |
| `cpu_ns()` running time | `CLOCK_THREAD_CPUTIME_ID` | FreeRTOS per-task run time | = wall |
| `waits_read()` | the thread's `schedstat` (time ready without a core), `getrusage` (page faults) | nothing | nothing |
| `group_size()` | found by trying | all at once | 1 |
| `group_open()` / `group_read()` | `perf_event_open` with a group leader; one `read` | cycle count, `rdinstret`, cache line fills | `pi_perf` |
| `core_read()` | every thread's `schedstat` + this core's idle time | `uxTaskGetSystemState` | nothing |
| `pmu_spawn()` | threads pinned to this core | tasks pinned to this core | returns 0 |

**Linux counters.** `evs[]` lists the events to *try*, by role. `perf_open` asks the kernel for one counter of one thread, for
the program's own code only. `group_open` opens cycles as the leader and the others as members: the kernel then counts all
of them or none, and refuses a group that does not fit. `group_size` adds members until the group no longer counts.

**ESP32-P4 counters.** `group_read` keeps instruction traffic (`I1`, `I2`) and data traffic (`M1`, `M2`) apart, by the
`traffic_type` of each ESP-IDF counter unit.

**GAP9 counters.** `gap_event` translates roles to PMSIS events; only one can be active besides cycles.

An unknown platform stops compilation with an `#error` instead of producing wrong results.

### Part B: windows

| Code | Purpose |
|---|---|
| `take_start()`, `take_end()` | Photos. The first reads the counters last, the second reads them first, so the cost of a photo is outside the window. |
| `sub(a, b, d)` | The difference, signed. If the group ran only part of this window, this window's counts are scaled by this window's own times. |
| `add()`, `to_row()` | Add a window to a section's total; turn a total into averages per run. Lost windows are made up for in proportion to the counted running time. |

### Known loops

| Code | Behaviour |
|---|---|
| `busy_loop()` | 8 independent additions per pass: no memory, nothing to wait for (assembly on 64-bit Arm) |
| `fp_chain()`, `simd_loop()` | one dependent fp operation / one SIMD operation per pass (assembly) |
| `branch_loop(n, mask)` | the same instructions with branches that are always equal (mask 0) or random |
| `make_chain()`, `chase()` | a random cycle through all lines of a buffer; each read gives the next address, so reads cannot overlap |
| `gather()` | independent random reads: they overlap as much as the core allows |
| `pages_make()` | a chain with one line in each of 2048 pages |
| `code_make()` | jumps through code spread over many lines or pages (64-bit Arm Linux) |
| `probe()` | runs a loop three times and keeps the cleanest run; scaled, lost or backwards runs are thrown away |

### Step 1: `test_one(k)`

Opens counter `k` alone and runs the loops for which its answer is known (table in `README.md`). On failure the reason goes
to `why_not[k]` and is printed after `rejected:`.

### Step 2: `plan_passes()`

Two orders of importance: one for cores that count front-end and back-end stalls, one for cores that do not. The working
counters are taken in that order into groups of `slots`. Detail passes repeat instructions and front-end stalls, so their
numbers can be related to the time.

### Step 3: prices

| Code | Purpose |
|---|---|
| `calibrate_levels()` | One sweep: for each buffer size, cycles and misses per read for `chase` and for `gather`. |
| `solve_levels()` | For each level, picks the size at which its misses are near 1 per read and the next level's near 0, and gives it the cycles left after the nearer levels (repeated until it settles). |
| `find_prices()` | Two sweeps; accepts the prices only if they increase and agree; otherwise `price_ok = 0` and the reason. |
| `save_sweep()` | With `PMU_SWEEP=file.csv`: writes the raw numbers of both sweeps. |
| `other_prices()` | Length of a cycle, peak rate, fp wait, mispredict, page fault, page walk. |

### `pmu_init()`

Registers the caller, lets the clock settle, finds the number of counters, tests each one, measures the prices, plans the
passes, opens the pass asked for with `PMU_PASS`, and prints the board.

### Step 4: measurement

- **Checkpoints.** `self_slot()` returns the calling thread's slot (running `pmu_init` or registering the thread the first
  time). `section()` finds the name in that thread's list or adds it. `sec_begin` stores a photo; `sec_end` takes a second,
  and adds the difference to the section's total. For `main`, `core_read` is outside both photos. `pmu_checkpoint` =
  `sec_end` of the open section + `sec_begin` of the new one. Sections are per thread, so no locking is needed.
- **`PMU_OFF`, `PMU_WHO`, `PMU_PASS`, `PMU_CAUSES`** (Linux) are read once in `pmu_init`.
- **`pmu_profile(name, fn)`**: one section around `fn()`. On a board that counts one event at a time it runs `fn` once per
  pass and joins the counts.

### Step 5: explanation

| Function | What it does |
|---|---|
| `explain(c, cost)` | In cycles: front end, limited by what the counted events can cost (`cost`); the memory range, below the back-end stalls plus the front-end stalls without a cause; then either the measured stalls are divided (`SBE` branch) or the demands share what issue leaves (other branch). Anything it cannot know stays `NM`. |
| `split_time(row)` | Shares of the wall time: WAITING, SYSTEM, and the result of `explain` scaled to the time in the program's own code. Sections named `device:...` become WAITING / device. |
| `causes_load()`, `causes_apply()` | With `PMU_CAUSES`: read the CSVs of the detail passes; give each row the front-end events per instruction of its thread and section. Library threads that inherited a name are kept apart from the named thread (`list_name()`). |
| `label_of()` | Largest category and sub-category, and every other within `CLOSE` (6 points) of it, always in the same order; adds `(uncertain)` if, at either end of the memory range, a category that is not named would be the largest. Adds `(depends on front-end stalls)` if the stalls without a counted cause could change the largest one. `sub_name()` writes the sub-category. A detail pass gives `(detail pass)`. |
| `print_board()`, `print_tables()`, `print_quality()` | The output. `print_quality` also times the busy loop again to see whether the clock has changed. |
| `thread_rows()`, `report_thread()`, `pmu_report()` | Checkpoints: one row per section, then "who used the core" for `main`. |
| `csv_header()`, `csv_row()` | The same numbers as CSV. |

### Run mode: `pmu_run(argv)` (Linux)

1. `fork()`. The child calls `ptrace(PTRACE_TRACEME)`, stops itself, then `execvp`s the program.
2. The parent sets `PTRACE_O_TRACECLONE | TRACEEXEC | TRACEEXIT | EXITKILL`, then loops on `waitpid(-1, …, __WALL)`:
   - **exec**: the program starts → `trk_add(pid)` (main thread's counters).
   - **clone**: a new thread exists and is still stopped → `trk_add(new tid)` opens its group of counters (`group_open`) and a software task-clock (its running time in ns) before it runs.
   - **exit**: a thread is about to end → `trk_end` reads its counters, its task-clock, `/proc/<pid>/task/<tid>/schedstat` (time run, time waiting to run), `stat` (page faults) and `status` (name, forced and voluntary switch counts).
   - The program's own signals are passed on unchanged.
3. `report_run()` builds one `row_t` per thread plus an `ALL` row (threads with the same name get `:tid` added) and calls `print_tables`; with `PMU_CSV`, also the CSV.

If the kernel does not record time waiting to run, `delay` is −1 and WAITING is not split.

---

## `pmurun.c`

`pmu_init()` (tests, prices); with no program, stop there (board only); otherwise
`pmu_run(argv + 1)`. `PMU_OFF` is removed for `pmurun` itself and passed on to the program.

## `workload.c`: validation program with no harness calls

| Thread | Code | Expected |
|---|---|---|
| `compute` | 2 independent float chains `a = a*0.9999 + 1e-4`; none may start at 1, which would stay 1 and be removed by the compiler | COMPUTE / waiting on results |
| `rand-mem` | `buf[x % words]`, `x` from a linear congruential generator | MEMORY / off-chip |
| `seq-mem` | sum every word of the buffer, 8 times | COMPUTE / issue, some MEMORY |
| `sleeper` | 50 × (sleep 2 ms + small loop) | WAITING / blocked |
| `shared1..3` | `compute`, all pinned to one core | WAITING / preempted |

The only platform-specific part is starting threads: pthreads (Linux), FreeRTOS tasks on one
core (ESP32-P4), or one after another (GAP9). `SCALE` reduces the work on microcontrollers.

## `border_case.c`: two causes of the same size

One thread, `compute-4`: the arithmetic of `compute` with 4 chains instead of 2. No expected label. It shows that a share of the cycles is not
always the limit of a program.

## `fetch_case.c`: a real front-end cause

Macros define 4096 functions `f1000` to `f1fff`, one per 64-byte line, and call them with the first digit changing fastest, so each call jumps 16 KB further. One thread, `fetch`.

## `mcu_main.c`

`app_main` (ESP-IDF) or `pmsis_kickoff` (GAP9): `pmu_init()`, then
`pmu_profile("workload", …)`. Replace `workload_main` with any code to profile it.

## `demo.c`: checkpoint validation with known answers

Sections `wait`, `compute`, `seq-mem`, `rand-mem`, `branchy` (random branches), `shared-cpu` (with two competitor threads
started by `pmu_spawn`, each measuring its own `comp-work` section), 50 frames each.

## `checkpoints_example.c`: checkpoints in an ordinary program

`pmu_checkpoint("init")` → fill a new 64 MB table; `pmu_checkpoint("compute")` → dependent
arithmetic; `pmu_checkpoint(NULL)`; then `pmu_start/pmu_stop("lookup")` around random reads,
30 times. Expected: `init` SYSTEM / page faults, `compute` COMPUTE / waiting on results, `lookup` MEMORY / off-chip with
30 runs.

## `tests/test_method.c`

Includes `pmu.c` and calls `sub`, `solve_levels`, `explain` and `label_of` with inputs whose answer is known. See
[`tests/README.md`](tests/README.md).
