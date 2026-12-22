/* border_case.c - a program with two equally large causes, so it has NO expected label.
 * One thread, "compute-4": the same arithmetic as "compute" in workload.c, with 4 independent chains
 * instead of 2. On the Raspberry Pi 5 (Cortex-A76) the core issues instructions in half of the cycles
 * and waits for results in the other half. Both programs should take the same time: a pass lasts as
 * long as one chain waits for its previous result, however many instructions fit into that wait.
 * So a share of the cycles says what the core was doing, not what would make the program faster.
 *
 * Linux: gcc -O2 border_case.c -o border_case -pthread && ./pmurun ./border_case */
#define _GNU_SOURCE                                   /* thread names */
#include <pthread.h>
#include <stdint.h>

static volatile uint64_t sink;

static void *compute4(void *arg) {
    (void)arg; pthread_setname_np(pthread_self(), "compute-4");
    float a = 5, b = 2, c = 3, d = 4;                 /* not 1: see compute() in workload.c */
    for (long i = 0; i < 40000000L; i++) {
        a = a * 0.9999f + 1e-4f; b = b * 0.9999f + 1e-4f; c = c * 0.9999f + 1e-4f; d = d * 0.9999f + 1e-4f;
    }
    sink = (uint64_t)(a + b + c + d);
    return NULL;
}
int main(void) {
    pthread_t t;
    if (pthread_create(&t, NULL, compute4, NULL) != 0) return 1;
    pthread_join(t, NULL);
    return 0;
}
