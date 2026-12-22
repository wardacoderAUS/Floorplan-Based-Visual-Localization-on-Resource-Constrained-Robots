# Acceptance tests on the Raspberry Pi 5

**Question:** can the harness be trusted on this board? **Expectation:** every line passes. What each line checks and why:
[`../../../acceptance/README.md`](../../../acceptance/README.md).

| Folder | Commit of the code | Result | The line that failed | Who was wrong |
|---|---|---|---|---|
| [`commit-2541d6d/`](commit-2541d6d/) | `2541d6d` | 32 of 33: **FAIL** | `compute`: 160 M fp operations expected, 120 M counted | the expected value |
| [`commit-2c54a64/`](commit-2c54a64/) | `2c54a64` | 35 of 36: **FAIL** | `compute`: waiting on results expected, issue printed | the label: a tie |
| [`commit-d3ab4b0/`](commit-d3ab4b0/) | `d3ab4b0` | 38 of 39: **FAIL** | `seq-mem`: categories within 3 points expected, 4.4 found | the check: a real event of the operating system |
| [`commit-edc8a1f-first/`](commit-edc8a1f-first/) | `edc8a1f` | 42 of 42: **PASS** | - | - |
| [`commit-edc8a1f-repeat/`](commit-edc8a1f-repeat/) | `edc8a1f` | 41 of 42: **FAIL** | checkpoint `lookup`: categories within 3 points expected, 10.8 found | the method: front-end stalls were taken for a cause |

All files are the raw output, unchanged. They were made with:

```bash
git checkout <commit>
cd shams/harness
python3 acceptance/acceptance.py <output folder>
```

## Results

| | `2541d6d` | `2c54a64` | `d3ab4b0` | `edc8a1f` first | `edc8a1f` repeat | File |
|---|---|---|---|---|---|---|
| `compute`: instructions / cycles per pass | 5.00 / 4.00 | 6.00 / 4.00 | 4.00 / 4.00 | 4.00 / 4.00 | 4.00 / 4.00 | `workload<i>.csv` |
| `compute`: cycles stalled in the back end | 56.24% | 49.99 to 50.00% | 74.98 to 74.99% | 74.98 to 74.99% | 74.98 to 74.99% | `workload<i>.csv` |
| `seq-mem`: spread over 5 runs, wall time / running time (points) | 0.17 / 0.15 | 0.20 / 0.10 | **4.37** / 0.11 | 0.14 / 0.11 | 0.38 / 0.04 | `workload<i>.csv` |
| `rand-mem`: the same | 0.94 / 0.94 | 0.86 / 0.85 | 1.08 / 0.96 | 0.83 / 0.81 | 0.79 / 0.79 | `workload<i>.csv` |
| checkpoint `lookup`: MEMORY as printed then | 91.4 to 91.9% | 77.8 to 78.6% | 77.6 to 78.1% | 77.3 to 78.5% | **67.6** to 78.4% | `checkpoints<i>.csv` |
| wrapped, scaled, lost or backwards counts | 0 | 0 | 0 | 0 | 0 | `acceptance.txt` |

The spreads are computed by `python3 acceptance/test_acceptance.py`, which prints them for every folder here.

## Analysis

- **Right in all five runs (measured):** no impossible count, no counter that took turns, memory prices found in every start-up and stable, the known
  number of misses in `rand-mem`. These are the errors of the first try.
- **Wrong in the first three runs:** something around the harness, not a count. **Wrong in the fifth:** the method, which was corrected. It had
  already changed between the first and the second run (`lookup`: MEMORY 91 to 92%, then 78%), and no line of the test noticed it. Evidence, alternatives considered and decisions:
  [`CHANGES.md`](../../../pmu_harness/CHANGES.md#the-first-acceptance-run), one section per run, and [`../loop-position/`](../loop-position/).
- **Not recorded in the first three runs:** the state of the machine (governor, temperatures, throttling) and the checksums of the code. The clock measured by the harness stayed
  within the limit of 2% in every run. The fourth and fifth run have both.

## Decision

One pass followed by one failure with the same code does not confirm the harness on this board. The test is repeated with the corrected method
before any experiment.
