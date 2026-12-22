# GAP9 project (GAP SDK)

`CMakeLists.txt` builds `../pmu.c`, `../workload.c` and `../mcu_main.c` for GAP9's main core (the fabric controller).

```bash
cd shams/harness/pmu_harness/gap
cmake -B build && cmake --build build --target run
```

**One event at a time.** The core counts cycles and only one other event at once, so `pmu_profile()` runs the program
once per event and puts the counts together. The program must therefore do the same work on every run.

| Category | Event (`pi_perf_event_e`) | Kind |
|---|---|---|
| COMPUTE: issue | `PI_PERF_INSTR` / peak rate | estimate |
| COMPUTE: waiting on results | `PI_PERF_LD_STALL` | measured |
| FRONT-END | `PI_PERF_IMISS` | measured |
| WAITING: blocked | cycles - `PI_PERF_ACTIVE_CYCLES` | measured |
| MEMORY | GAP9 has scratchpad memory, not data caches: nothing to count on this core | n/m |
| SYSTEM | not separable from the program | n/m |

DMA transfers and the NE16 accelerator run beside the core: put a checkpoint named `device:...` around the wait.

**Not covered yet:** the cluster cores, which can also count accesses to far memory and memory contention
(`PI_PERF_LD_EXT_CYC`, `PI_PERF_TCDM_CONT`).

**Status.** The event names come from the public PULP SDK header for the same chip family (`../CHANGES.md`, Sources); the
GAP9 SDK itself was not accessible. The board section was compiled and started only against stand-in headers, not
with the GAP SDK and not on the board.
