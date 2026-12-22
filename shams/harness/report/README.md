# Report

The written report on the harness: what problem it solves, how the method works, how it
generalizes to any program and any board, the validation program, the first experiment and
its analysis, the ORB-SLAM3 experiment design, the first try on the Raspberry Pi 5 with its errors and their
correction, the evaluation plan and the limitations.

## What is in this folder

| File | What it is |
|---|---|
| `Counter_Based_Harness_Report.pdf` | the report (11 pages, two-column) |
| `report.tex` | its LaTeX source, so it can be edited and rebuilt |

## Contents of the report

| Section | Covers |
|---|---|
| Abstract | the problem, the approach, the targets, the first result |
| 1. Introduction | why a run time is not enough; the gap in existing tools; contributions |
| 2. Background | hardware counters; memory hierarchy; in-order vs out-of-order cores (hidden latency); running, preempted and blocked time |
| 3. Harness design | requirements; architecture (figure); counters; counter tests, groups and passes; hardware sweep (with code); finding every thread; attribution equations; categories and sub-categories; memory range and hidden latency; output; platform layer for each board |
| 4. Generalisation | why it works for any code and any hardware: eight design decisions; detail available per board |
| 5. Validation program | design principles; the threads, their code and their expected labels; the acceptance test |
| 6. Preliminary test | the laptop experiment: setup, code used, results (tables and figure), analysis |
| 7. Application: ORB-SLAM3 | a real SLAM system as the workload: instrumentation (16 sections), experimental design (EuRoC MH_01_easy, two modes), metrics (bottleneck, checkpoint cost, trajectory accuracy), build changes |
| 8. First try on the Raspberry Pi 5 | what was right, what was wrong and why, the open question, the state of the corrected version |
| 9. Evaluation plan | what will be measured on the four target boards |
| 10. Limitations | what the method cannot do |
| 11. Conclusion | |

## How to rebuild the PDF

With a LaTeX installation (TeX Live or MacTeX):

```bash
pdflatex report.tex && pdflatex report.tex      # twice, for references
```

The source uses only standard packages (`tikz`, `pgfplots`, `listings`, `tabularx`, …) and
needs no other files.

## Where the numbers come from

Every result in Section 6 comes from `../experiments/laptop/raw/output.txt`;
the means and ranges are in `../experiments/laptop/summary.csv`. The numbers of Section 8 come from the raw files of the first
try in `../../archived/harness-first-try/results/`; `check_results.py` in its `proof/` folder computes them. The corrected runs are not in the report yet.
