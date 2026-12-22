/* test_method.c - checks the METHOD (part B of pmu.c) without any hardware counter, so it runs on
 * any Linux machine:   gcc -O2 tests/test_method.c -o /tmp/test_method -pthread -lm && /tmp/test_method
 * It feeds pmu.c numbers whose answer is known: counts recorded on the Raspberry Pi 5 in the first
 * try, and made-up boards without stall counters. It does NOT show that the harness works on a
 * board: acceptance/ does that, on the board itself.                                             */
#include "../pmu.c"

static int bad;
static void check(int ok, const char *what, const char *got) { printf("%s  %-66s %s\n", ok ? "PASS" : "FAIL", what, got); bad += !ok; }
static char g[300];
#define CHECK(ok, what, ...) do { snprintf(g, sizeof g, __VA_ARGS__); check(ok, what, g); } while (0)

static void use(const int *k, int n) { memset(on, 0, sizeof on); on[CYC] = 1; for (int i = 0; i < n; i++) on[k[i]] = 1; }
static const char *label(row_t r) { static char l[256]; split_t s = split_time(&r); label_of(&s, l, sizeof l); return l; }
static double total(row_t r) { split_t s = split_time(&r); double t = 0; for (int i = 0; i < NCAT; i++) if (!isnan(s.cat[i])) t += s.cat[i]; return t; }
/* a row from counts: ms of wall time, of which `run` ms on a core */
static row_t row(const char *name, double wall, double run, double delay, double cyc, double ins, double m1, double m2, double m3, double sbe, double sfe) {
    row_t r; memset(&r, 0, sizeof r); snprintf(r.name, 32, "%s", name);
    r.wall = wall * 1e6; r.run = run * 1e6; r.delay = delay * 1e6; r.runs = 1;
    r.c[CYC] = cyc; r.c[INS] = ins; r.c[M1] = m1; r.c[M2] = m2; r.c[M3] = m3; r.c[SBE] = sbe; r.c[SFE] = sfe;
    return r;
}

/* the first try: scale the running total at each read, then subtract unsigned numbers */
static double first_try_delta(uint64_t c0, uint64_t e0, uint64_t r0, uint64_t c1, uint64_t e1, uint64_t r1) {
    uint64_t a = (uint64_t)((double)c0 * e0 / r0), b = (uint64_t)((double)c1 * e1 / r1);
    return (double)(b - a);
}
static void windows(void) {
    printf("\n-- windows (problem 1) --\n");
    /* 1,000,000 misses so far, the counter had 60%% of the time; in the next window it gets all of it
     * and sees 50 misses. The cumulative ratio falls, so the scaled total falls.                 */
    snap_t a, b; delta_t d; memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
    a.c[M1] = 1000000; a.ena = 100000000; a.run = 60000000;
    b.c[M1] = 1000050; b.ena = 105000000; b.run = 65000000; b.cpu = b.wall = 5000000;
    double old = first_try_delta(a.c[M1], a.ena, a.run, b.c[M1], b.ena, b.run);
    CHECK(old > 1e19, "the first try turned this window into a huge number", "%.3g", old);
    sub(&a, &b, &d); CHECK(d.c[M1] == 50 && !d.mux && !d.neg, "now: 50 misses, not scaled", "%.0f", d.c[M1]);
    b.run = a.run + 2500000; sub(&a, &b, &d);
    CHECK(d.c[M1] == 100 && d.mux == 1, "counted half the window: scaled x2, and reported", "%.0f, scaled %ld", d.c[M1], d.mux);
    b.run = a.run; sub(&a, &b, &d);
    CHECK(d.lost == 1, "never counted: reported as lost, not as 0", "lost %ld", d.lost);
    b.run = b.ena - a.ena + a.run; b.c[M1] = 999990; sub(&a, &b, &d);
    CHECK(d.neg == 1 && d.c[M1] == -10, "a count that goes backwards is seen and reported", "%.0f, backwards %ld", d.c[M1], d.neg);
}

/* misses per access of a random chase on a Pi 5 sized hierarchy: 64 KB, 512 KB, 2 MB, main memory;
 * cycles from the tiers measured in the first try (2.1 / 4.6 / 15 / 67-114 ns at 2.4 GHz)    */
static void ladder(double noise) {
    static const double kb[] = { 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536 };
    static const double cap[NLV] = { 64, 512, 2048 }, lat[NLV] = { 6, 31, 269 }, few[NLV] = { 1, 6, 34 };
    np = 15; nlev = 3; lev[0] = M1; lev[1] = M2; lev[2] = M3;
    for (int s = 0; s < np; s++) {
        double m[NLV + 1] = {0};
        for (int i = 0; i < NLV; i++) m[i] = kb[s] <= cap[i] ? 0 : 1 - 0.5 * cap[i] / kb[s];
        py[s] = 5; gy[s] = 2.5;
        for (int i = 0; i < NLV; i++) {
            py[s] += (m[i] - m[i + 1]) * lat[i]; gy[s] += (m[i] - m[i + 1]) * few[i];
            pm[s][i] = gm[s][i] = m[i];
        }
        py[s] *= 1 + noise * (s % 2 ? 1 : -1);
    }
}
static void prices(void) {
    printf("\n-- prices (problem 2) --\n");
    char why[96] = ""; double p[NLV];
    ladder(0); int ok = solve_levels(py, pm, p, why, sizeof why);
    CHECK(ok && fabs(p[0] - 6) < 0.5 && fabs(p[1] - 31) < 2 && fabs(p[2] - 269) < 14, "clean sweep gives back the 6 / 31 / 269 it was made from", "%.1f / %.1f / %.1f", p[0], p[1], p[2]);
    double worst = 0, q[NLV];
    for (int i = -3; i <= 3; i++) { ladder(i * 0.01); solve_levels(py, pm, q, why, sizeof why); for (int k = 0; k < NLV; k++) worst = fmax(worst, fabs(q[k] / p[k] - 1)); }
    CHECK(worst < 0.10, "3% noise on every size moves no price by more than 10%", "%.1f%%", 100 * worst);
    ladder(0); for (int s = 0; s < np; s++) pm[s][1] = pm[s][2] = pm[s][0];
    ok = solve_levels(py, pm, p, why, sizeof why);
    CHECK(!ok, "levels that cannot be told apart are refused", "%s", why);
}

static void pi5(void) {
    printf("\n-- Raspberry Pi 5: counts recorded in the first try --\n");
    static const int k[] = { M1, M2, M3, SBE, SFE, INS };
    pass = 1; use(k, 6); works[CYC] = 1; can_system = have_cpu_clock = 1; ns_per_cycle = 1 / 2.396; peak_ipc = 3; price_ok = 1; nlev = 3;
    lev[0] = M1; lev[1] = M2; lev[2] = M3;
    double al[] = { 6, 31, 269 }, to[] = { 1, 6, 34 }; memcpy(alone, al, sizeof al); memcpy(together, to, sizeof to);
    /* front-end stalls were not counted then: 0 here, except where the answer depends on them */
    struct { row_t r; const char *want; } t[] = {
        { row("compute",   66.96, 66.93, 0,     160037283, 199970000, 188, 150, 100, 89987757, 0), "COMPUTE / waiting on results" },
        { row("rand-mem", 124.4, 124.38, 0,     297103010,  63840000, 7975923, 8036000, 7660000, 273709647, 0), "MEMORY / off-chip" },
        { row("seq-mem",   97.9,  97.57, 0.2,   233480803, 536790000, 499517, 190000, 8200000, 44122404, 0), "COMPUTE / issue" },
        { row("sleeper",  113.0,   0.56, 9.9,       69407,     10000, 322, 900, 600, 13556, 0), "WAITING / blocked" },
        { row("shared1",  198.0,  66.9, 131.1,  160080915, 199990000, 156, 150, 90, 89989334, 0), "WAITING / preempted" },
        { row("cp-compute", 5.03,  5.03, 0,      11900000,   9000000, 40, 30, 20, 7900000, 0), "COMPUTE / waiting on results" },
    };
    for (size_t i = 0; i < sizeof t / sizeof t[0]; i++) {
        const char *l = label(t[i].r); char w[96]; snprintf(w, sizeof w, "%.31s -> %.40s", t[i].r.name, t[i].want);
        CHECK(!strcmp(l, t[i].want), w, "%s", l);
        CHECK(fabs(total(t[i].r) - 1) < 0.001, "  its categories add up to its time", "%.1f%%", 100 * total(t[i].r));
    }
    split_t s = split_time(&t[1].r);
    CHECK(s.hi - s.lo < 0.05, "rand-mem: the memory range is within 5 points", "%.1f..%.1f%%", 100 * s.lo, 100 * s.hi);
    s = split_time(&t[2].r);
    CHECK(s.hi < 0.2 && s.lo < s.hi, "seq-mem: prefetched lines are not charged at full price", "%.1f..%.1f%%", 100 * s.lo, 100 * s.hi);
    price_ok = 0; s = split_time(&t[1].r);
    CHECK(isnan(s.cat[C_MEMORY]) && s.cat[C_UNEXPL] > 0.9, "calibration failed: MEMORY is n/m, the time is UNEXPLAINED", "UNEXPLAINED %.1f%%", 100 * s.cat[C_UNEXPL]);
    price_ok = 1;
}

static void close_shares(void) {
    printf("\n-- causes of the same size --\n");
    static const int k[] = { M1, M2, M3, SBE, SFE, INS };
    use(k, 6); works[CYC] = 1; can_system = have_cpu_clock = 1; price_ok = 1; nlev = 3; ns_per_cycle = 1 / 2.396;
    /* 4 chains on the Raspberry Pi 5, second acceptance run: least and most back-end stalls of the 5 runs */
    double C = 160.04e6, ms = C * ns_per_cycle / 1e6, stalls[] = { 80004872, 80014250 };
    for (int i = 0; i < 2; i++) {
        row_t r = row("compute-4", ms, ms, 0, C, 240e6, 0, 0, 0, stalls[i], 0);
        CHECK(!strcmp(label(r), "COMPUTE / waiting on results + issue"), "4 chains, measured: both are named", "%s", label(r));
    }
    row_t r = row("compute", ms, ms, 0, C, 160e6, 0, 0, 0, 0.625 * C, 0);
    CHECK(!strcmp(label(r), "COMPUTE / waiting on results"), "2 chains, predicted: one is named", "%s", label(r));
    r = row("x", ms, ms, 0, C, 0, 0, 0, 0, 0.529 * C, 0);
    CHECK(strstr(label(r), " + ") != NULL, "5.8 points apart: both", "%s", label(r));
    r = row("x", ms, ms, 0, C, 0, 0, 0, 0, 0.531 * C, 0);
    CHECK(strstr(label(r), " + ") == NULL, "6.2 points apart: one", "%s", label(r));
    char a[256], b[256];                                         /* two categories: the order does not depend on the run */
    snprintf(a, sizeof a, "%s", label(row("x", 100, 51, 0, 51e6 * 2.396, 0, 0, 0, 0, 0, 0)));
    snprintf(b, sizeof b, "%s", label(row("x", 100, 49, 0, 49e6 * 2.396, 0, 0, 0, 0, 0, 0)));
    CHECK(!strcmp(a, "COMPUTE / issue and WAITING / blocked") && !strcmp(a, b), "51/49 and 49/51: the same label", "%s", a);
}

static void detail_pass(void) {
    printf("\n-- a detail pass does not divide the time, so it gives no label --\n");
    static const int k[] = { FOP, VOP, BMP, LD, ST, IOP };       /* as measured in the third acceptance run, pass 2 */
    pass = 2; use(k, 6); works[CYC] = 1; can_system = have_cpu_clock = 1; ns_per_cycle = 1 / 2.396;
    double C = 160.04e6, ms = C * ns_per_cycle / 1e6;
    row_t r = row("compute", ms * 1.0045, ms * 1.0027, ms * 0.001, C, 160e6, 0, 0, 0, 0, 0);
    CHECK(!strcmp(label(r), "(detail pass)"), "SYSTEM 0.3% and WAITING 0.2% are not called the causes", "%s", label(r));
    r = row("shared1", 3 * ms, ms, 2 * ms, C, 160e6, 0, 0, 0, 0, 0);
    CHECK(!strcmp(label(r), "(detail pass)"), "the same for a thread that mostly waits", "%s", label(r));
    pass = 1;
}

/* lookup of checkpoints_example.c on the Raspberry Pi 5, per call: the same work in three runs. Where the waiting is
 * counted depends on the position of the loop; the misses and the time do not.                              */
static void front_end(void) {
    printf("\n-- front-end stalls: a cause only as far as events support it --\n");
    static const int k[] = { M1, M2, M3, SBE, SFE, INS };
    use(k, 6); works[CYC] = 1; can_system = have_cpu_clock = 1; ns_per_cycle = 1 / 2.399; price_ok = 1; nlev = 3;
    double al[] = { 7.5, 35.7, 268.2 }, to[] = { 0.4, 5.6, 28.3 }; memcpy(alone, al, sizeof al); memcpy(together, to, sizeof to);
    miss_price = 20.8; imiss_price = 7.5; walk_price = 20;
    struct { const char *what; double cyc, m1, m2, m3, be, fe, old; } t[] = {
        { "loop inside one 32-byte block",  591437, 20001, 20128, 19445, 553600,    237, 91.8 },
        { "loop across two blocks",         592152, 20001, 20118, 19470, 470702,  84145, 78.1 },
        { "the run with 24% front end",     591637, 20002, 20128, 19473, 407638, 143709, 67.6 },
    };
    double lo = 1, hi = 0;
    for (int i = 0; i < 3; i++) {
        double ms = t[i].cyc * ns_per_cycle / 1e6; row_t r = row("lookup", ms, ms, 0, t[i].cyc, 120200, t[i].m1, t[i].m2, t[i].m3, t[i].be, t[i].fe);
        split_t s = split_time(&r); lo = least(lo, s.cat[C_MEMORY]); hi = fmax(hi, s.cat[C_MEMORY]);
        CHECK(!strcmp(label(r), "MEMORY / off-chip") && fabs(total(r) - 1) < 0.001, t[i].what, "MEMORY %.1f%% (before: %.1f%%), %s", 100 * s.cat[C_MEMORY], t[i].old, label(r));
    }
    CHECK(hi - lo < 0.03, "  MEMORY agrees within 3 points", "%.1f points", 100 * (hi - lo));
    /* branchy of demo.c: 27.6% front-end stalls, no misses. Without events: no cause. With its mispredicts: FRONT-END */
    double C = 2006191, ms = C * ns_per_cycle / 1e6; row_t r = row("branchy", ms, ms, 0, C, 900262, 2, 5, 3, 373602, 554427);
    split_t s = split_time(&r);
    CHECK(isnan(s.cat[C_FRONT]) && fabs(s.nocause - 0.276) < 0.002, "random branches, no events given: FRONT-END is n/m", "no cause %.1f%%", 100 * s.nocause);
    r.known = 1; r.rate[0] = 0.1; r.rate[1] = r.rate[2] = 0; s = split_time(&r);
    CHECK(fabs(s.cat[C_FRONT] - 0.276) < 0.002 && s.nocause < 1e-9 && s.fetch < 1e-9, "with 0.1 mispredicts per instruction: all of it is FRONT-END", "FRONT-END %.1f%%", 100 * s.cat[C_FRONT]);
    r.rate[0] = 0.01; s = split_time(&r);
    CHECK(fabs(s.cat[C_FRONT] - 0.01 * 900262 * 20.8 / C) < 1e-6 && fabs(total(r) - 1) < 0.001, "with 0.01: only what they can cost", "FRONT-END %.1f%%, no cause %.1f%%", 100 * s.cat[C_FRONT], 100 * s.nocause);
    r = row("fetch", ms, ms, 0, C, 0.4 * C, 0, 0, 0, 0.1 * C, 0.7 * C); r.known = 1; r.rate[0] = 0; r.rate[1] = 0.25; r.rate[2] = 0;
    CHECK(!strcmp(label(r), "FRONT-END / instruction fetch"), "many instruction-cache misses", "%s", label(r));
    r.rate[1] = 0.0001;
    CHECK(!strncmp(label(r), "UNEXPLAINED / front-end stalls", 30), "the same stalls, but no misses: no cause is claimed", "%s", label(r));
    r = row("x", ms, ms, 0, C, C, 0, 0, 0, 0.05 * C, 0.53 * C); r.known = 1; r.rate[0] = 0.30 / 20.8; r.rate[1] = r.rate[2] = 0;
    CHECK(!strcmp(label(r), "COMPUTE / issue (depends on front-end stalls)"), "a label that these stalls could change says so", "%s", label(r));
}

/* the CSVs of the detail passes: matched by thread and section, library threads apart from the named one */
static void causes_file(void) {
    printf("\n-- events from the detail passes --\n");
    const char *path = "/tmp/pmu-test-causes.csv"; FILE *f = fopen(path, "w");
    if (!f) { check(0, "write a file in /tmp", ""); return; }
    fprintf(f, "thread,section,instructions,mispredicts,L1I-misses,instr-walks\nTracking:11,whole-program,1000,10,,\n"
               "Tracking:12,whole-program,500,50,,\nTracking:13,whole-program,500,50,,\nmain,lookup,2000,2,,\n");
    fclose(f); ncause = 0; causes_load(path); remove(path);
    row_t a, b, c, d; memset(&a, 0, sizeof a); b = c = d = a;
    causes_apply(&a, "Tracking:77", "whole-program"); causes_apply(&b, "Tracking+", "whole-program");
    causes_apply(&c, "main", "lookup"); causes_apply(&d, "main", "init");
    CHECK(a.known && fabs(a.rate[0] - 0.01) < 1e-9 && fabs(b.rate[0] - 0.1) < 1e-9, "the named thread and its library threads stay apart", "%.3f and %.3f per instruction", a.rate[0], b.rate[0]);
    CHECK(c.known && fabs(c.rate[0] - 0.001) < 1e-9 && !d.known, "sections are matched; a section without events stays unknown", "%.3f, known %d", c.rate[0], d.known);
    ncause = 0;
}

static void others(void) {
    printf("\n-- boards with other counters (made-up counts) --\n");
    /* no stall counters, no 3rd level: Cortex-A57 (Jetson Nano) */
    static const int a57[] = { INS, M1, M2, BMP, FOP, VOP };
    use(a57, 6); nlev = 2; lev[1] = M2; alone[0] = 15; alone[1] = 200; together[0] = 3; together[1] = 40; fp_wait = 4; miss_price = 15; peak_ipc = 2; ns_per_cycle = 1 / 1.43;
    double C = 1e8, ms = C * ns_per_cycle / 1e6;
    row_t r = row("fp", ms, ms, 0, C, 5e7, 100, 50, 0, 0, 0); r.c[FOP] = 2e7; r.c[BMP] = 10;
    CHECK(!strcmp(label(r), "COMPUTE / waiting on results"), "A57 kind: float chain", "%s", label(r)); CHECK(fabs(total(r) - 1) < 0.001, "  adds up", "%.1f%%", 100 * total(r));
    r = row("random", ms, ms, 0, C, 1.6e7, 2e6, 2e6, 0, 0, 0);
    CHECK(!strncmp(label(r), "MEMORY / off-chip", 17), "A57 kind: random reads", "%s", label(r)); CHECK(fabs(total(r) - 1) < 0.001, "  adds up", "%.1f%%", 100 * total(r));
    r = row("?", ms, ms, 0, C, 2e7, 100, 50, 0, 0, 0);
    CHECK(!strcmp(label(r), "UNEXPLAINED"), "A57 kind: slow for no counted reason", "%s", label(r));
    /* memory stalls counted directly: Cortex-A78AE (Jetson Orin Nano) */
    static const int a78[] = { M1, M2, M3, SBE, SFE, SBM };
    use(a78, 6); nlev = 3; lev[2] = M3; r = row("orin", ms, ms, 0, C, 0, 1e5, 1e5, 1e5, 6e7, 1e7); r.c[SBM] = 5e7;
    split_t s = split_time(&r);
    CHECK(fabs(s.cat[C_MEMORY] - 0.5) < 1e-6 && s.lo == s.hi, "A78AE kind: memory stalls are used as measured", "%.1f%%", 100 * s.cat[C_MEMORY]);
    /* GAP9: dependency stalls, fetch stalls and awake cycles counted; no OS split */
    static const int gap[] = { INS, ACT, DEP, SFE };
    use(gap, 4); nlev = 0; price_ok = 0; can_system = have_cpu_clock = 0; peak_ipc = 1; r = row("gap9", ms, ms, 0, C, 3e7, 0, 0, 0, 0, 5e6); r.c[ACT] = 5e7; r.c[DEP] = 1e7; r.delay = -1;
    s = split_time(&r);
    CHECK(fabs(s.cat[C_WAITING] - 0.5) < 1e-6 && isnan(s.cat[C_SYSTEM]) && fabs(total(r) - 1) < 0.02, "GAP9 kind: asleep half the time, SYSTEM is n/m", "WAITING %.0f%%, sum %.0f%%", 100 * s.cat[C_WAITING], 100 * total(r));
    /* a marked wait for an accelerator that the program polls */
    static const int pi[] = { M1, M2, M3, SBE, SFE, INS };
    use(pi, 6); can_system = have_cpu_clock = 1; r = row("device:gpu", ms, ms, 0, C, 2e8, 10, 5, 1, 1e6, 0);
    CHECK(!strcmp(label(r), "WAITING / device"), "a polled device wait, marked by the program", "%s", label(r));
}

int main(void) {
    windows(); prices(); pi5(); close_shares(); detail_pass(); front_end(); causes_file(); others();
    printf("\n%s (%d failed)\n", bad ? "FAIL" : "PASS", bad);
    return bad != 0;
}
