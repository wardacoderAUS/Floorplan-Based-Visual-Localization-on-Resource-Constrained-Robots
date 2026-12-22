# Reproducibility

How to repeat every experiment exactly, on any of the boards, and what must be recorded so
that results can be compared and checked.

## What is in this folder

| File | What it does |
|---|---|
| `run_linux.sh` | On any Linux machine (Raspberry Pi 5, Jetson Nano, a laptop, or Linux in Docker): records the conditions, runs the acceptance test and stops if it fails, then N runs each of the board check, `workload.c` under `pmurun` and `checkpoints_example.c`, and one run per further group of counters; saves everything in `experiments/<board>/test-programs/` |
| `conditions.sh` | What is recorded about the machine before and after, and the rule that no result is overwritten; used by `run_linux.sh` and `run_orbslam3.sh` |
| `compare_tries.py` | Puts the results of two tries side by side: times, labels, categories, raw counts, prices; reads the format of the first try and the current one, and says where the test programs themselves differ |
| `../acceptance/acceptance.py` | The acceptance test on its own |
| `../orbslam3/setup_orbslam3.sh`, `update_harness.sh`, `get_euroc.py`, `run_orbslam3.sh`, `analyse_orbslam3.py` | ORB-SLAM3: build with checkpoints (fixed commit); put a new version of the harness into it; download EuRoC MH_01_easy; run whole-program (per thread) and with checkpoints (per function); tables, figures and trajectory accuracy |
| `run_mac_docker.sh` | On a Mac: records the Mac's details, then runs `run_linux.sh` inside a Linux container (Docker image `gcc:14`) |

## Why

A timing or profiling result is only meaningful if the conditions it was measured under are
known: CPU, kernel, frequency governor, which counters were available, compiler, temperature.
The literature review (`../literature-review`) found that most tools do not record these. The
scripts record them automatically next to every result, use the same compiler flags
everywhere, run the program several times, and never overwrite earlier results.

## What is recorded

| File | Contents |
|---|---|
| `system.txt` | date; kernel; OS (and Jetson release); board; CPU model and topology; cores; memory; page size; transparent huge pages; governor of every core; `perf_event_paranoid`; address randomisation; counter devices; compiler; harness commit; clocks, temperatures, throttling (`vcgencmd get_throttled`) and swap, each before and after |
| `code-used.txt` | commit and SHA-256 of every source file that made the result |
| `sweep<i>.csv` | the raw calibration behind the prices of run i |
| `acceptance/` | the acceptance test: `acceptance.txt` and the runs behind it |
| `host.txt` (Mac only) | macOS version, chip, cores, memory, Docker version and the CPUs/memory given to Docker |
| `1-board-only/output.txt` | the hardware diagnosis alone: counters that work, prices, memory levels, counter scope |
| `2-test-program/`, `3-checkpoints/` | `output.txt` (everything printed) and `run<i>.csv` (one line per thread or section); `detail.txt` and `pass<p>.csv` for the further groups of counters, which are run first: their front-end events are used by the runs |

## Procedure on each board

### Common rules

- Use the same source: the files in `../pmu_harness`, unchanged.
- Build with `gcc -O2 … -pthread -lm` (the scripts do this).
- The acceptance test must pass on the board before anything else is run.
- Run at least **5 times**; report the median and the range.
- Do not run another profiler at the same time: it takes counters away.
- Leave the machine idle, on mains power, during the runs.
- On Linux boards, fix the clock speed (the harness measures the cycle length once):
  `sudo cpupower frequency-set -g performance` or, without `cpupower`,
  `echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor`.
- Allow the counters to be read: `sudo sysctl kernel.perf_event_paranoid=2`.

### Raspberry Pi 5 / Jetson Nano

```bash
sudo apt install -y build-essential            # compiler, once
sudo sysctl kernel.perf_event_paranoid=2
echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
# Jetson only, for maximum, fixed clocks:  sudo nvpmodel -m 0 && sudo jetson_clocks
cd shams/harness
bash reproducibility/run_linux.sh raspberry-pi-5 5        # or jetson-nano
```

### Mac (Linux in Docker, no counters)

1. Install Docker Desktop, open it, wait for **Engine running**; Settings → VM resources → CPU limit ≥ 4.
2. From `shams/harness`: `bash reproducibility/run_mac_docker.sh macbook-air 3`

### ESP32-P4 (ESP-IDF)

```bash
cd shams/harness/pmu_harness/esp
idf.py set-target esp32p4
idf.py build flash monitor | tee ~/esp32-p4-output.txt
```

The settings the harness needs (1 ms RTOS tick, FreeRTOS run-time statistics, PSRAM for
large buffers) are in `esp/sdkconfig.defaults` and are applied automatically. Record the
ESP-IDF version (`idf.py --version`) with the output.

### GAP9 (GAP SDK)

```bash
cd shams/harness/pmu_harness/gap
cmake -B build && cmake --build build --target run | tee ~/gap9-output.txt
```

Record the GAP SDK version with the output. The results of both boards go to `experiments/esp32-p4/test-programs/` and
`experiments/gap9/test-programs/`.

## Checking a result

For the validation program (`../pmu_harness/workload.c`) the correct labels are known in
advance; a result is correct when:

| Thread | Expected |
|---|---|
| `compute` | COMPUTE / waiting on results (with counters) or RUNNING (without) |
| `rand-mem` | MEMORY / off-chip (with counters) or RUNNING (without) |
| `seq-mem` | COMPUTE / issue, with some MEMORY: the prefetcher brings the data early |
| `sleeper`, main | WAITING / blocked |
| `shared1..3` | WAITING / preempted, about 2/3 each |

A label that names two causes means that they are within 6 points of each other: too close to order. The shares of
the runs agree within 3 points: of running time for `compute`, `rand-mem` and `seq-mem`, of wall time for the others. The acceptance test checks this. Any difference should be
explained in the experiment's README.
