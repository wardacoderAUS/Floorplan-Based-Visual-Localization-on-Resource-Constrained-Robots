# Tests of the method, without a board

`test_method.c` checks the part of `../pmu.c` that turns counts into explanations. It needs no hardware counter, so
it runs on any Linux machine in under a second. It is the first check after a change in `pmu.c`; the second is
[`../../acceptance/`](../../acceptance/), on the board.

```bash
cd shams/harness/pmu_harness
gcc -O2 tests/test_method.c -o /tmp/test_method -pthread -lm && /tmp/test_method
```

| File | What it is |
|---|---|
| `test_method.c` | includes `pmu.c` and calls its functions with inputs whose answer is known; prints PASS or FAIL per line |
| `recompute.c` | applies the current method to the saved counts of an older run (used by `../../acceptance/test_acceptance.py`) |

| Part | Input | What must come out |
|---|---|---|
| windows | a counter that took turns; half a window; an empty window; a count that falls | the arithmetic of the first try gives 1.8e19, the current one 50; scaled, lost and backwards are reported |
| prices | a made-up memory hierarchy with the Raspberry Pi 5's sizes and latencies | the prices it was made from; 3% noise moves none by 10%; levels that cannot be separated are refused |
| Raspberry Pi 5 | counts recorded in the first try | the label each program implies; categories add up to 100% |
| causes of the same size | the stall counts of 4 chains measured on the Raspberry Pi 5; shares 5.8 and 6.2 points apart; two categories at 51/49 and 49/51 | both causes named below 6 points, one above; the same label whichever is larger |
| detail pass | shares of SYSTEM and WAITING below 1%, as measured on the board | `(detail pass)`, no label |
| front-end stalls | the same loop in three saved runs; random branches with and without events; stalls with many and with no instruction misses | MEMORY agrees within 3 points; FRONT-END only as far as events support it |
| events from the detail passes | a small CSV | matched by thread and section; library threads apart |
| other boards | made-up counts for a Cortex-A57, a Cortex-A78AE, GAP9, a polled device | right category; `n/m` where the board cannot tell |

**Result:** all lines pass (checked on x86-64, GCC 13).

**What it does not show.** The Raspberry Pi 5 counts have no front-end stalls (they were not counted then), and
counts from memory-hungry runs were themselves scaled estimates. That the counters behave this way on a board, and
that the prices found there are right, is only shown by the acceptance test.
