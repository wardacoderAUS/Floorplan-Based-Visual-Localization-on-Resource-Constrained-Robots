/* fetch_case.c - a program whose time goes to fetching instructions: FRONT-END / instruction fetch.
 * One thread, "fetch", calls 4096 small functions in turn, again and again. Each function has its own 64-byte
 * line, so the code is 256 KB: more than the first-level instruction cache of the target boards (48 to 64 KB),
 * less than their second level. The order of the calls jumps through the code in steps of 16 KB, so the next
 * line is never the one that is needed. There is no data to load and only one addition per call.
 *
 * Why it is needed: front-end stalls are called a cause only if counted events support it. This program and
 * the random branches of demo.c make sure that real front-end causes are still found.
 *
 * Linux: gcc -O2 fetch_case.c -o fetch_case -pthread && ./pmurun ./fetch_case   (causes: see README.md) */
#define _GNU_SOURCE                                   /* thread names */
#include <pthread.h>
#include <stdint.h>

static volatile uint32_t sink;

/* f1000 ... f1fff: three hexadecimal digits a, b, c; defined in the order abc, so f1abc lies at (256a + 16b + c) x 64 bytes */
#define DEF(n)  static __attribute__((noinline, aligned(64))) uint32_t f##n(uint32_t x) { return x + (0x##n & 0xfff); }
#define DEF_C(p) DEF(p##0) DEF(p##1) DEF(p##2) DEF(p##3) DEF(p##4) DEF(p##5) DEF(p##6) DEF(p##7) \
                 DEF(p##8) DEF(p##9) DEF(p##a) DEF(p##b) DEF(p##c) DEF(p##d) DEF(p##e) DEF(p##f)
#define DEF_B(p) DEF_C(p##0) DEF_C(p##1) DEF_C(p##2) DEF_C(p##3) DEF_C(p##4) DEF_C(p##5) DEF_C(p##6) DEF_C(p##7) \
                 DEF_C(p##8) DEF_C(p##9) DEF_C(p##a) DEF_C(p##b) DEF_C(p##c) DEF_C(p##d) DEF_C(p##e) DEF_C(p##f)
DEF_B(10) DEF_B(11) DEF_B(12) DEF_B(13) DEF_B(14) DEF_B(15) DEF_B(16) DEF_B(17)
DEF_B(18) DEF_B(19) DEF_B(1a) DEF_B(1b) DEF_B(1c) DEF_B(1d) DEF_B(1e) DEF_B(1f)

/* called with the first digit changing fastest: the next function is 256 lines = 16 KB further */
#define CALL_A(bc) x = f10##bc(x); x = f11##bc(x); x = f12##bc(x); x = f13##bc(x); x = f14##bc(x); x = f15##bc(x); \
                   x = f16##bc(x); x = f17##bc(x); x = f18##bc(x); x = f19##bc(x); x = f1a##bc(x); x = f1b##bc(x); \
                   x = f1c##bc(x); x = f1d##bc(x); x = f1e##bc(x); x = f1f##bc(x);
#define CALL_B(z)  CALL_A(0##z) CALL_A(1##z) CALL_A(2##z) CALL_A(3##z) CALL_A(4##z) CALL_A(5##z) CALL_A(6##z) CALL_A(7##z) \
                   CALL_A(8##z) CALL_A(9##z) CALL_A(a##z) CALL_A(b##z) CALL_A(c##z) CALL_A(d##z) CALL_A(e##z) CALL_A(f##z)

static void *fetch(void *arg) {
    (void)arg; pthread_setname_np(pthread_self(), "fetch");
    uint32_t x = 1;
    for (int round = 0; round < 3000; round++) {      /* 12.3 million calls */
        CALL_B(0) CALL_B(1) CALL_B(2) CALL_B(3) CALL_B(4) CALL_B(5) CALL_B(6) CALL_B(7)
        CALL_B(8) CALL_B(9) CALL_B(a) CALL_B(b) CALL_B(c) CALL_B(d) CALL_B(e) CALL_B(f)
    }
    sink = x;
    return NULL;
}
int main(void) {
    pthread_t t;
    if (pthread_create(&t, NULL, fetch, NULL) != 0) return 1;
    pthread_join(t, NULL);
    return 0;
}
