/* pmurun - profile a Linux board, or any program on it, unchanged:
 *     ./pmurun                      board only: which counters work, prices, memory levels
 *     ./pmurun ./program [args]     the program: every thread it creates, explained
 * PMU_CSV=file.csv also saves the per-thread results as CSV.
 * PMU_PASS=2 (3, ...) counts the next group of counters: details, in a separate run.
 * PMU_OFF=1 is passed to the program only (its own checkpoints, if any, then do nothing);
 * pmurun itself always measures. */
#define _GNU_SOURCE
#include "pmu.h"
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char *argv[]) {
    const char *off = getenv("PMU_OFF");
    char keep[16] = "";
    if (off) { snprintf(keep, sizeof keep, "%s", off); unsetenv("PMU_OFF"); }
    if (pmu_init() != 0) return 1;                 /* step 1: measure the board */
    if (argc < 2) return 0;                        /* board only */
    if (off) setenv("PMU_OFF", keep, 1);           /* for the program, not for pmurun */
    return pmu_run(argv + 1);                      /* steps 2-3: run and explain the program */
}
