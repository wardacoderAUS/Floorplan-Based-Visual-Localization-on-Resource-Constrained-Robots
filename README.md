# Floorplan-Based Visual Localization on Resource-Constrained Robots

A visual localization pipeline that finds a camera's position by matching its images against a building floorplan, characterized and deployed on four embedded platforms: ESP32-P4, GAP9, Raspberry Pi 5 and Jetson (the Jetson Nano for now; the plan names the Orin Nano).

Each student’s experiments, research activities, and milestones are organized in their respective folders.

## Structure

```
env/                   pinned software versions
shams/
  harness/             counter-based performance attribution harness (done; first experiment done)
    literature-review/   review of existing timing tools and the gap they leave
    pmu_harness/         code: profiles any program, or any part of it (checkpoints), on all four boards, with walkthrough
    report/              report (PDF and LaTeX source)
    experiments/         results of every run, with analysis
    reproducibility/     scripts and procedure to repeat every experiment
    orbslam3/            ORB-SLAM3 with harness checkpoints: patch, build and run scripts
warda/
  README.md            start here: the contribution, all results so far, the trade-offs and the next steps
  plan.md              where the work stands, main findings, and the next steps
  Thesis_Roadmap_and_Main_Finding.pdf   three pages from December 2026: roadmap, main finding, accuracy
  literature-review.md  literature review and novelty check
  baseline/            F3Loc reproduction (done; all 26 paper numbers within 0.1 pt)
    E1_F3Loc_Gibson_Colab.ipynb   full run on Colab, with outputs
    f3loc-e1-logging.patch        our changes to F3Loc's test scripts (per-frame logs, dropped-frame check)
    compare_e1.py                 our numbers vs. the paper, with OK / CHECK / STOP verdicts
    results/                      results table and run details (per-frame CSVs on Drive)
    batchnorm-check/              F3Loc is about 10 points better with one setting fixed (done, confirmed)
    short-walks/                  F3Loc on walks of 100 to 15 frames (done)
    padloc/                       F3Loc with a better matching step, PadLoc: clear gain on short walks (done)
  second-baseline/     second localization method: UnLoc (done; all 10 Table 1 numbers match the paper)
    E2_UnLoc_Gibson_Colab.ipynb   full run on Colab, with outputs
    unloc-e2-logging.patch        our changes to UnLoc's test script (per-walk logs, checks)
    compare_e2.py                 our numbers vs. the paper, with OK / CHECK / STOP verdicts
    results/                      results table and run details
  shrinking/           shrinking the models for the four boards (in progress)
    fit-check/                    do the models fit? memory, then speed (Pi 5 + Jetsons; ESP32-P4 + GAP9)
    floorplan-and-output/         what images are matched against, and what the output is
    board-files/                  F3Loc test files for the boards (done in Colab)
    int8-fix/                     F3Loc in int8: 27 MB, accuracy kept (done)
    int8-fast/                    F3Loc in int8, faster file for the Pi 5: accuracy kept (done)
    photo-size/                   F3Loc with smaller photos: accuracy, memory and time (done on a computer)
    board/                        board kit: memory and latency on the Pi 5 and Jetsons (ready)
    unloc-export/                 UnLoc exported to ONNX fp32/fp16/int8 (int8 almost done, fp16 to test)
meetings/              action items from meetings with Dr. Hassan, with links to the answers
```
