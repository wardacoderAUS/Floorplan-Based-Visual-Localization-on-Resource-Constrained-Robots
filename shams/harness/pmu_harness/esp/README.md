# ESP32-P4 project (ESP-IDF)

Builds the harness and a program for the ESP32-P4. A microcontroller cannot start a separate program, so the code to
profile is compiled together with the harness and called through `pmu_profile()`.

| File | What it is |
|---|---|
| `CMakeLists.txt` | the ESP-IDF project (`pmu_demo`) |
| `sdkconfig.defaults` | settings the harness needs: 1 ms tick, FreeRTOS run-time statistics (tells running from waiting), PSRAM for large buffers, no task watchdog |
| [`main/`](main/) | which sources are built |

```bash
cd shams/harness/pmu_harness/esp
idf.py set-target esp32p4
idf.py build flash monitor
```

**What this board can tell** (sources: `../CHANGES.md`, section 8)

| Category | How | Kind |
|---|---|---|
| COMPUTE | instructions / peak rate | estimate |
| MEMORY | line fills of the L1 data and the L2 (PSRAM/flash) cache x prices | estimate |
| FRONT-END | line fills of the instruction caches x prices | estimate |
| SYSTEM | the counters cannot separate FreeRTOS from the task | n/m |
| WAITING | FreeRTOS run-time statistics | measured per task |

The counters belong to a core, not to a task, and both cores share the L1 data cache and the L2 cache, so per-task
values are estimates.

**Status.** The board section was compiled and started only against stand-in headers; it has not been built with
ESP-IDF or run on the board. Next step: build it, then run `demo.c` (known answers) before any other program.
