# ESP-IDF component `main`

`CMakeLists.txt` lists the sources of the project: `../../pmu.c` (the harness), `../../workload.c` (the program to
profile) and `../../mcu_main.c` (starts `pmu_profile("workload", ...)`). There is no code here, so that every board
uses the same files.

- To profile another program, replace `workload.c`; it must provide `int workload_main(void)`.
- To run the test with known answers, use `../../demo.c` instead of `workload.c` and `mcu_main.c`.

Project settings and commands: [`../README.md`](../README.md).
