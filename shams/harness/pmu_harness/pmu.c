/* pmu.c - see pmu.h.
 *
 * PART A (platform layer) is the only part that differs per board. It answers:
 *   - which counters exist, how many run at once, and how to read them
 *   - the clocks
 *   - which threads/tasks used the core, and for how long
 *   - which kinds of memory the board has, and how to allocate in each
 * PART B (the method) is identical on every board:
 *   1. TEST       try every counter on loops whose answer is known; keep only those that work
 *   2. PASSES     put the counters in groups that fit the hardware, so none is ever estimated
 *                 by taking turns; the first group explains the time, the others add detail
 *   3. PRICES     measure what one access costs at each memory level, one level at a time
 *   4. MEASURE    read the counters at the start and end of each section, per thread
 *   5. EXPLAIN    split the time into causes; say what is measured, estimated or not measured */
#define _GNU_SOURCE
#include "pmu.h"
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Counters, named by role. Each is optional.
 *   CYC cycles   INS instructions finished
 *   M1 M2 M3  misses of the 1st / 2nd / 3rd data-cache level (the data came from further away)
 *   SBE  cycles in which nothing could be issued because of the back end: waiting for data,
 *        for the result of an earlier instruction, or for a busy unit (ALL causes together)
 *   SBM  the part of SBE that was waiting for memory (newer cores only)
 *   SFE  cycles in which nothing could be issued because no instruction had arrived
 *   DEP  cycles lost waiting for the result of an earlier instruction (GAP9)
 *   ACT  cycles in which the core was not asleep (GAP9)
 *   BMP mispredicted branches   I1 I2 instruction-cache misses   DTW ITW page-table walks for
 *   data / instructions   FOP VOP LD ST IOP BR  fp, simd, load, store, integer, branch ops   */
enum { CYC, INS, M1, M2, M3, SBE, SBM, SFE, DEP, ACT, BMP, FOP, VOP, DTW, LD, ST, IOP, BR, I1, I2, ITW, NC };
static const char *cname[NC] = { "cycles", "instructions", "L1D-misses", "L2-misses", "L3-misses",
    "stall-backend", "stall-memory", "stall-frontend", "stall-dependency", "active-cycles", "mispredicts",
    "fp-ops", "simd-ops", "data-walks", "loads", "stores", "int-ops", "branches", "L1I-misses", "L2I-misses", "instr-walks" };
#define NLV  3                                 /* data-cache miss levels M1..M3            */
#define MAXS 32                                /* named sections (checkpoints) per thread  */
#define MAXT 16                                /* threads that use checkpoints             */
#define MAXU 24                                /* threads/tasks seen on the core           */
#define MAXG 16                                /* counters in one group                    */
#define MAXPASS 8
#define NM   NAN                               /* "not measured": never written as 0       */
static int works[NC];                          /* passed its test on this board            */
static int on[NC];                             /* being counted in this pass               */
static int have_cpu_clock;                     /* can we tell running from waiting?        */
static int can_system;                         /* can we tell the OS from the program?     */
/* Scope. Per-thread counters are MEASURED for each thread. Counters of the whole core (every
 * task on it), or of a cache shared by several cores, cannot be split between threads by the
 * hardware: values derived from them are ESTIMATES.                                       */
static int counters_per_core;                  /* 1: counters count everything on the core */
static int cache_cpus[NLV];                    /* cores sharing cache level 1..3 (0: unknown) */
typedef struct { const char *name; int caps; size_t max; } region_t;

/* one group of counters: they always count together, over exactly the same instants */
typedef struct { int n, key[MAXG], fd[MAXG]; } grp_t;
/* One photo of an instant. ena/run: ns the group was wanted / was really counting.        */
typedef struct { uint64_t c[NC], ena, run, cpu, wall, delay, faults; } snap_t;
/* The difference of two photos. mux: the group took turns with someone else's counters and
 * the counts were scaled; lost: it never counted; neg: a count went backwards.            */
typedef struct { double c[NC], cpu, cpu_ok, wall, delay, faults; long mux, lost, neg; } delta_t;
/* who used the core: running time so far of each thread/task, and the core's idle time */
typedef struct { int n, cpu; char name[MAXU][16]; uint64_t key[MAXU], ns[MAXU], wall; int64_t idle; } core_t;
/* everything kept for one thread of the measured program */
typedef struct {
    char name[16]; int active, watch;          /* watch: also record who used the core */
    char sname[MAXS][32]; int nsec, cur;       /* section names; cur = open checkpoint (-1: none) */
    grp_t g; int schedfd; uint32_t cpu_last; uint64_t cpu_total;
    snap_t start[MAXS]; delta_t tot[MAXS]; long runs[MAXS];
    core_t cstart; char uname[MAXS][MAXU][16]; double uns[MAXS][MAXU], uwall[MAXS], uidle[MAXS]; int un[MAXS];
} thr_t;
static thr_t threads[MAXT];
static int nthreads;
#if defined(ESP_PLATFORM) || defined(__linux__)
static __thread thr_t *me;                     /* the calling thread's slot */
#else
static thr_t *me;                              /* one thread only (GAP9 main core) */
#endif

/* ============================== PART A: platforms ==============================
 * Each platform provides: regions, region_alloc/free, now_ns, cpu_ns, core_read, waits_read,
 * pmu_sleep_us, pmu_spawn/join, set_thread_name, page_bytes, board_info,
 * group_size (how many counters run at once), group_open/close, group_read.               */

#if defined(ESP_PLATFORM)                                   /* ---- ESP32, ESP32-P4 ---- */
#include "esp_cpu.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#if defined(__has_include)
#  if __has_include("esp_cache_cnt.h")                       /* ESP-IDF with cache counters */
#    include "esp_cache_cnt.h"
#    define PMU_ESP_CACHE_CNT 1
#  endif
#endif
#define PMU_STEPS 200000                                    /* shorter loops on a microcontroller */
#define WRAP32 1                                            /* counters are 32-bit                */
#define CORE_UNIT_NS 1000                                   /* task run times are in us           */
static region_t regions[] = {
#ifdef MALLOC_CAP_TCM
    { "TCM",      MALLOC_CAP_TCM, 8 << 10 },
#endif
    { "internal", MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT, 256 << 10 },
    { "PSRAM",    MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT, 4 << 20 },
};
static void *region_alloc(const region_t *r, size_t n) { return heap_caps_aligned_alloc(64, n, r->caps); }
static void  region_free(const region_t *r, void *p, size_t n) { (void)r; (void)n; heap_caps_free(p); }
static uint64_t now_ns(void) { return (uint64_t)esp_timer_get_time() * 1000; }
#if defined(CONFIG_FREERTOS_GENERATE_RUN_TIME_STATS) && defined(CONFIG_FREERTOS_USE_TRACE_FACILITY) && \
    defined(CONFIG_FREERTOS_RUN_TIME_STATS_USING_ESP_TIMER)
#define PMU_ESP_TASK_CLOCK 1               /* FreeRTOS counts how long each task has run (in us) */
static uint64_t cpu_ns(thr_t *t) {
    TaskStatus_t st;
    taskYIELD();                           /* close the current time slice: counter is now up to date */
    vTaskGetInfo(NULL, &st, pdFALSE, eRunning);
    uint32_t now = (uint32_t)st.ulRunTimeCounter;
    t->cpu_total += (uint32_t)(now - t->cpu_last); t->cpu_last = now;   /* survives 32-bit wrap */
    return t->cpu_total * 1000;
}
static void core_read(core_t *c) {         /* every task's running time, from the same statistics */
    static TaskStatus_t st[MAXU];
    taskYIELD();
    int n = (int)uxTaskGetSystemState(st, MAXU, NULL), me_core = esp_cpu_get_core_id();
    c->n = 0; c->idle = -1; c->cpu = me_core; c->wall = now_ns();
    for (int i = 0; i < n; i++) {
#ifdef CONFIG_FREERTOS_VTASKLIST_INCLUDE_COREID
        if (st[i].xCoreID != me_core && st[i].xCoreID != tskNO_AFFINITY) continue;   /* other core */
#endif
        snprintf(c->name[c->n], 16, "%s", strncmp(st[i].pcTaskName, "IDLE", 4) ? st[i].pcTaskName : "idle");
        c->key[c->n] = (uintptr_t)st[i].xHandle;
        c->ns[c->n] = (uint32_t)st[i].ulRunTimeCounter;           /* us, 32-bit */
        c->n++;
    }
}
#else
static uint64_t cpu_ns(thr_t *t) { (void)t; return now_ns(); }  /* no per-task clock: waiting is not separable */
static void core_read(core_t *c) { c->n = 0; c->idle = -1; c->cpu = 0; c->wall = now_ns(); }
#endif
void pmu_sleep_us(unsigned us) {                          /* at least one RTOS tick (set FREERTOS_HZ=1000) */
    TickType_t t = pdMS_TO_TICKS((us + 999) / 1000); vTaskDelay(t ? t : 1); }
/* spawn: tasks on this core at this task's priority, so FreeRTOS time-slices them */
static volatile int alive; static void (*spawn_fn)(int);
static void spawn_task(void *a) {
    pmu_thread(pcTaskGetName(NULL));                        /* measured under its task name */
    spawn_fn((int)(intptr_t)a); pmu_thread_done(); alive--; vTaskDelete(NULL);
}
int pmu_spawn(int n, const char *name, void (*fn)(int id)) {
    spawn_fn = fn;
    for (int i = 0; i < n; i++) {
        char nm[16]; snprintf(nm, sizeof nm, "%s%d", name, i + 1);
        if (xTaskCreatePinnedToCore(spawn_task, nm, 4096, (void *)(intptr_t)i, uxTaskPriorityGet(NULL),
                                    NULL, esp_cpu_get_core_id()) == pdPASS) alive++;
    }
    return alive;
}
void pmu_join(void) { while (alive > 0) vTaskDelay(1); }
static void set_thread_name(const char *name) { (void)name; }   /* FreeRTOS names are set at creation */
static size_t page_bytes(void) { return 0; }                /* no page tables */
static void waits_read(thr_t *t, uint64_t *delay, uint64_t *faults) { (void)t; *delay = *faults = 0; }
static void board_info(void) {
    counters_per_core = 1;                                  /* cycles, instret, cache counters: whole core */
    cache_cpus[0] = 2; cache_cpus[1] = 2;                   /* ESP32-P4: the L1 data cache and the L2 cache */
#ifdef PMU_ESP_TASK_CLOCK                                   /* both serve the two cores                     */
    have_cpu_clock = 1;
#endif
#ifdef PMU_ESP_CACHE_CNT
    esp_cache_cnt_start();
#endif
}
static int group_size(void) { return MAXG; }                /* every counter has its own hardware */
static int event_exists(int k) {
#if defined(__riscv)
    if (k == INS) return 1;                                 /* RISC-V instret (Zicntr); see note in README */
#endif
#ifdef PMU_ESP_CACHE_CNT
    for (size_t u = 0; u < esp_cache_cnt_num_units(); u++) {
        esp_cache_cnt_unit_info_t info;
        if (esp_cache_cnt_get_unit_info(u, &info) != ESP_OK) continue;
        int instr = info.traffic_type == CACHE_PROFILE_TRAFFIC_INST, far = info.cache_level > 1;
        if (k == (instr ? (far ? I2 : I1) : (far ? M2 : M1))) return 1;
    }
#endif
    return 0;
}
static int  group_open(grp_t *g, const int *key, int n, int tid) {
    (void)tid; g->n = 0;
    g->key[g->n++] = CYC;
    for (int i = 0; i < n && g->n < MAXG; i++) if (event_exists(key[i])) g->key[g->n++] = key[i];
    return g->n - 1 == n ? 0 : -1;
}
static void group_close(grp_t *g) { g->n = 0; }
static void group_read(const grp_t *g, snap_t *s) {
    (void)g; memset(s->c, 0, sizeof s->c); s->ena = s->run = 0;
    s->c[CYC] = esp_cpu_get_cycle_count();
#if defined(__riscv)
    uint32_t ins; __asm__ volatile("rdinstret %0" : "=r"(ins)); s->c[INS] = ins;
#endif
#ifdef PMU_ESP_CACHE_CNT
    int core = esp_cpu_get_core_id();
    for (size_t u = 0; u < esp_cache_cnt_num_units(); u++) {   /* line fills = true misses. Instruction */
        esp_cache_cnt_unit_info_t info; esp_cache_cnt_data_t d;   /* and data caches are kept apart      */
        if (esp_cache_cnt_get_unit_info(u, &info) != ESP_OK || esp_cache_cnt_get(u, &d) != ESP_OK) continue;
        if (!(d.valid_mask & ESP_CACHE_CNT_VALID_LINE_FILLS)) continue;
        if (info.core_id != core && info.core_id != -1) continue;
        int instr = info.traffic_type == CACHE_PROFILE_TRAFFIC_INST, far = info.cache_level > 1;
        s->c[instr ? (far ? I2 : I1) : (far ? M2 : M1)] += d.line_fills;
    }
#endif
}

#elif defined(__has_include) && __has_include("pmsis.h")      /* ---- GAP9 (PMSIS) ---- */
#include "pmsis.h"
#define PMU_STEPS 200000
#define WRAP32 1
#define CORE_UNIT_NS 1
static region_t regions[] = { { "L2", 0, 512 << 10 } };     /* main core (FC) sees L2 directly */
static void *region_alloc(const region_t *r, size_t n) { (void)r; return pi_l2_malloc(n); }
static void  region_free(const region_t *r, void *p, size_t n) { (void)r; pi_l2_free(p, n); }
static uint64_t now_ns(void) { return (uint64_t)pi_time_get_us() * 1000; }
static uint64_t cpu_ns(thr_t *t) { (void)t; return now_ns(); }
static void core_read(core_t *c) { c->n = 0; c->idle = -1; c->cpu = 0; c->wall = now_ns(); }
void pmu_sleep_us(unsigned us) { pi_time_wait_us(us); }
int  pmu_spawn(int n, const char *name, void (*fn)(int id)) { (void)n; (void)name; (void)fn; return 0; }  /* no scheduler */
void pmu_join(void) { }
static void set_thread_name(const char *name) { (void)name; }
static size_t page_bytes(void) { return 0; }
static void waits_read(thr_t *t, uint64_t *delay, uint64_t *faults) { (void)t; *delay = *faults = 0; }
static void board_info(void) { counters_per_core = 1; }     /* one thread only, so nothing to split */
/* The core counts cycles and ONE other event at a time, so the code is run once per event and
 * the counts are put together (pmu_profile does this). Events: PMSIS pi_perf_event_e.      */
static int group_size(void) { return 1; }
static int gap_event(int k) {
    switch (k) {
        case INS: return PI_PERF_INSTR;     case ACT: return PI_PERF_ACTIVE_CYCLES;
        case DEP: return PI_PERF_LD_STALL;  case SFE: return PI_PERF_IMISS;
        case LD:  return PI_PERF_LD;        case ST:  return PI_PERF_ST;
        case BR:  return PI_PERF_BRANCH;    default:  return -1;
    }
}
static int  group_open(grp_t *g, const int *key, int n, int tid) {
    (void)tid; g->n = 0; g->key[g->n++] = CYC;
    uint32_t mask = 1u << PI_PERF_CYCLES;
    for (int i = 0; i < n; i++) if (gap_event(key[i]) >= 0) { g->key[g->n++] = key[i]; mask |= 1u << gap_event(key[i]); }
    if (g->n - 1 != n) return -1;
    pi_perf_conf(mask); pi_perf_reset(); pi_perf_start();
    return 0;
}
static void group_close(grp_t *g) { g->n = 0; pi_perf_stop(); }
static void group_read(const grp_t *g, snap_t *s) {
    memset(s->c, 0, sizeof s->c); s->ena = s->run = 0;
    s->c[CYC] = pi_perf_read(PI_PERF_CYCLES);
    for (int i = 1; i < g->n; i++) s->c[g->key[i]] = pi_perf_read(gap_event(g->key[i]));
}

#elif defined(__linux__)                                    /* ---- Jetson, Raspberry Pi, Linux PC ---- */
#include <linux/perf_event.h>
#include <dirent.h>
#include <fcntl.h>
#include <glob.h>
#include <pthread.h>
#include <sched.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#define PMU_STEPS 2000000
#define WRAP32 0
#define CORE_UNIT_NS 1
static region_t regions[] = { { "RAM", 0, 64 << 20 } };     /* caches are found by size, not by place */
static void *region_alloc(const region_t *r, size_t n) { (void)r; return aligned_alloc(64, n); }
static void  region_free(const region_t *r, void *p, size_t n) { (void)r; (void)n; free(p); }
static uint64_t clk(clockid_t id) { struct timespec t; clock_gettime(id, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }
static uint64_t now_ns(void) { return clk(CLOCK_MONOTONIC_RAW); }
static uint64_t cpu_ns(thr_t *t) { (void)t; return clk(CLOCK_THREAD_CPUTIME_ID); }   /* only while this thread runs */
void pmu_sleep_us(unsigned us) { usleep(us); }
static uint64_t read_u64(const char *path) {                /* first number in a small /proc or /sys file */
    FILE *f = fopen(path, "r"); unsigned long long v = 0;
    if (f) { if (fscanf(f, "%llu", &v) != 1) v = 0; fclose(f); }
    return v;
}
/* who used the core: running time of every thread of this program (/proc/self/task/<tid>/schedstat,
 * first number = ns run), and this core's idle time (cpuidle, us; up to date because we are running) */
static void core_read(core_t *c) {
    char p[300]; pid_t self = (pid_t)syscall(SYS_gettid);
    c->n = 0; c->cpu = sched_getcpu(); c->wall = now_ns();
    DIR *d = opendir("/proc/self/task"); struct dirent *e;
    while (d && (e = readdir(d)) && c->n < MAXU) {
        if (e->d_name[0] == '.') continue;
        pid_t tid = (pid_t)atoi(e->d_name);
        snprintf(p, sizeof p, "/proc/self/task/%s/comm", e->d_name);
        FILE *f = fopen(p, "r"); if (!f) continue;
        if (!fgets(c->name[c->n], 16, f)) c->name[c->n][0] = 0;
        fclose(f); c->name[c->n][strcspn(c->name[c->n], "\n")] = 0;
        snprintf(p, sizeof p, "/proc/self/task/%s/schedstat", e->d_name);
        c->ns[c->n] = tid == self ? clk(CLOCK_THREAD_CPUTIME_ID) : read_u64(p);   /* own thread: exact */
        if (tid == self && me) snprintf(c->name[c->n], 16, "%s", me->name);
        c->key[c->n++] = (uint64_t)tid;
    }
    if (d) closedir(d);
    glob_t g; c->idle = -1;
    snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/cpuidle/state*/time", c->cpu);
    if (glob(p, 0, NULL, &g) == 0) {
        c->idle = 0;
        for (size_t i = 0; i < g.gl_pathc; i++) c->idle += (int64_t)read_u64(g.gl_pathv[i]) * 1000;
        globfree(&g);
    }
}
/* spawn: threads pinned to this thread's core, so the scheduler must switch between them */
static pthread_t sp_th[MAXT]; static int sp_n; static void (*spawn_fn)(int); static const char *sp_name;
static void *spawn_thread(void *a) {
    char nm[16]; snprintf(nm, sizeof nm, "%s%d", sp_name, (int)(intptr_t)a + 1);
    pmu_thread(nm);                                         /* measured under its own name */
    spawn_fn((int)(intptr_t)a); pmu_thread_done(); return NULL;
}
int pmu_spawn(int n, const char *name, void (*fn)(int id)) {
    cpu_set_t one; CPU_ZERO(&one); CPU_SET(sched_getcpu(), &one);
    sched_setaffinity(0, sizeof one, &one);                 /* stay on this core ...            */
    pthread_attr_t at; pthread_attr_init(&at);
    pthread_attr_setaffinity_np(&at, sizeof one, &one);     /* ... and put the new threads on it */
    spawn_fn = fn; sp_name = name;
    for (sp_n = 0; sp_n < n && sp_n < MAXT; sp_n++)
        if (pthread_create(&sp_th[sp_n], &at, spawn_thread, (void *)(intptr_t)sp_n) != 0) break;
    pthread_attr_destroy(&at);
    return sp_n;
}
void pmu_join(void) { for (int i = 0; i < sp_n; i++) pthread_join(sp_th[i], NULL); sp_n = 0; }
static void set_thread_name(const char *name) { pthread_setname_np(pthread_self(), name); }
static size_t page_bytes(void) { return (size_t)sysconf(_SC_PAGESIZE); }
/* for the calling thread: ns spent ready but without a core (the kernel's schedstat), page faults */
static void waits_read(thr_t *t, uint64_t *delay, uint64_t *faults) {
    char b[96]; unsigned long long ran, wait; ssize_t n;
    if (t->schedfd == 0) {                                        /* first use: open it once */
        snprintf(b, sizeof b, "/proc/self/task/%d/schedstat", (int)syscall(SYS_gettid));
        t->schedfd = open(b, O_RDONLY | O_CLOEXEC);
    }
    *delay = 0;
    if (t->schedfd > 0 && (n = pread(t->schedfd, b, sizeof b - 1, 0)) > 0) {
        b[n] = 0; if (sscanf(b, "%llu %llu", &ran, &wait) == 2 && ran > 0) *delay = wait + 1;   /* 0 = unknown */
    }
    struct rusage u; *faults = getrusage(RUSAGE_THREAD, &u) == 0 ? (uint64_t)(u.ru_minflt + u.ru_majflt) : 0;
}
/* which cores share each cache level: /sys/devices/system/cpu/cpu0/cache/indexN/ */
static int count_cpus(const char *list) {                   /* "0-3,6" -> 5 */
    int n = 0; const char *p = list;
    while (*p) {
        int a = (int)strtol(p, (char **)&p, 10), b = a;
        if (*p == '-') b = (int)strtol(p + 1, (char **)&p, 10);
        n += b - a + 1;
        while (*p == ',' || *p == '\n' || *p == ' ') p++;
        if (*p && (*p < '0' || *p > '9')) break;
    }
    return n;
}
static void cache_topology(void) {
    char p[128], buf[256];
    for (int i = 0; i < 8; i++) {
        snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu0/cache/index%d/level", i);
        int level = (int)read_u64(p);
        if (level < 1 || level > NLV) continue;
        snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu0/cache/index%d/type", i);
        FILE *f = fopen(p, "r"); if (!f) continue;
        if (!fgets(buf, sizeof buf, f)) buf[0] = 0;
        fclose(f);
        if (!strncmp(buf, "Instruction", 11)) continue;    /* data or unified caches only */
        snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu0/cache/index%d/shared_cpu_list", i);
        if (!(f = fopen(p, "r"))) continue;
        if (fgets(buf, sizeof buf, f)) cache_cpus[level - 1] = count_cpus(buf);
        fclose(f);
    }
}
static void board_info(void) { cache_topology(); have_cpu_clock = 1; }

/* The events to try, by role. Being listed here proves nothing: each one must pass a test on a
 * known loop before it is used (test_events). The kernel's own list in /sys is not used: it
 * leaves out the events numbered 0x40-0x3FFF (loads, fp ...) even on cores that have them.  */
static struct { int k; uint32_t type; uint64_t cfg; } evs[] = {
    { CYC, PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES },
    { INS, PERF_TYPE_HARDWARE, PERF_COUNT_HW_INSTRUCTIONS },
#if defined(__aarch64__)                                    /* Arm PMUv3 event numbers              */
    { M1,  PERF_TYPE_RAW, 0x03 },   /* L1D_CACHE_REFILL */    { M2,  PERF_TYPE_RAW, 0x17 },   /* L2D_CACHE_REFILL  */
    { M3,  PERF_TYPE_RAW, 0x2A },   /* L3D_CACHE_REFILL */    { SBE, PERF_TYPE_RAW, 0x24 },   /* STALL_BACKEND     */
    { SBM, PERF_TYPE_RAW, 0x4005 }, /* STALL_BACKEND_MEM */   { SFE, PERF_TYPE_RAW, 0x23 },   /* STALL_FRONTEND    */
    { BMP, PERF_TYPE_RAW, 0x10 },   /* BR_MIS_PRED */         { BR,  PERF_TYPE_RAW, 0x21 },   /* BR_RETIRED        */
    { FOP, PERF_TYPE_RAW, 0x75 },   /* VFP_SPEC */            { VOP, PERF_TYPE_RAW, 0x74 },   /* ASE_SPEC          */
    { LD,  PERF_TYPE_RAW, 0x70 },   /* LD_SPEC */             { ST,  PERF_TYPE_RAW, 0x71 },   /* ST_SPEC           */
    { IOP, PERF_TYPE_RAW, 0x73 },   /* DP_SPEC */             { DTW, PERF_TYPE_RAW, 0x34 },   /* DTLB_WALK         */
    { ITW, PERF_TYPE_RAW, 0x35 },   /* ITLB_WALK */           { I1,  PERF_TYPE_RAW, 0x01 },   /* L1I_CACHE_REFILL  */
#else                                                       /* other Linux machines: generic events */
#define HWC(cache, op, res) ((cache) | ((op) << 8) | ((res) << 16))
    { M1,  PERF_TYPE_HW_CACHE, HWC(PERF_COUNT_HW_CACHE_L1D, PERF_COUNT_HW_CACHE_OP_READ, PERF_COUNT_HW_CACHE_RESULT_MISS) },
    { M3,  PERF_TYPE_HW_CACHE, HWC(PERF_COUNT_HW_CACHE_LL, PERF_COUNT_HW_CACHE_OP_READ, PERF_COUNT_HW_CACHE_RESULT_MISS) },
    { SBE, PERF_TYPE_HARDWARE, PERF_COUNT_HW_STALLED_CYCLES_BACKEND },
    { SFE, PERF_TYPE_HARDWARE, PERF_COUNT_HW_STALLED_CYCLES_FRONTEND },
    { LD,  PERF_TYPE_HW_CACHE, HWC(PERF_COUNT_HW_CACHE_L1D, PERF_COUNT_HW_CACHE_OP_READ, PERF_COUNT_HW_CACHE_RESULT_ACCESS) },
    { ST,  PERF_TYPE_HW_CACHE, HWC(PERF_COUNT_HW_CACHE_L1D, PERF_COUNT_HW_CACHE_OP_WRITE, PERF_COUNT_HW_CACHE_RESULT_ACCESS) },
    { BR,  PERF_TYPE_HARDWARE, PERF_COUNT_HW_BRANCH_INSTRUCTIONS },
    { BMP, PERF_TYPE_HARDWARE, PERF_COUNT_HW_BRANCH_MISSES },
#endif
};
/* one counter for one thread (tid 0 = the calling thread); lead: the group it belongs to */
static int perf_open(uint32_t type, uint64_t cfg, pid_t tid, int lead, int kernel_too) {
    struct perf_event_attr a;
    memset(&a, 0, sizeof a);
    a.size = sizeof a; a.type = type; a.config = cfg;
    a.read_format = PERF_FORMAT_GROUP | PERF_FORMAT_TOTAL_TIME_ENABLED | PERF_FORMAT_TOTAL_TIME_RUNNING;
    a.exclude_kernel = !kernel_too; a.exclude_hv = 1;              /* normally: only the program's own code */
    return (int)syscall(SYS_perf_event_open, &a, tid, -1, lead, PERF_FLAG_FD_CLOEXEC);
}
static void group_close(grp_t *g) { for (int i = g->n - 1; i >= 0; i--) close(g->fd[i]); g->n = 0; }
/* open cycles + the n counters in key[] as ONE group: Linux then counts all of them or none,
 * and one read returns all of them for the same instant. -1 if they do not fit together.    */
static int group_open(grp_t *g, const int *key, int n, int tid) {
    g->n = 0;
    for (int i = -1; i < n; i++) {
        int k = i < 0 ? CYC : key[i], fd = -1;
        for (size_t e = 0; e < sizeof evs / sizeof evs[0] && fd < 0; e++)
            if (evs[e].k == k) fd = perf_open(evs[e].type, evs[e].cfg, tid, g->n ? g->fd[0] : -1, 0);
        if (fd < 0 || g->n == MAXG) { if (fd >= 0) close(fd); group_close(g); return -1; }
        g->key[g->n] = k; g->fd[g->n++] = fd;
    }
    return 0;
}
static void group_read(const grp_t *g, snap_t *s) {
    uint64_t r[3 + MAXG];                                          /* how many, enabled, running, counts */
    memset(s->c, 0, sizeof s->c); s->ena = s->run = 0;
    if (!g->n || read(g->fd[0], r, sizeof r) < (ssize_t)((3 + g->n) * sizeof r[0])) return;
    s->ena = r[1]; s->run = r[2];
    for (int i = 0; i < g->n; i++) s->c[g->key[i]] = r[3 + i];
}
/* how many counters can run at once, found by trying: grow a group until it no longer counts */
static int group_size(void) {
    int key[MAXG], n = 0;
    while (n < MAXG - 1) {
        grp_t g; snap_t a, b; volatile uint32_t x = 0;
        key[n] = INS;
        if (group_open(&g, key, n + 1, 0) != 0) break;
        group_read(&g, &a); for (int i = 0; i < 20000; i++) x += i;
        group_read(&g, &b); group_close(&g);
        if (b.run == a.run || b.c[INS] == a.c[INS]) break;
        n++;
    }
    return n;
}

#else
#error "pmu.c: unknown platform (supported: Linux, ESP-IDF, GAP9/PMSIS)"
#endif


#define NREG (int)(sizeof regions / sizeof regions[0])

/* ============================== PART B: the method ============================== */

/* The photo at the start reads the counters LAST and the one at the end reads them FIRST, so the
 * cost of taking photos stays outside the counted window. */
static void take_start(thr_t *t, snap_t *s) {
    waits_read(t, &s->delay, &s->faults); s->wall = now_ns(); s->cpu = cpu_ns(t); group_read(&t->g, s);
}
static void take_end(thr_t *t, snap_t *s) {
    group_read(&t->g, s); s->cpu = cpu_ns(t); s->wall = now_ns(); waits_read(t, &s->delay, &s->faults);
}
/* The difference of two photos. Each window is judged by itself: if the group counted only part
 * of the window (another program was using the counters), THIS window's counts are scaled by THIS
 * window's own times. The subtraction is signed, so a count that went backwards is seen and
 * reported, not turned into a huge number.                                                  */
static void sub(const snap_t *a, const snap_t *b, delta_t *d) {
    memset(d, 0, sizeof *d);
    double want = (double)(int64_t)(b->ena - a->ena), ran = (double)(int64_t)(b->run - a->run), scale = 1;
    d->cpu = (double)(int64_t)(b->cpu - a->cpu); d->wall = (double)(int64_t)(b->wall - a->wall);
    d->delay = a->delay && b->delay ? (double)(int64_t)(b->delay - a->delay) : -1;
    d->faults = (double)(int64_t)(b->faults - a->faults);
    if (want > 0 && ran <= 0) { d->lost = 1; return; }            /* never counted: not measured, not 0 */
    if (want > 0 && ran < 0.999 * want) { d->mux = 1; scale = want / ran; }
    d->cpu_ok = d->cpu;
    for (int k = 0; k < NC; k++) {
        double v = WRAP32 ? (double)(uint32_t)(b->c[k] - a->c[k]) : (double)(int64_t)(b->c[k] - a->c[k]);
        if (v < 0) d->neg++;
        d->c[k] = v * scale;
    }
}
static void add(delta_t *t, const delta_t *d) {                  /* add a window to a total */
    for (int k = 0; k < NC; k++) t->c[k] += d->c[k];
    t->cpu += d->cpu; t->cpu_ok += d->cpu_ok; t->wall += d->wall; t->faults += d->faults;
    t->delay = (t->delay < 0 || d->delay < 0) ? -1 : t->delay + d->delay;
    t->mux += d->mux; t->lost += d->lost; t->neg += d->neg;
}

static double least(double a, double b) { return a < b ? a : b; }
static double pos(double a) { return a > 0 ? a : 0; }

/* ---- loops whose behaviour is known ----
 * On 64-bit Arm the three that set a price are written in assembly, so they are the same
 * instructions whatever options the harness is compiled with.                             */
static volatile uint64_t sink;
static uint64_t rng = 88172645463325252ull;           /* own random numbers: the C library's  */
static uint64_t next_rand(void) {                     /* rand() is only 15-bit on some systems */
    rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return rng;
}
static void busy_loop(long n) {     /* 8 independent adds: no memory, nothing to wait for */
#if defined(__aarch64__)
    __asm__ volatile("1: add w1,w1,#1\n add w2,w2,#1\n add w3,w3,#1\n add w4,w4,#1\n"
                     "add w5,w5,#1\n add w6,w6,#1\n add w7,w7,#1\n add w8,w8,#1\n subs %0,%0,#1\n b.ne 1b\n"
                     : "+r"(n) : : "w1", "w2", "w3", "w4", "w5", "w6", "w7", "w8", "cc");
#else
    uint32_t a = 0, b = 0, c = 0, d = 0, e = 0, f = 0, g = 0, h = 0;
    for (long i = 0; i < n; i++) {
        a += i; b += i; c += i; d += i; e += i; f += i; g += i; h += i;
        __asm__ volatile("" : "+r"(a), "+r"(b), "+r"(c), "+r"(d), "+r"(e), "+r"(f), "+r"(g), "+r"(h));
    }
    sink = a ^ b ^ c ^ d ^ e ^ f ^ g ^ h;
#endif
}
#if defined(__x86_64__)                 /* keep the value in the register it is computed in */
#  define FP_REG "+x"
#elif defined(__riscv) && defined(__riscv_flen)
#  define FP_REG "+f"
#elif defined(__riscv)                  /* no separate FP registers: floats are in the integer ones */
#  define FP_REG "+r"
#endif
static void fp_chain(long n) {      /* one chain: each floating-point op needs the previous result */
    float a = 5, m = 0.9999f, p = 1e-4f;       /* not 1: 1 * m + p = 1, and the loop could be removed */
#if defined(__aarch64__)
    __asm__ volatile("1: fmadd %s0,%s0,%s2,%s3\n subs %1,%1,#1\n b.ne 1b\n" : "+w"(a), "+r"(n) : "w"(m), "w"(p) : "cc");
#else
    for (long i = 0; i < n; i++) {
        a = a * m + p;
#ifdef FP_REG
        __asm__ volatile("" : FP_REG(a));
#endif
    }
#endif
    sink = (uint64_t)a;
}
static void simd_loop(long n) {     /* one SIMD op per pass (64-bit Arm only) */
#if defined(__aarch64__)
    __asm__ volatile("1: add v0.4s,v0.4s,v1.4s\n subs %0,%0,#1\n b.ne 1b\n" : "+r"(n) : : "v0", "v1", "cc");
#else
    (void)n;
#endif
}
static void branch_loop(long n, uint64_t mask) {  /* mask 0: always the same way; all ones: random */
    uint64_t x = 1, y = 0;
    for (long i = 0; i < n; i++) {
        x = x * 6364136223846793005ull + 1442695040888963407ull;
        if (((x & mask) >> 62) & 1) { y++; __asm__ volatile("" : "+r"(y)); }   /* a real branch */
    }
    sink = y;
}
static void store_loop(volatile uint32_t *p, long n) { for (long i = 0; i < n; i++) p[i & 1023] = (uint32_t)i; }
/* one random cycle through n lines, `step` words apart (16 words = one 64-byte line). With a
 * page-sized step, each line also sits in its own page, shifted so lines spread over the cache */
static size_t slot_of(size_t i, size_t step) { return i * step + (step > 16 ? (i * 16) % step : 0); }
static void make_chain(uint32_t *p, size_t n, size_t step) {
    for (size_t i = 0; i < n; i++) p[slot_of(i, step)] = (uint32_t)i;
    for (size_t i = n - 1; i > 0; i--) {
        size_t j = (size_t)(next_rand() % i), a = slot_of(i, step), b = slot_of(j, step);
        uint32_t t = p[a]; p[a] = p[b]; p[b] = t;
    }
    for (size_t i = 0; i < n; i++) p[slot_of(i, step)] = (uint32_t)slot_of(p[slot_of(i, step)], step);
}
static void chase(const uint32_t *p, long n) {        /* each load waits for the previous one */
    uint32_t x = 0; for (long i = 0; i < n; i++) x = p[x]; sink = x;
}
static void gather(const uint32_t *p, size_t words, long n) {   /* independent random loads: they overlap */
    uint32_t x = 1, s = 0; size_t mask = words - 1;               /* as much as this core can overlap them */
    for (long i = 0; i < n; i++) { x = x * 1664525u + 1013904223u; s += p[(x >> 4) & mask]; }
    sink = s;
}
/* instruction side (64-bit Arm Linux only): jump through n blocks of code in random order, one
 * block per 64-byte line (step 64) or per page. 0 if the system does not allow it.          */
static void (*code_walk)(void); static long code_jumps;
static void *code_make(size_t n, size_t step) {
#if defined(__aarch64__) && defined(__linux__)
    size_t len = n * step + step;
    uint32_t *c = mmap(NULL, len, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    uint32_t *order = malloc(n * sizeof *order);
    if (c == MAP_FAILED || !order) { free(order); if (c != MAP_FAILED) munmap(c, len); return NULL; }
    for (size_t i = 0; i < n; i++) order[i] = (uint32_t)i;
    for (size_t i = n - 1; i > 1; i--) { size_t j = 1 + (size_t)(next_rand() % i); uint32_t t = order[i]; order[i] = order[j]; order[j] = t; }
    for (size_t i = 0; i < n; i++) {                              /* each block: "jump to the next one" */
        long from = (long)slot_of(order[i], step / 4), to = i + 1 < n ? (long)slot_of(order[i + 1], step / 4) : 0;
        c[from] = i + 1 < n ? 0x14000000u | ((uint32_t)(to - from) & 0x03ffffffu) : 0xd65f03c0u;   /* b / ret */
    }
    __builtin___clear_cache((char *)c, (char *)c + len);
    free(order); code_walk = (void (*)(void))(uintptr_t)c; code_jumps = (long)n;
    return c;
#else
    (void)n; (void)step; return NULL;
#endif
}
static void code_free(void *c, size_t n, size_t step) {
#if defined(__linux__)
    if (c) munmap(c, n * step + step);
#else
    (void)c; (void)n; (void)step;
#endif
}
enum { L_BUSY, L_FP, L_SIMD, L_EASY, L_HARD, L_STORE, L_CHASE, L_GATHER, L_CODE };
static void run_loop(int what, uint32_t *buf, size_t bytes, long n) {
    switch (what) {
        case L_BUSY:   busy_loop(n); break;            case L_FP:   fp_chain(n); break;
        case L_SIMD:   simd_loop(n); break;            case L_EASY: branch_loop(n, 0); break;
        case L_HARD:   branch_loop(n, ~0ull); break;   case L_STORE: store_loop(buf, n); break;
        case L_CHASE:  chase(buf, n); break;           case L_GATHER: gather(buf, bytes / 4, n); break;
        case L_CODE:   for (long i = 0; i < n; i += code_jumps) code_walk(); break;
    }
}
/* run a loop 3 times with the counters now open and keep the run the least time was lost in;
 * runs with a scaled, lost or backwards count are thrown away. 0 = no clean run.           */
static int probe(int what, uint32_t *buf, size_t bytes, long n, delta_t *best) {
    int ok = 0;
    memset(best, 0, sizeof *best);
    for (int r = 0; r < 3; r++) {
        snap_t a, b; delta_t d;
        take_start(me, &a); run_loop(what, buf, bytes, n); take_end(me, &b); sub(&a, &b, &d);
        if (d.mux || d.lost || d.neg) continue;
        if (!ok || d.wall < best->wall) *best = d;
        ok = 1;
    }
    return ok;
}

/* PAGES lines, each in a page of its own (small pages asked for), linked in random order: more
 * pages than the core's address-translation cache (TLB) holds. NULL if there are no pages.  */
#define PAGES 2048
static uint32_t *pages_make(void) {
#if defined(__linux__)
    size_t page = page_bytes(); uint32_t *p = mmap(NULL, PAGES * page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) return NULL;
    madvise(p, PAGES * page, MADV_NOHUGEPAGE);
    make_chain(p, PAGES, page / 4);
    return p;
#else
    return NULL;
#endif
}
static void pages_free(uint32_t *p) {
#if defined(__linux__)
    if (p) munmap(p, PAGES * page_bytes());
#else
    (void)p;
#endif
}

/* ---- 1. TEST every counter on known loops ---- */
static int slots;                                      /* counters that can run at once */
static char why_not[NC][40];                           /* why a counter is not used     */
static int in(double v, double lo, double hi) { return v >= lo && v <= hi; }
static int open_set(const int *key, int n) {           /* count exactly these from now on */
    group_close(&me->g); memset(on, 0, sizeof on);
    if (group_open(&me->g, key, n, 0) != 0) return -1;
    for (int i = 0; i < me->g.n; i++) on[me->g.key[i]] = 1;
    return 0;
}
/* one counter: does it move when it must, and stay still when it must? (per loop pass) */
static int test_one(int k, uint32_t *big, size_t bytes) {
    long n = PMU_STEPS / 4, m = PMU_STEPS / 10; delta_t busy, d, e; double v, c;
    if (open_set(&k, 1) != 0) { snprintf(why_not[k], 40, "cannot be opened"); return 0; }
    if (!probe(L_BUSY, big, bytes, n, &busy)) { snprintf(why_not[k], 40, "never counted"); return 0; }
    double quiet = busy.c[k] / n, cyc = busy.c[CYC] / n;
#define TRY(loop, steps) (probe(loop, big, bytes, steps, &d) ? d.c[k] / (steps) : -1)
#define FAIL(...) do { snprintf(why_not[k], 40, __VA_ARGS__); return 0; } while (0)
    switch (k) {
    case INS: if (!in(quiet, 7.9, 14)) FAIL("%.1f per 10-instr. loop", quiet); return 1;
    case BR:  if (!in(quiet, 0.95, 1.1)) FAIL("%.2f per loop branch", quiet); return 1;
    case IOP: if (!in(quiet, 7, 14)) FAIL("%.1f per 9-op loop", quiet); return 1;
    case ACT: if (!in(quiet, 0.8 * cyc, 1.01 * cyc)) FAIL("%.2f of the cycles", quiet / cyc); return 1;
    case M1: case M2: case M3:                           /* still on the busy loop, moves on the largest chase */
        v = TRY(L_CHASE, m);
        if (quiet > 0.05 || v < 0.5) FAIL("%.2f per random read", v);
        return 1;
    case DTW: {                                          /* one line in each of many pages */
        uint32_t *p = pages_make();
        if (!p) FAIL("no way to test it here");
        chase(p, PAGES * 4); v = probe(L_CHASE, p, 0, m, &d) ? d.c[k] / m : -1; pages_free(p);
        if (quiet > 0.05 || v < 0.3) FAIL("%.2f per page visited", v);
        return 1; }
    case SBE: case SBM:
        v = TRY(L_CHASE, m); c = d.c[CYC] / m;
        if (quiet > 0.35 * cyc || v < 0.5 * c) FAIL("%.0f%% busy, %.0f%% on chase", 100 * quiet / cyc, 100 * v / c);
        if (k == SBM && TRY(L_FP, n) > 0.2 * d.c[CYC] / n) FAIL("also counts non-memory waits");
        return 1;
    case BMP: case SFE:                                  /* random branches: half are guessed wrong */
        v = TRY(L_HARD, n); e = d; c = TRY(L_EASY, n);
        if (k == BMP && (!in(v, 0.2, 0.8) || c > 0.05)) FAIL("%.2f random, %.2f easy", v, c);
        if (k == SFE && WRAP32 == 0 && (quiet > 0.2 * cyc || v - c < 0.05 * e.c[CYC] / n)) FAIL("does not follow mispredicts");
        return 1;
    case FOP: v = TRY(L_FP, n);    if (!in(v, 0.95, 2.2) || quiet > 0.05) FAIL("%.2f per fp op", v); return 1;
    case VOP: v = TRY(L_SIMD, n);  if (!in(v, 0.95, 1.2) || quiet > 0.05) FAIL("%.2f per simd op", v); return 1;
    case LD:  v = TRY(L_CHASE, m); if (!in(v, 0.95, 1.6) || quiet > 0.05) FAIL("%.2f per load", v); return 1;
    case ST:  v = TRY(L_STORE, n); if (!in(v, 0.95, 1.6) || quiet > 0.05) FAIL("%.2f per store", v); return 1;
    case I1: case ITW: {                                 /* code spread over many lines / many pages */
        size_t blocks = k == I1 ? 16384 : 2048, step = k == I1 ? 64 : page_bytes();
        void *code = step ? code_make(blocks, step) : NULL;
        if (!code) { if (WRAP32 && quiet <= 0.05) return 1; FAIL("no way to test it here"); }
        v = TRY(L_CODE, (long)blocks * 4); code_free(code, blocks, step);
        if (quiet > 0.05 || v < (k == I1 ? 0.5 : 0.05)) FAIL("%.2f per far jump", v);
        return 1; }
    default:  if (quiet > 0.05) FAIL("moves with nothing to count"); return 1;   /* I2 DEP: only the quiet test */
    }
}

/* ---- 2. PASSES: groups that fit the hardware ----
 * Pass 1 holds what is needed to explain the time. The other passes add detail; each is a
 * separate run of the program, chosen with PMU_PASS=2,3,... Nothing is ever multiplexed.   */
static int pass_key[MAXPASS][MAXG], pass_n[MAXPASS], npass, pass = 1;
static void plan_passes(void) {
    static const int with_stalls[] = { M1, M2, M3, SBE, SFE, SBM, INS, BMP, FOP, VOP, DTW, LD, ST, IOP, BR, I1, ITW, I2 };
    static const int no_stalls[]   = { INS, ACT, DEP, SFE, M1, M2, M3, SBM, SBE, BMP, I1, I2, FOP, VOP, DTW, LD, ST, IOP, BR, ITW };
    int stalls = works[SBE] && works[SFE], left[NC], nl = 0;
    const int *want = stalls ? with_stalls : no_stalls;
    int nw = stalls ? (int)(sizeof with_stalls / sizeof(int)) : (int)(sizeof no_stalls / sizeof(int));
    for (int i = 0; i < nw; i++) if (works[want[i]]) left[nl++] = want[i];
    int i = 0;
    for (npass = 0; npass < MAXPASS && ((i < nl && slots > 0) || npass == 0); npass++) {
        int n = 0;
        if (npass > 0 && slots >= 4) {                             /* detail passes: also these two, for scale */
            if (works[INS]) pass_key[npass][n++] = INS;
            if (works[SFE]) pass_key[npass][n++] = SFE;
        }
        for (; i < nl && n < slots; i++) {
            int dup = 0; for (int j = 0; j < n; j++) dup |= pass_key[npass][j] == left[i];
            if (!dup) pass_key[npass][n++] = left[i];
        }
        pass_n[npass] = n;
    }
}

/* ---- 3. PRICES ---- */
static double ns_per_cycle;      /* length of one cycle                                        */
static double peak_ipc;          /* most instructions per cycle (integer code)                 */
static double fp_wait;           /* extra cycles an op waits for the previous fp result        */
static double miss_price;        /* cycles lost per mispredicted branch                        */
static double imiss_price;       /* extra cycles per instruction-cache miss, code in the 2nd level */
static double walk_price;        /* extra cycles per page-table walk, one at a time            */
static double fault_ns;          /* ns the OS needs for one first-touch page fault             */
/* Extra cycles, beyond a first-level hit, of data that came from the 2nd level / 3rd level /
 * main memory. alone: one access at a time (the longest it can cost). together: independent
 * accesses overlapping as much as this core allows (the least it costs).                     */
static double alone[NLV], together[NLV];
static int lev[NLV], nlev;       /* the miss counters that work, nearest first                 */
static int price_ok; static char price_why[96] = "no cache-miss counter works on this board";
#define MAXP 48
static int np; static double py[MAXP], pm[MAXP][NLV], gy[MAXP], gm[MAXP][NLV];
static const char *pt_reg[MAXP]; static size_t pt_size[MAXP]; static double pt_ns[MAXP];
static int big_reg = -1; static size_t big_size;

/* Solve one level at a time. For each level, use the measured size at which that level is the
 * one being exercised (its misses near 1 per access, the next level's near 0), and charge it
 * what is left of the cycles after the other levels. A joint least-squares fit, as in the first
 * try, gives usable prices from clean counts but accepts any input without a warning.        */
static int solve_levels(const double *y, double m[][NLV], double *out, char *why, size_t nwhy) {
    double hit = 0, p[NLV] = {0}; int at[NLV];
    for (int s = 0; s < np; s++) if (m[s][0] < 0.05 && (hit == 0 || y[s] < hit)) hit = y[s];
    if (hit == 0) { snprintf(why, nwhy, "no buffer size fits in the first level"); return 0; }
    for (int i = 0; i < nlev; i++) {
        double top = 0; at[i] = -1;
        for (int s = 0; s < np; s++) {
            double pure = m[s][i] - (i + 1 < nlev ? m[s][i + 1] : 0);
            if (pure > top + 0.02 || (i + 1 == nlev && pure > 0.9 * top)) { if (pure > top) top = pure; at[i] = s; }
        }
        if (top < 0.5) { snprintf(why, nwhy, "no buffer size exercises level %d alone", i + 2); return 0; }
    }
    for (int r = 0; r < 50; r++)
        for (int i = 0; i < nlev; i++) {
            double left = y[at[i]] - hit;
            for (int j = 0; j < nlev; j++) if (j != i) left -= p[j] * m[at[i]][j];
            p[i] = left / m[at[i]][i];
        }
    double sum = 0;
    for (int i = 0; i < nlev; i++) out[i] = sum += p[i];
    return 1;
}
static int calibrate_levels(void) {                    /* one full sweep: sizes x (chase, gather) */
    int key[MAXG], n = 0;
    for (int i = 0; i < nlev && n < slots; i++) key[n++] = lev[i];
    open_set(key, n); np = 0;
    for (int r = 0; r < NREG; r++) {
        size_t max = regions[r].max; uint32_t *buf = NULL;
        while (max >= 4096 && !(buf = region_alloc(&regions[r], max))) max /= 2;   /* largest that fits */
        if (!buf) continue;
        for (size_t s = 4096; s <= max && np < MAXP; s *= 2) {
            long lines = (long)(s / 64), steps = PMU_STEPS / (s > (1u << 20) ? 8 : 4);
            delta_t d;
            make_chain(buf, (size_t)lines, 16);
            chase(buf, lines < steps ? lines : steps);                              /* warm up */
            if (!probe(L_CHASE, buf, s, steps, &d)) continue;                       /* no clean run: skip the size */
            pt_reg[np] = regions[r].name; pt_size[np] = s; pt_ns[np] = d.wall / steps;
            py[np] = d.c[CYC] / steps;
            for (int i = 0; i < nlev; i++) pm[np][i] = d.c[lev[i]] / steps;
            if (!probe(L_GATHER, buf, s, steps, &d)) continue;
            gy[np] = d.c[CYC] / steps;
            for (int i = 0; i < nlev; i++) gm[np][i] = d.c[lev[i]] / steps;
            np++; big_reg = r; big_size = s;
        }
        region_free(&regions[r], buf, max);
    }
    return np;
}
/* PMU_SWEEP=file.csv keeps the raw numbers behind the prices, so that they can be checked later */
static void save_sweep(int which) {
#if defined(__linux__)
    const char *path = getenv("PMU_SWEEP"); FILE *f = path ? fopen(path, which == 1 ? "w" : "a") : NULL;
    if (!f) return;
    if (which == 1) fprintf(f, "sweep,region,bytes,chase_ns,chase_cycles,chase_L1D,chase_L2,chase_L3,gather_cycles,gather_L1D,gather_L2,gather_L3\n");
    for (int s = 0; s < np; s++) {
        fprintf(f, "%d,%s,%zu,%.3f", which, pt_reg[s], pt_size[s], pt_ns[s]);
        for (int g = 0; g < 2; g++) {                                 /* per read; empty = not counted */
            if (nlev) fprintf(f, ",%.4f", g ? gy[s] : py[s]); else fprintf(f, ",");
            for (int k = M1; k <= M3; k++) {
                int at = -1; for (int i = 0; i < nlev; i++) if (lev[i] == k) at = i;
                if (at < 0) fprintf(f, ","); else fprintf(f, ",%.6f", g ? gm[s][at] : pm[s][at]);
            }
        }
        fprintf(f, "\n");
    }
    fclose(f);
#else
    (void)which;
#endif
}
static void find_prices(void) {
    double a1[NLV], a2[NLV], g[NLV]; char no[64] = "";
    if (nlev == 0) { calibrate_levels(); save_sweep(1); return; }
    calibrate_levels(); save_sweep(1); int ok = solve_levels(py, pm, a1, price_why, sizeof price_why);
    calibrate_levels(); save_sweep(2); ok = ok && solve_levels(py, pm, a2, price_why, sizeof price_why);   /* and again */
    if (!ok) return;
    for (int i = 0; i < nlev; i++) {
        double diff = fabs(a1[i] - a2[i]) / (0.5 * (a1[i] + a2[i])), before = i ? alone[i - 1] : 0;
        alone[i] = a1[i] < a2[i] ? a1[i] : a2[i];
        if (!(alone[i] > 1.15 * before && alone[i] > 0.5)) {
            snprintf(price_why, sizeof price_why, "levels not in order: level %d costs %.1f after %.1f cycles", i + 2, alone[i], before); return; }
        if (!(diff < 0.15)) {
            snprintf(price_why, sizeof price_why, "level %d changed by %.0f%% between two sweeps", i + 2, 100 * diff); return; }
    }
    ok = solve_levels(gy, gm, g, no, sizeof no);
    for (int i = 0; i < nlev; i++)                        /* no clean overlap measurement: the least is 0 */
        together[i] = ok && g[i] > 0 ? (g[i] < alone[i] ? g[i] : alone[i]) : 0;
    price_ok = 1; price_why[0] = 0;
}
static void other_prices(void) {
    delta_t d, e; long n = PMU_STEPS; int key[2] = { INS, INS };
    open_set(key, 0);
    for (int i = 0; i < 5; i++) if (probe(L_BUSY, NULL, 0, n, &d)) {          /* best of several: length of a cycle */
        double t = (have_cpu_clock ? d.cpu : d.wall) / d.c[CYC];
        if (d.c[CYC] > 0 && (ns_per_cycle == 0 || t < ns_per_cycle)) ns_per_cycle = t;
        if (d.c[CYC] > 0) peak_ipc = 10 * n / d.c[CYC];
    }
    if (works[INS]) { key[0] = INS; open_set(key, 1); if (probe(L_BUSY, NULL, 0, n, &d)) peak_ipc = d.c[INS] / d.c[CYC]; }
    if (probe(L_FP, NULL, 0, n, &d)) { fp_wait = d.c[CYC] / n - (peak_ipc > 0 ? 1 / peak_ipc : 0); if (fp_wait < 0) fp_wait = 0; }
    if (works[BMP]) {
        key[0] = BMP; open_set(key, 1);
        if (probe(L_HARD, NULL, 0, n / 4, &d) && probe(L_EASY, NULL, 0, n / 4, &e) && d.c[BMP] > e.c[BMP])
            miss_price = (d.c[CYC] - e.c[CYC]) / (d.c[BMP] - e.c[BMP]);
        if (miss_price < 0) miss_price = 0;
    }
    if (works[I1]) {                                          /* jumps through 256 KB of code against 16 KB */
        void *near_, *far_; double c0 = 0, m0 = 0;
        key[0] = I1; open_set(key, 1);
        if ((near_ = code_make(256, 64)) != NULL) {
            if (probe(L_CODE, NULL, 0, 256 * 200, &d)) { c0 = d.c[CYC] / (256 * 200); m0 = d.c[I1] / (256 * 200); }
            code_free(near_, 256, 64);
        }
        if (c0 > 0 && (far_ = code_make(4096, 64)) != NULL) {
            if (probe(L_CODE, NULL, 0, 4096 * 16, &e) && e.c[I1] / (4096 * 16) - m0 > 0.3)
                imiss_price = pos((e.c[CYC] / (4096 * 16) - c0) / (e.c[I1] / (4096 * 16) - m0));
            code_free(far_, 4096, 64);
        }
        if (imiss_price <= 0 && price_ok) imiss_price = alone[0];     /* cannot be measured here: as for data */
    }
#if defined(__linux__)
    size_t page = page_bytes(), len = 64u << 20;
    double t0, t1; struct rusage u0, u1;
    open_set(key, 0);
    snap_t a, b;                                              /* first touch of fresh memory: page faults */
    getrusage(RUSAGE_THREAD, &u0); take_start(me, &a);
    char *m = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (m == MAP_FAILED) return;
    for (size_t i = 0; i < len; i += page) m[i] = 1;
    take_end(me, &b); getrusage(RUSAGE_THREAD, &u1); sub(&a, &b, &d);
    double f = (double)(u1.ru_minflt - u0.ru_minflt), os = d.cpu - d.c[CYC] * ns_per_cycle;
    if (f > 0 && os > 0 && d.c[CYC] > 0) fault_ns = os / f;
    if (works[DTW]) {                                         /* the same number of lines: side by side / one per page */
        uint32_t *p;
        key[0] = DTW; open_set(key, 1);
        make_chain((uint32_t *)m, PAGES, 16); chase((uint32_t *)m, PAGES * 4);
        t0 = probe(L_CHASE, (uint32_t *)m, 0, n / 8, &d) ? d.c[CYC] : 0; t1 = d.c[DTW];
        if (t0 > 0 && (p = pages_make()) != NULL) {
            chase(p, PAGES * 4);
            if (probe(L_CHASE, p, 0, n / 8, &e) && e.c[DTW] - t1 > 0.3 * n / 8) walk_price = pos((e.c[CYC] - t0) / (e.c[DTW] - t1));
            pages_free(p);
        }
    }
    munmap(m, len);
#endif
}

/* ---- threads: each thread that uses checkpoints gets its own slot ---- */
static volatile int slot_lock;
static int inited, reported, off;
static void thread_open(thr_t *t) { t->schedfd = 0; group_open(&t->g, pass_key[pass - 1], pass_n[pass - 1], 0); }
void pmu_thread(const char *name) {
    if (off) { if (name) { char n[16]; snprintf(n, 16, "%s", name); set_thread_name(n); } return; }   /* still name it */
    if (!inited) pmu_init();                                      /* first harness call: takes the first slot */
    if (me) {                                                     /* already measured: just rename it */
        if (name) { snprintf(me->name, 16, "%s", name); set_thread_name(me->name); }
        return;
    }
    while (__atomic_test_and_set(&slot_lock, __ATOMIC_ACQUIRE)) { }
    thr_t *t = NULL;
    for (int i = 0; i < nthreads && !t; i++)                      /* same name again: keep its totals */
        if (!threads[i].active && name && !strcmp(threads[i].name, name)) t = &threads[i];
    if (!t && nthreads < MAXT) {
        t = &threads[nthreads]; t->cur = -1;
        if (name) snprintf(t->name, 16, "%s", name); else snprintf(t->name, 16, "thread%u", (unsigned)nthreads % 100u);
        nthreads++;
    }
    if (t) t->active = 1;
    __atomic_clear(&slot_lock, __ATOMIC_RELEASE);
    if (!t) return;                                               /* too many threads: not measured */
    if (name) set_thread_name(t->name);                           /* unnamed: keep the program's own name */
    thread_open(t);
    me = t;
}
void pmu_thread_done(void) {
    if (!me) return;
    group_close(&me->g);
#if defined(__linux__)
    if (me->schedfd > 0) close(me->schedfd);
#endif
    me->schedfd = 0; me->active = 0; me = NULL;
}

#if defined(__linux__)
static void causes_load(const char *paths);                       /* PMU_CAUSES, see part 5 */
#endif
static void print_board(void) {
    const char *unit = works[CYC] ? "cycles" : "ns";
    int any = 0; for (int k = 1; k < NC; k++) any |= works[k];
    printf("counters:");
    if (works[CYC]) printf(" cycles + %d at a time; working:", slots);
    for (int k = 1; k < NC; k++) if (works[k]) printf(" %s", cname[k]);
    printf("%s\n", works[CYC] || any ? "" : " none (only running / waiting can be told apart)");
    if (works[CYC]) {
        int n = 0;
        for (int k = 1; k < NC; k++) if (!works[k] && why_not[k][0] && strcmp(why_not[k], "cannot be opened"))
            printf("%s %s (%s)", n++ ? ";" : "rejected:", cname[k], why_not[k]);
        if (n) printf("\n");
        printf("pass:     %d of %d, counting:", pass, npass);
        for (int i = 0; i < pass_n[pass - 1]; i++) printf(" %s", cname[pass_key[pass - 1][i]]);
        printf("%s\n", pass > 1 ? "  (detail pass: no split of the time)" : "");
        printf("prices:   clock %.3f GHz | peak %.2f instructions/cycle | fp result +%.1f %s", ns_per_cycle > 0 ? 1 / ns_per_cycle : 0,
               peak_ipc, fp_wait, unit);
        if (works[BMP]) printf(" | mispredict +%.1f", miss_price);
        if (imiss_price > 0) printf(" | instruction miss +%.1f", imiss_price);
        if (walk_price > 0) printf(" | page walk +%.1f", walk_price);
        if (fault_ns > 0) printf(" | page fault %.2f us", fault_ns / 1000);
        printf("\nlevels:  ");
        if (price_ok) {
            for (int i = 0; i < nlev; i++)
                printf("%s %s +%.1f alone, +%.1f overlapped", i ? " |" : "", i + 1 < nlev ? (i ? "3rd level" : "2nd level") :
                       nlev == 1 ? "beyond 1st level" : "main memory", alone[i], together[i]);
            printf(" (%s)\n", unit);
        } else printf(" CALIBRATION FAILED: %s -> memory prices not used\n", price_why);
    }
    printf("scope:    counters %s", counters_per_core ? "count the WHOLE CORE (all tasks on it): per-task values are estimates"
                                                       : "count each thread separately: measured per thread");
    for (int k = 0; k < NLV; k++) if (cache_cpus[k] > 1) printf(" | L%d cache shared by %d cores", k + 1, cache_cpus[k]);
    else if (cache_cpus[k] == 1) printf(" | L%d private", k + 1);
    printf("\nmemory:  ");
    for (int s = 0, t = -1; s < np; s++) {
        if (s == 0 || pt_reg[s] != pt_reg[s - 1] || pt_ns[s] > 1.3 * pt_ns[s - 1]) printf(" | T%d", ++t);
        printf(" %s %lluKB=%.1fns", pt_reg[s], (unsigned long long)(pt_size[s] >> 10), pt_ns[s]);
    }
    printf("\n");
}
static void report_at_exit(void) { if (!reported) pmu_report(); }
int pmu_init(void) {
    if (inited) return 0;
    inited = 1;
#if defined(__linux__)
    if (getenv("PMU_OFF")) { off = 1; return 0; }                 /* PMU_OFF=1: every pmu_ call does nothing */
#endif
    me = &threads[0]; nthreads = 1;                               /* the calling thread: "main" */
    snprintf(me->name, 16, "main"); me->active = 1; me->watch = 1; me->cur = -1;
#if defined(__linux__)
    { const char *w = getenv("PMU_WHO"); if (w && *w == '0') me->watch = 0; }   /* PMU_WHO=0: skip "who used the core" (less overhead) */
    atexit(report_at_exit);                                       /* report printed when the program ends */
#else
    (void)report_at_exit;
#endif
    board_info();
    busy_loop(PMU_STEPS * 10);                                    /* let the clock speed settle */
    works[CYC] = open_set(NULL, 0) == 0;
    group_close(&me->g);                                          /* free the counters while counting them */
    slots = works[CYC] ? group_size() : 0;
    if (works[CYC]) {                                             /* 1. test the counters */
        for (int r = NREG - 1; r >= 0; r--) {                     /* in the largest memory of the board */
            size_t s = regions[r].max; uint32_t *buf = NULL;
            while (s >= 4096 && !(buf = region_alloc(&regions[r], s))) s /= 2;
            if (!buf) continue;
            make_chain(buf, s / 64, 16);
            for (int k = 1; k < NC; k++) works[k] = test_one(k, buf, s);
            region_free(&regions[r], buf, s);
            break;
        }
        for (int k = M1; k <= M3; k++) if (works[k]) lev[nlev++] = k;
    }
    find_prices();                                                /* 3. prices */
    if (works[CYC]) other_prices();
    plan_passes();                                                /* 2. which counters together */
#if defined(__linux__)
    { const char *p = getenv("PMU_PASS"); if (p && atoi(p) >= 1) pass = atoi(p) <= npass ? atoi(p) : npass; }
    can_system = works[CYC];
    { const char *p = getenv("PMU_CAUSES"); if (p && *p && pass == 1) causes_load(p); }
#endif
    if (works[CYC]) open_set(pass_key[pass - 1], pass_n[pass - 1]);
    print_board();
    return np ? 0 : -1;
}

void *pmu_big_buffer(size_t *bytes) {
    *bytes = big_size;
    return big_reg >= 0 ? region_alloc(&regions[big_reg], big_size) : NULL;
}

/* ---- 4. MEASURE ----
 * begin: (who used the core) then the photo; end: the photo then (who used the core), so
 * reading the thread list is never inside the measured section.                          */
static void sec_begin(thr_t *t, int s) {
    if (t->watch) core_read(&t->cstart);
    take_start(t, &t->start[s]);
}
static void sec_end(thr_t *t, int s) {
    snap_t e; take_end(t, &e); delta_t d; sub(&t->start[s], &e, &d);
    add(&t->tot[s], &d); t->runs[s]++;
    if (!t->watch) return;
    static core_t c; core_read(&c); core_t *a = &t->cstart;
    t->uwall[s] += (double)(c.wall - a->wall);
    if (c.idle >= 0 && a->idle >= 0 && c.cpu == a->cpu) t->uidle[s] += (double)(c.idle - a->idle);
    else t->uidle[s] = -1e30;                                     /* idle time not known */
    for (int i = 0; i < c.n; i++) {                               /* each thread's running time in the section */
        uint64_t was = 0;
        for (int j = 0; j < a->n; j++) if (a->key[j] == c.key[i]) was = a->ns[j];
        double ran = (WRAP32 ? (double)(uint32_t)(c.ns[i] - was) : (double)(int64_t)(c.ns[i] - was)) * CORE_UNIT_NS;
        int u = 0;                                                /* add it up by name */
        while (u < t->un[s] && strcmp(t->uname[s][u], c.name[i])) u++;
        if (u == t->un[s]) { if (u == MAXU) continue; snprintf(t->uname[s][u], 16, "%s", c.name[i]); t->un[s]++; }
        t->uns[s][u] += ran;
    }
}
/* the calling thread's slot, registering the thread (and running the sweep) if needed */
static thr_t *self_slot(void) {
    if (!inited) pmu_init();
    if (off) return NULL;
    if (!me) pmu_thread(NULL);
    return me;
}
static int section(thr_t *t, const char *name) {               /* find or add a named section */
    for (int i = 0; i < t->nsec; i++) if (!strcmp(t->sname[i], name)) return i;
    if (t->nsec == MAXS) return -1;
    snprintf(t->sname[t->nsec], 32, "%s", name);
    return t->nsec++;
}
/* CHECKPOINTS: measure any part of any program, as often as it runs.
 *   pmu_start("load"); ...; pmu_stop("load");      a named section; may nest or repeat
 *   pmu_checkpoint("init"); ... pmu_checkpoint("compute"); ... pmu_checkpoint(NULL);
 *                                                   each checkpoint ends the previous section
 *   a name starting with "device:" marks a wait for a GPU, accelerator or DMA transfer
 * Every run of a section is added to its totals; the report shows the average per run.  */
void pmu_start(const char *name) {
    thr_t *t = self_slot(); if (!t) return;
    int s = section(t, name); if (s >= 0) sec_begin(t, s);
}
void pmu_stop(const char *name) {
    thr_t *t = me; if (!t) return;
    for (int s = 0; s < t->nsec; s++) if (!strcmp(t->sname[s], name)) { sec_end(t, s); return; }
}
void pmu_checkpoint(const char *name) {
    thr_t *t = self_slot(); if (!t) return;
    if (t->cur >= 0) sec_end(t, t->cur);
    t->cur = name ? section(t, name) : -1;
    if (t->cur >= 0) sec_begin(t, t->cur);
}

/* ---- 5. EXPLAIN ----
 * Every row (a section, or a thread) is explained the same way. Each moment of its time gets
 * exactly one CATEGORY, found by asking in this order:
 *   off the core?                          WAITING      preempted / blocked / device
 *   the OS working for this thread?        SYSTEM       page faults / other
 *   instructions being issued?             COMPUTE      issue
 *   the next instruction has not arrived,
 *   and the reason was counted?            FRONT-END    instruction fetch / mispredicts
 *   waiting for data?                      MEMORY       on-chip (caches) / off-chip (main memory)
 *   waiting for a result or a busy unit?   COMPUTE      waiting on results
 *   none of these, or it cannot be told?   UNEXPLAINED  front-end stalls without a counted cause / other
 * The categories are the same on every board; how well each is known differs, so every value is
 * measured, an estimate (~ in the tables), or n/m (not measured on this board or in this pass).
 *
 * MEMORY. Data that came from a level cost at most its price alone (one access at a time) and at
 * least its price overlapped (many at once). That gives a range, and the stalled cycles are its
 * ceiling. The middle of the range is reported, together with the range. Cores that count memory
 * stalls directly (SBM) need no range.
 *   Only the program's own misses are charged: what missed level 2 is a part of what missed
 *   level 1, so the counts are made to nest. Lines beyond that were fetched ahead by the
 *   prefetcher; they can only raise the upper end of the range.
 *
 * FRONT-END. SFE counts cycles in which no instruction had arrived. That is a symptom, not a cause:
 * while the core waits for memory, a gap in the instruction supply costs nothing, yet it is counted
 * here and not as a back-end stall. How many such gaps there are depends on where the compiler put
 * the loop. So these cycles are divided by evidence:
 *   - as many as the mispredicts, instruction-cache misses and instruction page walks can cost are
 *     FRONT-END. These events do not fit into pass 1; they come from the detail passes of the same
 *     program (PMU_CAUSES), as events per instruction. Without them FRONT-END is n/m;
 *   - the others may hide a wait for memory, so they belong to the ceiling of the MEMORY range;
 *   - what MEMORY does not take is UNEXPLAINED: front-end stalls without a counted cause.
 * MEMORY is therefore the same whether a wait was counted at the back end or at the front end.  */
typedef struct {
    int counted;                          /* 0 no cycles, 1 full split, 2 detail pass            */
    double issue, res, mem, lo, hi, near, far, fe, fetch, mis, un;     /* cycles, or NM           */
    double alone_cyc;                     /* every miss at its full price                        */
    double be, fe0, nocause;              /* back-end stalls; front-end stalls without a counted cause: all / not taken by MEMORY */
} expl_t;
/* cost: what the counted mispredicts [0] and instruction misses and walks [1] can cost at most (NM: not counted) */
static expl_t explain(const double c[NC], const double cost[2]) {
    expl_t e = { 0, NM, NM, NM, NM, NM, NM, NM, NM, NM, NM, NM, NM, NM, NM, NM };
    double C = c[CYC];
    if (!on[CYC] || !(C > 0)) return e;
    /* front end: stalled cycles where counted; otherwise mispredicts and instruction misses x prices */
    double F = NM;
    if (on[SFE]) F = least(c[SFE], C);
    else if (on[BMP] || on[I1] || !isnan(cost[0]) || !isnan(cost[1])) {
        F = on[BMP] ? c[BMP] * miss_price : isnan(cost[0]) ? 0 : cost[0];
        if (!on[I1] && !isnan(cost[1])) F += cost[1];
        if (on[I1] && price_ok) F += on[I2] && nlev > 1 ? pos(c[I1] - c[I2]) * alone[0] + c[I2] * alone[nlev - 1] : c[I1] * alone[0];
        F = least(F, C);
    }
    if (!isnan(F) && (on[BMP] || !isnan(cost[0]))) { e.mis = least(on[BMP] ? c[BMP] * miss_price : cost[0], F); e.fetch = F - e.mis; }
    e.fe = F;
    if (pass > 1 && !on[M1] && !on[SBE] && !on[SBM]) {               /* only the most that each cause can cost */
        e.counted = 2; e.mis = e.fetch = NM;
        if (on[BMP]) e.mis = least(c[BMP] * miss_price, F);
        if (on[I1] || on[ITW]) e.fetch = least((on[I1] ? c[I1] * imiss_price : 0) + (on[ITW] ? c[ITW] * walk_price : 0), F);
        return e;
    }
    e.counted = 1;
    double f = isnan(F) ? 0 : F;

    /* memory range from the misses */
    int lv_ok = price_ok; for (int i = 0; i < nlev; i++) lv_ok &= on[lev[i]];
    double lo = NM, hi = NM, far = 0;
    if (lv_ok) {
        double d[NLV + 1] = {0}, ahead; lo = hi = 0;
        for (int i = 0; i < nlev; i++) d[i] = i ? least(c[lev[i]], d[i - 1]) : c[lev[i]];
        for (int i = 0; i < nlev; i++) {
            double from = d[i] - d[i + 1];                           /* data that came from this level */
            lo += from * together[i]; hi += from * alone[i];
            if (i == nlev - 1) far = from * alone[i];
        }
        ahead = pos(c[lev[nlev - 1]] - d[nlev - 1]) * together[nlev - 1];
        e.alone_cyc = hi; hi += ahead; far = hi > 0 ? (far + ahead) / hi : 0;       /* now a share */
    }
    if (on[SBE]) {                                                   /* the core counts its stalls */
        double B = least(c[SBE], C - f);
        double rest = C - f - B, Q = 0;                              /* Q: front-end stalls without a counted cause */
        if (on[SFE]) {
            int known = !isnan(cost[0]) || !isnan(cost[1]);
            double mis = isnan(cost[0]) ? 0 : cost[0], fetch = isnan(cost[1]) ? 0 : cost[1], cause = least(mis + fetch, F);
            e.fe = known ? cause : NM; e.mis = known && mis + fetch > 0 ? cause * mis / (mis + fetch) : known ? 0 : NM;
            e.fetch = known ? cause - e.mis : NM;
            Q = F - cause;
        }
        double top = B + Q;                                          /* the most that can be waiting for memory */
        e.be = B; e.fe0 = Q;
        e.issue = on[SFE] ? rest : on[INS] && peak_ipc > 0 ? least(c[INS] / peak_ipc, rest) : NM;
        e.un = isnan(e.issue) ? rest : rest - e.issue;
        if (on[SBM]) e.mem = e.lo = e.hi = least(c[SBM], B);
        else if (lv_ok) { e.lo = least(lo, top); e.hi = least(hi, top); e.mem = (e.lo + e.hi) / 2; }
        if (isnan(e.mem)) { e.un += B; e.nocause = Q; } else { e.res = pos(B - e.mem); e.nocause = Q - pos(e.mem - B); }
        e.un += e.nocause;
    } else {                                                         /* no stall counters: demands x prices */
        double R, fp = on[FOP] || on[VOP] ? (c[FOP] + c[VOP]) * fp_wait : 0, m = 0, s = 1;
        e.issue = on[INS] && peak_ipc > 0 ? least(c[INS] / peak_ipc, C) : NM;
        R = C - (isnan(e.issue) ? 0 : e.issue);
        if (on[DEP]) fp = c[DEP];
        if (lv_ok) {
            e.lo = least(lo, pos(R - f - fp)); e.hi = least(hi, R);
            m = (least(lo, R) + e.hi) / 2;
        }
        if (f + fp + m > R) s = R / (f + fp + m);                    /* more than fits: each keeps its proportion */
        if (!isnan(F)) { if (e.mis > 0) { e.mis *= s; e.fetch *= s; } e.fe = F * s; }
        if (on[FOP] || on[VOP] || on[DEP]) e.res = fp * s;
        if (lv_ok) { e.mem = m * s; if (e.mem < e.lo) e.lo = e.mem; if (e.mem > e.hi) e.hi = e.mem; }
        e.un = pos(R - s * (f + fp + m));
    }
    if (lv_ok && nlev > 1 && !isnan(e.mem)) { e.far = e.mem * far; e.near = e.mem - e.far; }
    return e;
}

/* one row to explain: averages per run; delay: time ready but without a core (-1 = unknown) */
typedef struct { char name[32]; double c[NC], run, delay, wall, runs, faults; long ivcs, vcs, mux, lost, neg;
    int known; double rate[3]; } row_t;   /* known: rate[] = mispredicts, instruction misses, instruction walks per instruction */
enum { C_COMPUTE, C_MEMORY, C_FRONT, C_SYSTEM, C_WAITING, C_UNEXPL, NCAT };
static const char *catname[NCAT] = { "COMPUTE", "MEMORY", "FRONT-END", "SYSTEM", "WAITING", "UNEXPLAINED" };
typedef struct {                          /* shares of the row's wall time; NM = not measured */
    double cat[NCAT], issue, res, near, far, lo, hi, fetch, mis, faults, sysother, preempt, blocked, device, be, fe0, nocause; expl_t e;
} split_t;

static split_t split_time(const row_t *w) {
    split_t r; double *all = (double *)&r;
    for (size_t i = 0; i < offsetof(split_t, e) / sizeof(double); i++) all[i] = NM;
    double wall = w->wall > 0 ? w->wall : 1, run = w->run;
    if (on[ACT] && w->c[CYC] > 0) run = wall * least(w->c[ACT] / w->c[CYC], 1);        /* GAP9: awake cycles */
    double user = on[CYC] && ns_per_cycle > 0 && w->c[CYC] > 0 ? least(w->c[CYC] * ns_per_cycle, run) : run;
    int waits = have_cpu_clock || on[ACT];
    if (waits) {
        double off_core = pos(wall - run) / wall;
        r.cat[C_WAITING] = off_core;
        if (w->delay >= 0) { r.preempt = least(w->delay / wall, off_core); r.blocked = off_core - r.preempt; }
        else if (on[ACT]) { r.preempt = 0; r.blocked = off_core; }
    }
    if (can_system && w->c[CYC] > 0) {                       /* running, but not in its own code */
        r.cat[C_SYSTEM] = (run - user) / wall;
        if (fault_ns > 0) { r.faults = least(w->faults * fault_ns / wall, r.cat[C_SYSTEM]); r.sysother = r.cat[C_SYSTEM] - r.faults; }
    } else user = run;
    double cost[2] = { NM, NM };
    if (w->known && on[INS]) {
        cost[0] = w->rate[0] * w->c[INS] * miss_price;
        cost[1] = w->c[INS] * (w->rate[1] * imiss_price + w->rate[2] * walk_price);
    }
    r.e = explain(w->c, cost);
    if (r.e.counted) {
        double k = user / wall / w->c[CYC];
        r.issue = r.e.issue * k; r.res = r.e.res * k; r.near = r.e.near * k; r.far = r.e.far * k;
        r.lo = r.e.lo * k; r.hi = r.e.hi * k; r.fetch = r.e.fetch * k; r.mis = r.e.mis * k;
        r.be = r.e.be * k; r.fe0 = r.e.fe0 * k; r.nocause = r.e.nocause * k;
        r.cat[C_FRONT] = r.e.fe * k; r.cat[C_MEMORY] = r.e.mem * k;
        if (!isnan(r.issue) || !isnan(r.res)) r.cat[C_COMPUTE] = (isnan(r.issue) ? 0 : r.issue) + (isnan(r.res) ? 0 : r.res);
        r.cat[C_UNEXPL] = r.e.un * k;
    } else r.cat[C_UNEXPL] = user / wall;                    /* running, cause unknown */
    if (!strncmp(w->name, "device:", 7)) {                   /* the program says: waiting for a device, */
        double d = 0;                                        /* by sleeping or by polling               */
        for (int i = 0; i < NCAT; i++) if (i != C_SYSTEM && !isnan(r.cat[i])) { d += r.cat[i]; r.cat[i] = i == C_WAITING ? 0 : NM; }
        if (r.preempt > 0) d -= r.preempt;
        r.device = d; r.cat[C_WAITING] = d + (r.preempt > 0 ? r.preempt : 0); if (!isnan(r.blocked)) r.blocked = 0;
        r.issue = r.res = r.near = r.far = r.lo = r.hi = r.fetch = r.mis = r.be = r.fe0 = r.nocause = NM;
    }
    return r;
}
static int biggest(const double *cat) {
    int b = -1; for (int i = 0; i < NCAT; i++) if (!isnan(cat[i]) && (b < 0 || cat[i] > cat[b])) b = i;
    return b;
}
/* Two shares closer than this are not told apart: the label names both. A share may vary by 3 points
 * between runs of the same program (the limit of the acceptance test), so the difference of two
 * shares may vary by 6, and the order of two shares closer than that could change with the run. */
#define CLOSE 0.06
static void add_text(char *out, size_t n, const char *s) { size_t l = strlen(out); if (l < n) snprintf(out + l, n - l, "%s", s); }
static void sub_name(char *out, size_t n, double a, const char *an, double b, const char *bn) {
    if (isnan(a) && isnan(b)) return;
    int both = !isnan(a) && !isnan(b) && fabs(a - b) <= CLOSE;
    add_text(out, n, " / "); add_text(out, n, both || isnan(b) || a > b ? an : bn);
    if (both) { add_text(out, n, " + "); add_text(out, n, bn); }
}
/* "CATEGORY / sub-category". Close sub-categories: "COMPUTE / waiting on results + issue"; close
 * categories: "COMPUTE / issue and MEMORY / off-chip", always in the order of the table.
 * A detail pass does not count what divides the time, so it gives no label.
 * (uncertain): at one end of the MEMORY range, a category that is not named would be the largest.
 * (depends on front-end stalls): the same if the stalls without a counted cause were FRONT-END or
 * waiting for results.                                                                         */
static void label_of(const split_t *r, char *out, size_t n) {
    int b = biggest(r->cat), named[NCAT] = {0}, first = 1;
    out[0] = 0;
    if (b < 0) { add_text(out, n, "n/m"); return; }
    if (r->e.counted == 2) { add_text(out, n, "(detail pass)"); return; }
    for (int i = 0; i < NCAT; i++) {
        if (isnan(r->cat[i]) || r->cat[b] - r->cat[i] > CLOSE) continue;
        if (!first) add_text(out, n, " and ");
        first = 0; named[i] = 1;
        if (i == C_UNEXPL && !r->e.counted) { add_text(out, n, "RUNNING (no counters)"); continue; }
        add_text(out, n, catname[i]);
        if (i == C_COMPUTE) sub_name(out, n, r->res, "waiting on results", r->issue, "issue");
        if (i == C_MEMORY) sub_name(out, n, r->far, "off-chip", r->near, "on-chip");
        if (i == C_FRONT) sub_name(out, n, r->mis, "mispredicts", r->fetch, "instruction fetch");
        if (i == C_SYSTEM) sub_name(out, n, r->faults, "page faults", r->sysother, "other");
        if (i == C_UNEXPL && r->nocause > 0) sub_name(out, n, r->nocause, "front-end stalls", r->cat[i] - r->nocause, "other");
        if (i == C_WAITING && r->device > 0) sub_name(out, n, r->device, "device", r->preempt, "preempted");
        else if (i == C_WAITING) sub_name(out, n, r->preempt, "preempted", r->blocked, "blocked");
    }
    int unsure = 0, fronts = 0;
    if (!isnan(r->cat[C_MEMORY]) && !isnan(r->lo) && !isnan(r->res)) {
        double base = isnan(r->issue) ? 0 : r->issue, be = isnan(r->be) ? r->res + r->cat[C_MEMORY] : r->be, end[2] = { r->lo, r->hi };
        for (int i = 0; i < 2; i++) {                    /* MEMORY takes back-end stalls first, then front-end stalls */
            double c[NCAT]; memcpy(c, r->cat, sizeof c);
            c[C_MEMORY] = end[i]; c[C_COMPUTE] = base + pos(be - end[i]);
            if (!isnan(r->nocause)) c[C_UNEXPL] += r->fe0 - pos(end[i] - be) - r->nocause;
            unsure |= !named[biggest(c)];
        }
    }
    for (int i = 0; i < 2 && r->nocause > 0; i++) {
        double c[NCAT]; memcpy(c, r->cat, sizeof c); int to = i ? C_COMPUTE : C_FRONT;
        c[C_UNEXPL] -= r->nocause; c[to] = (isnan(c[to]) ? 0 : c[to]) + r->nocause;
        fronts |= !named[biggest(c)];
    }
    if (unsure) add_text(out, n, " (uncertain)");
    if (fronts && !named[C_UNEXPL]) add_text(out, n, " (depends on front-end stalls)");
}
/* PMU_CAUSES=pass2.csv:pass4.csv : the CSVs that the detail passes of the same program wrote. For each
 * thread and section: events per instruction, which describe another run of the same work.      */
#define MAXCAUSE 512
#define MAXR 256                 /* most threads of a program */
typedef struct { char thread[32], section[32]; double ev[3], ins[3]; } cause_t;
static cause_t cause_tab[MAXCAUSE]; static int ncause;
static void plain_name(char *out, const char *in) {          /* "name:1234" -> "name": thread ids differ from run to run */
    snprintf(out, 32, "%.31s", in); char *p = strrchr(out, ':');
    if (p && p[1] && strspn(p + 1, "0123456789") == strlen(p + 1)) *p = 0;
}
#if defined(__linux__)
/* Threads started by libraries inherit the name of their creator, so a name can appear several times in one list. The
 * first one is the named thread; the others are kept apart, together, under "name+".                               */
static void list_name(char *out, const char *name, char seen[][32], int *nseen) {
    char t[32]; plain_name(t, name); int again = 0;
    for (int i = 0; i < *nseen; i++) again |= !strcmp(seen[i], t);
    if (!again && *nseen < MAXR) memcpy(seen[(*nseen)++], t, 32);
    snprintf(out, 32, "%.30s%s", t, again ? "+" : "");
}
#endif
static cause_t *cause_row(const char *thread, const char *section, int make) {
    char t[32]; plain_name(t, thread);
    for (int i = 0; i < ncause; i++) if (!strcmp(cause_tab[i].thread, t) && !strcmp(cause_tab[i].section, section)) return &cause_tab[i];
    if (!make || ncause == MAXCAUSE) return NULL;
    cause_t *c = &cause_tab[ncause++]; memset(c, 0, sizeof *c);
    memcpy(c->thread, t, 32); snprintf(c->section, 32, "%.31s", section);
    return c;
}
#if defined(__linux__)
static void causes_load(const char *paths) {
    static const int want[3] = { BMP, I1, ITW }; static char list[4096], line[4096]; char *save = NULL;
    snprintf(list, sizeof list, "%s", paths);
    for (char *path = strtok_r(list, ":", &save); path; path = strtok_r(NULL, ":", &save)) {
        FILE *f = fopen(path, "r"); int at[6] = { -1, -1, -1, -1, -1, -1 };      /* thread section instructions, 3 events */
        if (!f) { printf("causes:   cannot read %s\n", path); continue; }
        static char seen[MAXR][32]; int nseen = 0;
        for (int row = 0; fgets(line, sizeof line, f); row++) {
            char *cell[80], *p = line; int n = 0;
            while (p && n < 80) { cell[n++] = p; p = strchr(p, ','); if (p) *p++ = 0; }
            cell[n - 1][strcspn(cell[n - 1], "\r\n")] = 0;
            if (row == 0) {
                const char *name[6] = { "thread", "section", cname[INS], cname[want[0]], cname[want[1]], cname[want[2]] };
                for (int i = 0; i < n; i++) for (int k = 0; k < 6; k++) if (!strcmp(cell[i], name[k])) at[k] = i;
                if (at[0] < 0 || at[1] < 0 || at[2] < 0) { printf("causes:   %s is not a CSV of this harness\n", path); break; }
                continue;
            }
            char who[32]; snprintf(who, sizeof who, "%.31s", cell[at[0]]);
            if (!strcmp(cell[at[1]], "whole-program")) list_name(who, cell[at[0]], seen, &nseen);
            if (at[2] >= n || !cell[at[2]][0]) continue;
            for (int k = 0; k < 3; k++) {
                if (at[3 + k] < 0 || at[3 + k] >= n || !cell[at[3 + k]][0]) continue;
                cause_t *c = cause_row(who, cell[at[1]], 1);
                if (c) { c->ev[k] += atof(cell[at[3 + k]]); c->ins[k] += atof(cell[at[2]]); }
            }
        }
        fclose(f);
    }
    printf("causes:   front-end events of %d threads or sections, from the detail passes\n", ncause);
}
#endif
static void causes_apply(row_t *r, const char *thread, const char *section) {
    const cause_t *c = cause_row(thread, section, 0);
    r->known = 0;
    for (int k = 0; k < 3; k++) { r->rate[k] = c && c->ins[k] > 0 ? c->ev[k] / c->ins[k] : 0; r->known |= c && c->ins[k] > 0; }
}
static void pct(double v) { if (!isnan(v)) printf(" %6.1f%%", 100 * v); else printf("     n/m"); }
static void num(double v, int ok) { if (ok && !isnan(v)) printf(" %7.2f", v); else printf("     n/m"); }
static double hidden_cyc(const expl_t *e) { return pos(e->alone_cyc - e->hi); }   /* pos(NM) = 0: checked by the caller */

/* the tables, for any list of rows (sections of one thread, or threads of a program) */
static void print_tables(const char *what, row_t *rows, int n, int total_row) {
    char lab[256]; int full = 0;
    if (on[CYC]) {
        printf("\n-- what the code did (n/m = not counted in this pass) --\n");
        printf("%-14s %9s %5s | %7s %7s %7s %7s %7s %7s | %7s %7s %7s | %7s %7s %7s %7s\n", what, "Minstr", "IPC", "loads", "stores",
               "int", "fp", "simd", "branch", "L1D/kI", "L2/kI", "L3/kI", "misp/kI", "dwlk/kI", "L1I/kI", "iwlk/kI");
        for (int i = 0; i < n; i++) {
            static const int mix[] = { LD, ST, IOP, FOP, VOP, BR }, per[] = { M1, M2, M3, BMP, DTW, I1, ITW };
            row_t *t = &rows[i]; double I = on[INS] && t->c[INS] > 0 ? t->c[INS] : NM;
            if (total_row && i == n - 1) printf("----\n");
            if (on[INS]) printf("%-14s %9.2f %5.2f |", t->name, t->c[INS] / 1e6, t->c[CYC] > 0 ? t->c[INS] / t->c[CYC] : 0);
            else printf("%-14s %9s %5s |", t->name, "n/m", "n/m");
            for (int j = 0; j < 6; j++) pct(on[mix[j]] ? t->c[mix[j]] / I : NM);
            for (int j = 0; j < 7; j++) { if (j == 0 || j == 3) printf(" |"); num(1000 * t->c[per[j]] / I, on[per[j]]); }
            printf("\n");
        }
        printf("(ops: %% of instructions; the rest: events per 1000 instructions)\n");
    }
    for (int i = 0; i < n; i++) if (split_time(&rows[i]).e.counted != 2) full = 1;
    if (!full) {                                               /* a detail pass: only what it can tell */
        printf("\n-- front end and address translation (share of wall time; the split of the time is in pass 1) --\n");
        printf("%-14s %10s | %8s %8s %8s | %12s\n", what, "time ms", "fe stalls", "fetch<=", "mispr.<=", "data walks<=");
        for (int i = 0; i < n; i++) {
            row_t *t = &rows[i]; split_t r = split_time(t);
            if (total_row && i == n - 1) printf("----\n");
            printf("%-14s %10.2f | ", t->name, t->wall / 1e6); pct(r.cat[C_FRONT]); printf(" "); pct(r.fetch); printf(" "); pct(r.mis);
            printf(" |     "); pct(on[DTW] && walk_price > 0 ? least(t->c[DTW] * walk_price * ns_per_cycle / t->wall, 1) : NM); printf("\n");
        }
        printf("(<= the most it can cost; data walks: page-table walks x their price one at a time, so the most they can cost;\n"
               " in pass 1 this time is part of MEMORY)\n");
        return;
    }

    int m_est = !on[SBM], f_est = 1, i_est = !(on[SFE] && on[SBE]);
    printf("\n-- where the time went: CATEGORIES (same on every board; share of wall time) --\n");
    printf("%-14s %10s | %8s %8s %9s %7s %7s %8s | %s\n", what, "time ms", i_est || m_est ? "COMPUTE~" : "COMPUTE",
           m_est ? "MEMORY~" : "MEMORY", f_est ? "FRONT-END~" : "FRONT-END", "SYSTEM", "WAITING", "UNEXPL.", "label");
    for (int i = 0; i < n; i++) {
        split_t r = split_time(&rows[i]); label_of(&r, lab, sizeof lab);
        if (total_row && i == n - 1) printf("----\n");
        printf("%-14s %10.2f |", rows[i].name, rows[i].wall / 1e6);
        for (int c = 0; c < NCAT; c++) { pct(r.cat[c]); if (c < 2) printf(" "); if (c == 2) printf("  "); }
        printf("  | %s\n", lab);
    }
    printf("(~ estimate; no mark: measured; n/m: not measured, so its time is inside another column)\n");

    printf("\n-- sub-categories (the detail this board can give; share of wall time) --\n");
    printf("%-14s | %7s %7s | %7s %8s %15s | %7s %7s %8s | %7s %7s | %7s %7s %7s\n", what, i_est ? "issue~" : "issue", "results~", "on-chip~", "off-chip~",
           "memory range", "fetch~", "mispr.~", "no cause", "faults~", "other~", "preempt", "blocked", "device");
    for (int i = 0; i < n; i++) {
        split_t r = split_time(&rows[i]); char rg[32] = "n/m";
        if (!isnan(r.lo)) snprintf(rg, sizeof rg, "%.1f..%.1f%%", 100 * r.lo, 100 * r.hi);
        if (total_row && i == n - 1) printf("----\n");
        printf("%-14s |", rows[i].name); pct(r.issue); pct(r.res); printf(" |"); pct(r.near); printf(" "); pct(r.far); printf(" %15s |", rg);
        pct(r.fetch); pct(r.mis); printf(" "); pct(r.nocause); printf(" |"); pct(r.faults); pct(r.sysother); printf(" |");
        pct(r.preempt); pct(r.blocked); pct(r.device); printf("\n");
    }
    printf("(results: waiting for an earlier result or a busy unit; range: least and most the misses can cost)\n");
    if (on[SFE] && on[SBE])
        printf("(no cause: front-end stalls that no counted event explains; part of UNEXPLAINED%s)\n",
               ncause ? "" : ".\n The events are counted in the detail passes: run those first, then give their CSVs with PMU_CAUSES");
    if (cache_cpus[0] > 1 || cache_cpus[1] > 1 || cache_cpus[2] > 1)
        printf("(shared caches: each thread's own misses are counted, but the extra misses it suffers because other\n"
               " threads share the cache cannot be separated: that part is an estimate)\n");
    if (counters_per_core)
        printf("(this board's counters count the whole core: when other tasks ran during a row, its counts\n"
               " include their work, and the split of its time is an estimate)\n");

    printf("\n-- delays (ms): memory alone = every miss at its full latency; hidden = the part that certainly\n"
           "   cost nothing, because misses overlapped each other or other work --\n");
    printf("%-14s | %10s %10s %10s | %10s %10s | %9s %9s %9s\n", what, "mem alone", "exposed~", "hidden>=",
           "preempted", "blocked", "forced-sw", "volunt-sw", "faults");
    for (int i = 0; i < n; i++) {
        row_t *t = &rows[i]; split_t r = split_time(t); double tau = ns_per_cycle / 1e6;
        if (total_row && i == n - 1) printf("----\n");
        printf("%-14s |", t->name);
        if (isnan(r.e.alone_cyc)) printf(" %10s", "n/m"); else printf(" %10.3f", r.e.alone_cyc * tau);
        if (isnan(r.e.mem)) printf(" %10s", "n/m"); else printf(" %10.3f", r.e.mem * tau);
        if (isnan(r.e.alone_cyc)) printf(" %10s |", "n/m"); else printf(" %10.3f |", hidden_cyc(&r.e) * tau);
        if (!isnan(r.preempt)) printf(" %10.3f %10.3f |", r.preempt * t->wall / 1e6, r.blocked * t->wall / 1e6);
        else printf(" %10s %10s |", "n/m", "n/m");
        if (t->ivcs >= 0) printf(" %9ld %9ld", t->ivcs, t->vcs); else printf(" %9s %9s", "n/m", "n/m");
        if (can_system) printf(" %9.0f\n", t->faults); else printf(" %9s\n", "n/m");
    }
}
/* were the counts clean? and is the clock still the one the prices were measured at? */
static void print_quality(const row_t *rows, int n) {
    if (!works[CYC]) return;
    double win = 0; long mux = 0, lost = 0, neg = 0;
    for (int i = 0; i < n; i++) { win += rows[i].runs; mux += rows[i].mux; lost += rows[i].lost; neg += rows[i].neg; }
    printf("\nquality:  %.0f windows | scaled %ld | lost %ld | backwards %ld", win, mux, lost, neg);
    double t = 0;
    if (!WRAP32 && me && me->g.n) {                            /* time the busy loop again */
        busy_loop(PMU_STEPS);
        for (int i = 0; i < 5; i++) {
            delta_t d;
            if (probe(L_BUSY, NULL, 0, PMU_STEPS / 2, &d) && d.c[CYC] > 0 && (t == 0 || d.cpu / d.c[CYC] < t)) t = d.cpu / d.c[CYC];
        }
    }
    if (t > 0 && ns_per_cycle > 0) {
        double ch = 100 * (ns_per_cycle / t - 1);
        printf(" | clock %+.1f%% since the start%s", ch, fabs(ch) > 2 ? "  WARNING: the clock changed, so SYSTEM is not reliable" : "");
    }
    printf("\n");
}

/* CSV: one line per row, for spreadsheets and the repository's results. Empty = not measured. */
static void csv_header(FILE *f) {
    fprintf(f, "thread,section,runs,time_ms,compute_pct,memory_pct,frontend_pct,system_pct,waiting_pct,unexplained_pct,"
               "issue_pct,results_pct,onchip_pct,offchip_pct,memory_lo_pct,memory_hi_pct,fetch_pct,mispredict_pct,"
               "faults_pct,system_other_pct,preempted_pct,blocked_pct,device_pct,backend_stall_pct,fe_no_cause_pct,"
               "mem_alone_ms,mem_exposed_ms,mem_hidden_ms,label,pass,scaled,lost,backwards,page_faults");
    for (int k = 0; k < NC; k++) fprintf(f, ",%s", cname[k]);
    fprintf(f, "\n");
}
static void cell(FILE *f, double v, double times, int digits) { if (isnan(v)) fprintf(f, ","); else fprintf(f, ",%.*f", digits, v * times); }
static void csv_row(FILE *f, const char *thread, const row_t *w) {
    split_t r = split_time(w); char lab[256]; label_of(&r, lab, sizeof lab);
    double tau = ns_per_cycle / 1e6;
    fprintf(f, "%s,%s,%.0f,%.4f", thread, w->name, w->runs, w->wall / 1e6);
    for (int c = 0; c < NCAT; c++) cell(f, r.cat[c], 100, 2);
    double v[] = { r.issue, r.res, r.near, r.far, r.lo, r.hi, r.fetch, r.mis, r.faults, r.sysother, r.preempt, r.blocked, r.device, r.be, r.nocause };
    for (size_t i = 0; i < sizeof v / sizeof v[0]; i++) cell(f, v[i], 100, 2);
    cell(f, r.e.alone_cyc, tau, 4); cell(f, r.e.mem, tau, 4); cell(f, isnan(r.e.alone_cyc) ? NM : hidden_cyc(&r.e), tau, 4);
    fprintf(f, ",%s,%d,%ld,%ld,%ld", lab, pass, w->mux, w->lost, w->neg);
    cell(f, can_system ? w->faults : NM, 1, 0);
    for (int k = 0; k < NC; k++) cell(f, on[k] ? w->c[k] : NM, 1, 0);
    fprintf(f, "\n");
}
/* a total becomes a row: averages per run. Windows in which the counters never ran are left out
 * of the counts and made up for in proportion to the running time that WAS counted.          */
static void to_row(const delta_t *d, double runs, row_t *r) {
    double k = 1 / runs, fill = d->lost && d->cpu_ok > 0 ? d->cpu / d->cpu_ok : 1;
    for (int j = 0; j < NC; j++) r->c[j] = d->c[j] * k * fill;
    r->run = (have_cpu_clock ? d->cpu : d->wall) * k; r->wall = d->wall * k; r->runs = runs;
    r->delay = d->delay < 0 || !have_cpu_clock ? -1 : d->delay * k; r->faults = d->faults * k;
    r->mux = d->mux; r->lost = d->lost; r->neg = d->neg;
}
static int thread_rows(thr_t *t, row_t *rows) {                 /* one row per section, per run */
    int m = 0;
    for (int s = 0; s < t->nsec; s++) {
        if (!t->runs[s]) continue;
        row_t *r = &rows[m++];
        snprintf(r->name, 32, "%s", t->sname[s]);
        to_row(&t->tot[s], (double)t->runs[s], r);
        r->ivcs = r->vcs = -1;
        causes_apply(r, t->name, r->name);
    }
    return m;
}
static void report_thread(thr_t *t) {
    static row_t rows[MAXS]; int m = thread_rows(t, rows);
    printf("\n=== thread: %s (average per run of each section) ===\n", t->name);
    printf("%-14s %6s\n", "section", "runs");
    for (int i = 0; i < m; i++) printf("%-14s %6.0f\n", rows[i].name, rows[i].runs);
    print_tables("section", rows, m, 0);
    print_quality(rows, m);
    if (!t->watch) return;
    /* who used the core during each section, as a share of the section's wall time */
    printf("\n-- who used the core during each section (share of wall time; others = other programs and the OS) --\n");
    for (int s = 0; s < t->nsec; s++) {
        if (!t->runs[s] || t->uwall[s] <= 0) continue;
        double w = t->uwall[s], ours = 0;
        printf("%-14s |", t->sname[s]);
        for (int u = 0; u < t->un[s]; u++) {
            if (strcmp(t->uname[s][u], "idle")) ours += t->uns[s][u];
            if (t->uns[s][u] >= 0.005 * w) printf(" %s %.0f%% |", t->uname[s][u], 100 * t->uns[s][u] / w);
        }
        if (t->uidle[s] >= 0) {                                   /* core's idle time known */
            double others = w - t->uidle[s] - ours;
            printf(" others %.0f%% | idle %.0f%% |", 100 * (others > 0 ? others : 0) / w, 100 * t->uidle[s] / w);
        }
        printf("\n");
    }
}
int pmu_save_csv(const char *path) {
    FILE *f = fopen(path, "w"); if (!f) return -1;
    static row_t rows[MAXS];
    csv_header(f);
    for (int i = 0; i < nthreads; i++) {
        int m = thread_rows(&threads[i], rows);
        for (int j = 0; j < m; j++) csv_row(f, threads[i].name, &rows[j]);
    }
    fclose(f);
    return 0;
}
void pmu_report(void) {
    reported = 1;
    if (off) return;
    int shown = 0;
    for (int i = 0; i < nthreads; i++) {
        thr_t *t = &threads[i];
        if (t->active && t->cur >= 0 && t == me) { sec_end(t, t->cur); t->cur = -1; }   /* close an open checkpoint */
        int any = 0; for (int s = 0; s < t->nsec; s++) any |= t->runs[s] > 0;
        if (any) { report_thread(t); shown = 1; }
    }
    const char *csv = getenv("PMU_CSV");                          /* PMU_CSV=file.csv: also save a CSV */
    if (shown && csv && pmu_save_csv(csv) == 0) printf("\nsaved %s\n", csv);
#if defined(__linux__)
    const char *maps = getenv("PMU_MAPS");                        /* PMU_MAPS=file: where program, libraries, heap and stacks lie */
    FILE *in = maps ? fopen("/proc/self/maps", "r") : NULL, *to = in ? fopen(maps, "w") : NULL;
    if (to) { char l[512]; while (fgets(l, sizeof l, in)) fputs(l, to); fclose(to); }
    if (in) fclose(in);
#endif
    fflush(stdout);
}

/* ============== RUN MODE (Linux): profile ANY program, every thread, unchanged ==============
 * pmu_run(argv) starts the program under ptrace. Linux stops each new thread before its first
 * instruction, so the counters are attached to every thread from its birth, whatever the
 * program does. When a thread exits, its counters and the kernel's scheduling numbers for it
 * are read. Nothing in the program has to change.                                           */
#if defined(__linux__)
#include <signal.h>
#include <sys/ptrace.h>
#include <sys/wait.h>
typedef struct { pid_t tid; grp_t g; int tck; uint64_t born; int done; row_t r; } trk_t;
static trk_t trk[MAXR]; static int ntrk;

static void trk_add(pid_t tid) {                   /* new thread: counters on before it runs */
    if (ntrk == MAXR) return;
    trk_t *t = &trk[ntrk++]; memset(t, 0, sizeof *t); t->tid = tid; t->born = now_ns();
    if (works[CYC]) group_open(&t->g, pass_key[pass - 1], pass_n[pass - 1], tid);
    t->tck = perf_open(PERF_TYPE_SOFTWARE, PERF_COUNT_SW_TASK_CLOCK, tid, -1, 1);  /* ns on a core */
}
static void trk_end(pid_t pid, pid_t tid) {        /* thread about to exit: read everything */
    trk_t *t = NULL; char p[128];
    for (int i = 0; i < ntrk; i++) if (trk[i].tid == tid && !trk[i].done) t = &trk[i];
    if (!t) return;
    row_t *r = &t->r; snap_t a, b; delta_t d; uint64_t v[4] = {0};
    memset(&a, 0, sizeof a); memset(&b, 0, sizeof b);
    if (t->tck >= 0) { if (read(t->tck, v, sizeof v) != sizeof v) v[3] = 0; close(t->tck); }
    group_read(&t->g, &b); group_close(&t->g);                    /* counted since birth: from 0 */
    b.cpu = v[3]; b.wall = now_ns() - t->born;
    sub(&a, &b, &d); to_row(&d, 1, r);
    snprintf(p, sizeof p, "/proc/%d/task/%d/schedstat", pid, tid);          /* ran ns, waited-to-run ns */
    FILE *f = fopen(p, "r"); unsigned long long ran = 0, wait = 0;
    if (f) { if (fscanf(f, "%llu %llu", &ran, &wait) != 2) ran = wait = 0; fclose(f); }
    r->delay = ran > 0 ? (double)wait : -1;                        /* 0 0: kernel does not record it */
    if (r->run <= 0) r->run = (double)ran;
    snprintf(p, sizeof p, "/proc/%d/task/%d/stat", pid, tid);               /* page faults: fields 10 and 12 */
    if ((f = fopen(p, "r"))) {
        char line[512]; unsigned long mn = 0, mj = 0; char *q;
        if (fgets(line, sizeof line, f) && (q = strrchr(line, ')')) &&
            sscanf(q + 1, " %*c %*d %*d %*d %*d %*d %*u %lu %*u %lu", &mn, &mj) == 2) r->faults = (double)(mn + mj);
        fclose(f);
    }
    snprintf(p, sizeof p, "/proc/%d/task/%d/status", pid, tid);             /* name, switch counts */
    if ((f = fopen(p, "r"))) {
        char line[128];
        while (fgets(line, sizeof line, f)) {
            if (!strncmp(line, "Name:", 5)) sscanf(line + 5, "%15s", r->name);
            sscanf(line, "voluntary_ctxt_switches: %ld", &r->vcs);
            sscanf(line, "nonvoluntary_ctxt_switches: %ld", &r->ivcs);
        }
        fclose(f);
    }
    t->done = 1;
}
static void report_run(void) {
    static row_t rows[MAXR + 1]; static pid_t tids[MAXR]; int n = 0; row_t all; memset(&all, 0, sizeof all);
    snprintf(all.name, 32, "ALL");
    for (int i = 0; i < ntrk; i++) {
        if (!trk[i].done) continue;
        row_t *r = &trk[i].r; tids[n] = trk[i].tid; rows[n++] = *r;   /* one row per thread */
        for (int k = 0; k < NC; k++) all.c[k] += r->c[k];          /* and the whole program */
        all.run += r->run; all.wall += r->wall; all.ivcs += r->ivcs; all.vcs += r->vcs; all.faults += r->faults;
        all.delay = (all.delay < 0 || r->delay < 0) ? -1 : all.delay + r->delay;
    }
    static char dup[MAXR];                                         /* same name twice: add the thread id */
    for (int i = 0; i < n; i++) { dup[i] = 0; for (int j = 0; j < n; j++) if (j != i && !strcmp(rows[j].name, rows[i].name)) dup[i] = 1; }
    for (int i = 0; i < n; i++) if (dup[i]) { char b[32]; snprintf(b, sizeof b, "%.20s:%d", rows[i].name, (int)tids[i]); memcpy(rows[i].name, b, 32); }
    rows[n++] = all;
    static char seen[MAXR][32]; int nseen = 0;
    for (int i = 0; i < n; i++) { char who[32]; list_name(who, rows[i].name, seen, &nseen); causes_apply(&rows[i], who, "whole-program"); }
    print_tables("thread", rows, n, 1);
    print_quality(rows, n - 1);
    const char *csv = getenv("PMU_CSV");
    FILE *f = csv ? fopen(csv, "w") : NULL;
    if (f) { csv_header(f); for (int i = 0; i < n; i++) { row_t w = rows[i]; w.runs = 1; snprintf(w.name, 32, "whole-program"); csv_row(f, rows[i].name, &w); } fclose(f); printf("saved %s\n", csv); }
    printf("(ALL = the threads added up: a program can use several cores at once, so its time can\n"
           " exceed the run time)\n");
}

int pmu_run(char *argv[]) {
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {                                                /* the program to profile */
        ptrace(PTRACE_TRACEME, 0, NULL, NULL); raise(SIGSTOP);
        execvp(argv[0], argv); perror(argv[0]); _exit(127);
    }
    int st; waitpid(pid, &st, 0);
    ptrace(PTRACE_SETOPTIONS, pid, NULL, (void *)(long)(PTRACE_O_TRACECLONE | PTRACE_O_TRACEEXEC |
           PTRACE_O_TRACEEXIT | PTRACE_O_EXITKILL));
    ptrace(PTRACE_CONT, pid, NULL, NULL);
    uint64_t t0 = 0, t1 = 0; int code = 0;
    for (;;) {
        pid_t w = waitpid(-1, &st, __WALL);
        if (w < 0) break;                                          /* no threads left */
        if (WIFEXITED(st) || WIFSIGNALED(st)) {
            if (w == pid) { t1 = now_ns(); code = WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st); }
            continue;
        }
        if (!WIFSTOPPED(st)) continue;
        int sig = WSTOPSIG(st), evt = st >> 16, fwd = 0;
        if (sig == SIGTRAP && evt == PTRACE_EVENT_EXEC) { t0 = now_ns(); trk_add(pid); }   /* program starts */
        else if (sig == SIGTRAP && evt == PTRACE_EVENT_CLONE) {    /* new thread: still stopped */
            unsigned long nt; ptrace(PTRACE_GETEVENTMSG, w, NULL, &nt); trk_add((pid_t)nt);
        }
        else if (sig == SIGTRAP && evt == PTRACE_EVENT_EXIT) trk_end(pid, w);
        else if (sig == SIGSTOP && evt == 0) fwd = 0;              /* a new thread's first stop */
        else if (evt == 0) fwd = sig;                              /* the program's own signal: pass it on */
        ptrace(PTRACE_CONT, w, NULL, (void *)(long)fwd);
    }
    if (!t0) { printf("\nprogram %s did not start (exit code %d)\n", argv[0], code); return code ? code : 1; }
    printf("\n=== program: %s   exit code %d   run time %.1f ms   threads %d ===\n", argv[0], code, (t1 - t0) / 1e6, ntrk);
    report_run();
    return code;
}
#else
int pmu_run(char *argv[]) { (void)argv; printf("pmu_run: only on Linux; use pmu_profile()\n"); return -1; }
#endif

/* profile a function (all boards; the way to run "any code" on a microcontroller):
 * the whole call is one section, and the report lists every task that used the core.
 * A board that counts only one event at a time runs the function once per event, and the
 * counts are put together: the function must then do the same work each time.          */
void pmu_profile(const char *name, void (*fn)(void)) {
    if (!inited) pmu_init();
    int again = !off && slots == 1 && npass > 1 && me != NULL;
    if (!again) { pmu_start(name); fn(); pmu_stop(name); pmu_report(); return; }
    int seen[NC] = {0}, s = section(me, name);
    for (int p = 0; p < npass; p++) {
        open_set(pass_key[p], pass_n[p]);
        for (int k = 0; k < NC; k++) seen[k] += on[k];
        sec_begin(me, s); fn(); sec_end(me, s);
    }
    for (int k = 0; k < NC; k++) { on[k] = seen[k] > 0; if (on[k]) me->tot[s].c[k] *= (double)npass / seen[k]; }
    pmu_report();
}
