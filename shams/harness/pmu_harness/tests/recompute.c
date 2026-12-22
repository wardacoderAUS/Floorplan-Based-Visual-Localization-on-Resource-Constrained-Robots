/* recompute.c - applies the method of the CURRENT pmu.c to the counts of a run that was saved earlier.
 *
 *     gcc -O2 tests/recompute.c -o /tmp/recompute -pthread -lm            (from pmu_harness)
 *     [PMU_CAUSES=pass2.csv:pass4.csv] /tmp/recompute run.csv run.txt > new.csv
 *
 * run.csv: the counts and times. run.txt: what the same run printed; the prices are read from it. Nothing is
 * measured: this shows what a changed method makes of old counts, and is no substitute for a new run.
 * An instruction miss had no price before the current method; it is then charged like a data miss.      */
#include "../pmu.c"

static double after(const char *text, const char *key) { const char *p = strstr(text, key); return p ? atof(p + strlen(key)) : 0; }

int main(int argc, char *argv[]) {
    static char text[1 << 20], line[4096];
    FILE *f = argc == 3 ? fopen(argv[2], "r") : NULL, *in = argc == 3 ? fopen(argv[1], "r") : NULL;
    if (!f || !in) { fprintf(stderr, "usage: recompute run.csv run.txt > new.csv\n"); return 1; }
    text[fread(text, 1, sizeof text - 1, f)] = 0; fclose(f);

    /* the prices of that run */
    peak_ipc = after(text, "| peak "); fp_wait = after(text, "fp result +"); miss_price = after(text, "mispredict +");
    walk_price = after(text, "page walk +"); imiss_price = after(text, "instruction miss +"); fault_ns = 1000 * after(text, "page fault ");
    for (const char *p = strstr(text, "\nlevels:"), *end = p ? strchr(p + 1, '\n') : NULL; p && nlev < NLV; nlev++) {
        const char *a = strchr(p + 1, '+'), *b = a ? strchr(a + 1, '+') : NULL;
        if (!b || b > end) break;
        alone[nlev] = atof(a + 1); together[nlev] = atof(b + 1); p = b;
    }
    price_ok = nlev > 0; if (imiss_price <= 0) imiss_price = alone[0];
    for (int i = 0; i < nlev; i++) lev[i] = nlev == 3 ? M1 + i : nlev == 2 ? M1 + i : M1;

    /* the counts, row by row */
    char *head[80], *cell[80]; static char first[4096]; int nh = 0;
    if (!fgets(first, sizeof first, in)) return 1;
    first[strcspn(first, "\r\n")] = 0;
    for (char *p = first; p && nh < 80; ) { head[nh++] = p; p = strchr(p, ','); if (p) *p++ = 0; }
#define COL(name) ({ int at_ = -1; for (int i_ = 0; i_ < nh; i_++) if (!strcmp(head[i_], name)) at_ = i_; at_; })
#define VAL(name) ({ int c_ = COL(name); c_ >= 0 && c_ < n && cell[c_][0] ? atof(cell[c_]) : NM; })
    csv_header(stdout);
    const char *causes = getenv("PMU_CAUSES"); FILE *out = stdout;
    if (causes && *causes) { fflush(stdout); stdout = stderr; causes_load(causes); stdout = out; }
    while (fgets(line, sizeof line, in)) {
        int n = 0; line[strcspn(line, "\r\n")] = 0;
        for (char *p = line; p && n < 80; ) { cell[n++] = p; p = strchr(p, ','); if (p) *p++ = 0; }
        row_t r; memset(&r, 0, sizeof r); snprintf(r.name, 32, "%.31s", cell[COL("section")]);
        double wait = VAL("waiting_pct"), sys = VAL("system_pct"), pre = VAL("preempted_pct"), faults = VAL("page_faults");
        r.wall = VAL("time_ms") * 1e6; r.runs = VAL("runs"); r.run = r.wall * (1 - (isnan(wait) ? 0 : wait) / 100);
        r.delay = isnan(pre) ? -1 : r.wall * pre / 100; r.faults = isnan(faults) ? 0 : faults;
        r.mux = (long)VAL("scaled"); r.lost = (long)VAL("lost"); r.neg = (long)VAL("backwards");
        memset(on, 0, sizeof on);
        for (int k = 0; k < NC; k++) { double v = VAL(cname[k]); if (!isnan(v)) { on[k] = 1; r.c[k] = v; } }
        have_cpu_clock = !isnan(wait); can_system = !isnan(sys); pass = (int)VAL("pass");
        ns_per_cycle = r.c[CYC] > 0 ? (r.run - (isnan(sys) ? 0 : sys) * r.wall / 100) / r.c[CYC] : 0;   /* the clock of this row */
        causes_apply(&r, cell[COL("thread")], r.name);
        csv_row(stdout, cell[COL("thread")], &r);
    }
    return 0;
}
