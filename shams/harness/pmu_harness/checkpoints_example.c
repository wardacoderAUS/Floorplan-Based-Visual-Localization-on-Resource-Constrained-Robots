/* checkpoints_example.c - how to diagnose PARTS of a program with checkpoints.
 * The program has two very different parts, like a real application:
 *   "init"    fills a large new table: the OS has to provide every page of it on first use
 *             (expected: SYSTEM / page faults, then COMPUTE and MEMORY for the filling)
 *   "compute" does arithmetic on a few numbers (expected: COMPUTE / waiting on results)
 *   "lookup"  is called many times, inside the loop (expected: MEMORY / off-chip)
 * Nothing else in the program changes: only the pmu_ calls are added.
 * Build: gcc -O2 -pthread checkpoints_example.c pmu.c -o checkpoints_example -lm  */
#include "pmu.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static volatile uint64_t sink;

static uint32_t *build_table(size_t n) {                  /* first use of new memory */
    uint32_t *t = malloc(n * sizeof *t);
    if (!t) return NULL;
    for (size_t i = 0; i < n; i++) t[i] = (uint32_t)(i * 2654435761u);
    return t;
}
static double crunch(int n) {                              /* arithmetic part */
    double a = 5, b = 2;                               /* not 1: see compute() in workload.c */
    for (int i = 0; i < n; i++) { a = a * 0.999999 + 1e-6; b = b * 0.999999 + a * 1e-7; }
    return a + b;
}
static uint32_t lookup(const uint32_t *t, size_t n, uint32_t key) {   /* random reads */
    uint32_t s = 0;
    for (int i = 0; i < 20000; i++) { key = key * 1664525u + 1013904223u; s += t[key % n]; }
    return s;
}

int main(void) {
    size_t n = 16u << 20;                                  /* 64 MB table */

    pmu_checkpoint("init");                                /* part 1 starts (first call: sweep) */
    uint32_t *t = build_table(n);
    if (!t) return 1;

    pmu_checkpoint("compute");                             /* part 1 ends, part 2 starts */
    sink = (uint64_t)crunch(3000000);
    pmu_checkpoint(NULL);                                  /* part 2 ends */

    for (int frame = 0; frame < 30; frame++) {             /* a section called many times */
        pmu_start("lookup");
        sink += lookup(t, n, (uint32_t)frame);
        pmu_stop("lookup");
    }
    free(t);
    printf("\nexpected: init=SYSTEM/page faults  compute=COMPUTE/waiting on results  lookup=MEMORY/off-chip (30 runs)\n");
    return 0;                                              /* report printed at exit */
}
