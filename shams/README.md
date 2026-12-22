# Shams

This part of the project: measuring and explaining how the localization pipeline, and any
other program, runs on the four target boards (ESP32-P4, GAP9, Raspberry Pi 5, Jetson
Nano).

## Contents

| Folder | What is inside |
|---|---|
| [`harness/`](harness/) | the counter-based performance attribution harness |
| ├─ [`literature-review/`](harness/literature-review/) | review of existing timing tools and the gap they leave |
| ├─ [`pmu_harness/`](harness/pmu_harness/) | the code, with method, walkthrough, and what changed since the first try |
| ├─ [`acceptance/`](harness/acceptance/) | the test that decides whether the harness can be trusted on a board |
| ├─ [`report/`](harness/report/) | the report (PDF and LaTeX source) |
| ├─ [`experiments/`](harness/experiments/) | one folder per board: raw output, conditions, results, analysis |
| ├─ [`reproducibility/`](harness/reproducibility/) | scripts and procedure to repeat every experiment |
| └─ [`orbslam3/`](harness/orbslam3/) | ORB-SLAM3 with harness checkpoints |
| [`archived/`](archived/) | earlier tries, complete: code, results, logs, analysis |
| └─ [`harness-first-try/`](archived/harness-first-try/) | the first harness on the Raspberry Pi 5: what it did, its results, why some were wrong and how we proved it |

Start with [`harness/README.md`](harness/README.md).
