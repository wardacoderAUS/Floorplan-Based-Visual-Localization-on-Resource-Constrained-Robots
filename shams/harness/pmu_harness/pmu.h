/* pmu.h - explain where the time goes, in any program, on any board.
 * Same source on Linux boards (Raspberry Pi 5, Jetson Nano), ESP32-P4 (ESP-IDF) and
 * GAP9 (GAP SDK / PMSIS).
 *
 * Three ways to use it:
 *   1. Whole program, unchanged (Linux):   ./pmurun ./program args
 *   2. Board only, no program (Linux):     ./pmurun
 *   3. CHECKPOINTS inside any program: add calls around the parts to diagnose.
 *        pmu_start("load_map");  load_map();  pmu_stop("load_map");
 *      or, for consecutive parts:
 *        pmu_checkpoint("init");     ...init code...
 *        pmu_checkpoint("compute");  ...compute code...
 *        pmu_checkpoint(NULL);       (end the last part)
 *      The first call runs the hardware sweep; on Linux the report prints when the program exits
 *      (on microcontrollers, and at any time, call pmu_report()). PMU_CSV=results.csv also
 *      saves a CSV.
 *      A name starting with "device:" marks a wait for a GPU, accelerator or DMA transfer, so
 *      that polling it is reported as WAITING and not as COMPUTE.
 *
 * A core has few counters (6 on the Raspberry Pi 5). They are used in groups that fit, one per
 * run: PMU_PASS=1 (default) splits the time into causes, PMU_PASS=2,3,... add details.     */
#ifndef PMU_H
#define PMU_H
#include <stddef.h>
#ifdef __cplusplus
extern "C" {
#endif

/* ---- checkpoints: measure any part of any program, any number of times ---- */
void  pmu_start(const char *name);             /* start a named section (may nest or repeat) */
void  pmu_stop(const char *name);              /* end it; each run is added to its totals    */
void  pmu_checkpoint(const char *name);        /* end this thread's previous checkpoint section
                                                  and start `name`; NULL just ends it        */
void  pmu_report(void);                        /* print the tables (also done at exit)       */
int   pmu_save_csv(const char *path);          /* one line per thread and section            */

/* ---- set-up (optional: the first checkpoint does it) ---- */
int   pmu_init(void);                          /* find counters, measure this board (sweep)  */
void  pmu_thread(const char *name);            /* name the calling thread in the report      */
void  pmu_thread_done(void);                   /* the calling thread stops being measured    */

/* ---- whole program / one call ---- */
int   pmu_run(char *argv[]);                   /* Linux: run a program unchanged, profile every
                                                  thread it creates (see pmurun.c)           */
void  pmu_profile(const char *name, void (*fn)(void));   /* any board: profile one call       */

/* ---- helpers for test programs ---- */
void  pmu_sleep_us(unsigned us);
void *pmu_big_buffer(size_t *bytes);           /* buffer in the board's slowest memory       */
int   pmu_spawn(int n, const char *name, void (*fn)(int id));   /* n threads on THIS core   */
void  pmu_join(void);

#ifdef __cplusplus
}
/* C++: one line measures a whole scope, e.g. inside a function of ORB-SLAM3:
 *     void Tracking::Track() { PMU_SCOPE("track"); ... }                               */
struct pmu_scope_t {
    const char *n;
    explicit pmu_scope_t(const char *name) : n(name) { pmu_start(n); }
    ~pmu_scope_t() { pmu_stop(n); }
};
#define PMU_CAT2(a, b) a##b
#define PMU_CAT(a, b) PMU_CAT2(a, b)
#define PMU_SCOPE(name) pmu_scope_t PMU_CAT(pmu_scope_, __COUNTER__)(name)
#endif
#endif
