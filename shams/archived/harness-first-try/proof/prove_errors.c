/* prove_errors.c - shows with the first try's OWN, unmodified code that its arithmetic gives wrong
 * answers for inputs whose right answer is known. No hardware counter is needed.
 *
 *   gcc -O2 -w proof/prove_errors.c -o /tmp/prove_errors -lm -pthread && /tmp/prove_errors
 *   (from shams/archived/harness-first-try; any 64-bit Linux machine)
 *
 * The code under test is included as it is: ../harness/pmu_harness/pmu.c.                        */
#include "../harness/pmu_harness/pmu.c"

/* perf_value() reads {count, time enabled, time running} from the kernel; here from a pipe */
static uint64_t read_as_kernel(uint64_t count, uint64_t enabled, uint64_t running) {
    int p[2]; uint64_t v[3] = { count, enabled, running }, x = 0;
    if (pipe(p) == 0) { if (write(p[1], v, sizeof v) == sizeof v) x = perf_value(p[0]); close(p[0]); close(p[1]); }
    return x;
}
static void windows(void) {
    printf("1. A SHORT WINDOW\n"
           "   A counter has seen 1,000,000 misses while it held the hardware 60%% of the time. In the next 5 ms it\n"
           "   holds the hardware all the time and sees 50 misses. Right answer: 50.\n");
    snap_t a, b; memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
    a.c[M1] = read_as_kernel(1000000, 100000000, 60000000);
    b.c[M1] = read_as_kernel(1000050, 105000000, 65000000);
    delta_t d = sub(&a, &b);
    printf("   perf_value() before: %llu   after: %llu   (the total went DOWN)\n", (unsigned long long)a.c[M1], (unsigned long long)b.c[M1]);
    printf("   sub() gives %.4g misses\n\n", d.c[M1]);
}

/* the sweep of the first try (4 KB x 4^k) on the Raspberry Pi 5's cache sizes, with the latencies it
 * measured (2.1 / 4.6 / 15 / 67 / 101 / 114 ns at 2.4 GHz) and the misses such a chase must cause */
static void clean_sweep(void) {
    static const double kb[] = { 4, 16, 64, 256, 1024, 4096, 16384, 65536 }, cyc[] = { 5.0, 5.0, 5.0, 11.0, 36.7, 162, 242, 273.6 };
    static const double cache_kb[] = { 64, 512, 2048 };
    np = 8; have[CYC] = have[M1] = have[M2] = have[M3] = 1;
    for (int s = 0; s < np; s++) {
        py[s] = cyc[s];
        for (int i = 0; i < NLV; i++) px[s][M1 + i] = kb[s] <= cache_kb[i] ? 0 : 1 - 0.5 * cache_kb[i] / kb[s];
    }
}
static void show(const char *what, const char *seen) {
    fit_costs(); printf("   %-58s (%5.1f, %5.1f, %5.1f)   %s\n", what, cost[M1], cost[M2], cost[M3], seen);
}
static void prices(void) {
    double wrapped = 18446744073709551616.0 / PMU_STEPS;      /* 2^64 misses / accesses of one point */
    printf("2. MISS PRICES: fit_costs() ON A CLEAN SWEEP, AND WITH WRAPPED WINDOWS IN ITS SMALLEST BUFFERS\n"
           "   (small buffers cause almost no misses, so their windows are the ones that can go below zero)\n"
           "   %-58s (L1, L2, L3) in cycles       seen on the board\n", "");
    clean_sweep(); show("clean", "0 of 19 runs");
    clean_sweep(); px[0][M2] = wrapped; show("one wrapped L2 window", "(15.6, 0, 245.1)");
    clean_sweep(); px[0][M3] = wrapped; show("one wrapped L3 window", "(0, 180.3, 0)");
    clean_sweep(); px[0][M2] = px[0][M3] = wrapped; show("L2 and L3 wrapped in the same window", "(98 to 175, 0, 0): 12 of 19 runs");
    clean_sweep(); px[1][M1] = px[0][M2] = px[0][M3] = wrapped; show("L1 wrapped too, in another window", "(0, 0, 0): 5 of 19 runs");
    printf("\n");
}

static void label(const char *what, double cyc, double ins, double m1, double m2, double m3, double stall) {
    row_t w; char l[48]; memset(&w, 0, sizeof w); w.runs = 1; w.delay = -1;
    w.c[CYC] = cyc; w.c[INS] = ins; w.c[M1] = m1; w.c[M2] = m2; w.c[M3] = m3; w.c[STL] = stall;
    w.run = w.wall = cyc * ns_per_cycle; split_t r = split_time(&w); label_of(&r, l, sizeof l);
    printf("   %-52s COMPUTE %4.1f%%  MEMORY %4.1f%%  STALLED %4.1f%%  -> %s\n", what, 100 * r.cat[C_COMPUTE], 100 * r.cat[C_MEMORY], 100 * r.cat[C_STALLED], l);
}
static void attribution(void) {
    have[INS] = have[STL] = have_cpu_clock = 1; ns_per_cycle = 1 / 2.396; peak_ipc = 2.88;
    printf("3. ATTRIBUTION: split_time() ON COUNTS RECORDED ON THE BOARD (run 2 of each test)\n");
    cost[M1] = 122.6; cost[M2] = cost[M3] = 0;
    double wrapped = 18446744073709551616.0;
    label("checkpoint compute, L1 count wrapped (as recorded)", 11814137, 8593543, wrapped, wrapped, wrapped, 7903283);
    label("checkpoint compute, with the 40 misses it can cause", 11814137, 8593543, 40, 40, 40, 7903283);
    cost[M1] = 111.5;
    label("rand-mem, prices of run 2 (111.5, 0, 0)", 297103010, 63862367, 7975923, 7972639, 7665915, 273709647);
    cost[M1] = 0;
    label("rand-mem, same counts, prices of run 1 (0, 0, 0)", 297103010, 63862367, 7975923, 7972639, 7665915, 273709647);
    printf("   The first two lines: the same work is MEMORY or STALLED depending on one wrapped number, and never COMPUTE.\n"
           "   The last two lines: the same counts are MEMORY or STALLED depending on the prices of that start-up.\n");
}
int main(void) { windows(); prices(); attribution(); return 0; }
