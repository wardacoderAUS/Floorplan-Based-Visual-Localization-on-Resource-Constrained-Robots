# Proof: checking the results of the first try

Written after the runs, to find out which results can be trusted and why the others are wrong. Neither program needs the board.

| File | Question it answers |
|---|---|
| `check_results.py` | Which results agree with something known independently? Computes every number from `../results/` and prints the reference beside it |
| `check_results_output.txt` | its output |
| `prove_errors.c` | Does the code itself cause the errors? Calls `perf_value`, `sub`, `fit_costs` and `split_time` of the unmodified `../harness/pmu_harness/pmu.c` with inputs whose right answer is known |
| `prove_errors_output.txt` | its output |

```bash
cd shams/archived/harness-first-try
python3 proof/check_results.py
gcc -O2 -w proof/prove_errors.c -o /tmp/prove_errors -lm -pthread && /tmp/prove_errors
```

**Limits.** `prove_errors.c` shows that the code turns correct inputs into the wrong answers seen on the board. The counts of the
calibration sweep were not saved, so *which* of its windows went wrong in a given start-up cannot be recovered. The clean sweep in part 2
uses the latencies measured on the board and the misses that such reads must cause for its cache sizes; it is not a recording.

The conclusions are in [`../README.md`](../README.md), sections 6 and 7.
