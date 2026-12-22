# Acceptance tests on the Raspberry Pi 5

**Question:** can the harness be trusted on this board? **Expectation:** every line passes. What each line checks and why:
[`../../../acceptance/README.md`](../../../acceptance/README.md).

| Folder | Commit of the code | Result | The line that failed | Who was wrong |
|---|---|---|---|---|
| [`commit-2541d6d/`](commit-2541d6d/) | `2541d6d` | 32 of 33: **FAIL** | `compute`: 160 M fp operations expected, 120 M counted | the expected value |
| [`commit-2c54a64/`](commit-2c54a64/) | `2c54a64` | 35 of 36: **FAIL** | `compute`: waiting on results expected, issue printed | the label: a tie |
| [`commit-d3ab4b0/`](commit-d3ab4b0/) | `d3ab4b0` | 38 of 39: **FAIL** | `seq-mem`: categories within 3 points expected, 4.4 found | the check: a real event of the operating system |

All files are the raw output, unchanged. They were made with:

```bash
git checkout <commit>
cd shams/harness
python3 acceptance/acceptance.py <output folder>
```

## Results

| | `2541d6d` | `2c54a64` | `d3ab4b0` | File |
|---|---|---|---|---|
| `compute`: instructions / cycles per pass | 5.00 / 4.00 | 6.00 / 4.00 | 4.00 / 4.00 | `workload<i>.csv` |
| `compute`: cycles stalled in the back end | 56.24% | 49.99 to 50.00% | 74.98 to 74.99% | `workload<i>.csv` |
| `seq-mem`: spread over 5 runs, wall time / running time (points) | 0.17 / 0.15 | 0.20 / 0.10 | **4.37** / 0.11 | `workload<i>.csv` |
| `rand-mem`: the same | 0.94 / 0.94 | 0.86 / 0.85 | 1.08 / 0.96 | `workload<i>.csv` |
| wrapped, scaled, lost or backwards counts | 0 | 0 | 0 | `acceptance.txt` |

The spreads are computed by `python3 acceptance/test_acceptance.py`, which prints them for every folder here.

## Analysis

- **Right in all three runs (measured):** no impossible count, no counter that took turns, memory prices found in every start-up and stable, the known
  number of misses in `rand-mem`. These are the errors of the first try.
- **Wrong each time:** something around the harness, not a count. Evidence, alternatives considered and decisions:
  [`CHANGES.md`](../../../pmu_harness/CHANGES.md#the-first-acceptance-run), one section per run.
- **Not recorded:** the state of the machine (governor, temperatures, throttling) and the checksums of the code. The clock measured by the harness stayed
  within the limit of 2% in every run. The test saves both from now on.

## Decision

No run is counted as a pass. The test is repeated with the corrected check before any experiment.
