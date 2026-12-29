# F3Loc on short walks

How many frames does F3Loc need before it knows where it is, compared with UnLoc? Walk lengths of
100, 50, 35, 20 and 15 frames, on the same `gibson_t` walks as the UnLoc run.

## Why test shorter walks?

- **It is closer to real use.** A robot that needs 100 images before it knows where it is is not very
  useful.
- **It is where UnLoc is strongest:** 81% at 15 frames (65% without its post-processing) against 28% for F3Loc mono in the
  UnLoc paper.
  But that F3Loc is the uncorrected one. This run shows the real gap, and so whether the small F3Loc
  is good enough or the much bigger UnLoc is needed.
- **It is a stronger test of int8:** 268 walks of 15 frames instead of 37 of 100, so small losses show.

## What we do

- **Rows:** mono as released, mono in evaluation mode, corrected mono, fusion, and the repaired int8
  model if it exists, next to the UnLoc paper's F3Loc numbers and our UnLoc run.
- **How:** a frame's depths don't depend on the walk length, so each network runs once per frame.
  F3Loc's own matching and filter then run for every length.
- **Check:** at 100 frames every walk must succeed or fail as in the baseline run, or it stops.

## Result

**Status: done (Colab T4, 26 Dec 2026).** At 100 frames every walk matches the baseline run. All rows and
error ranges: [`results/summary.md`](results/summary.md).

| Walks within 1 m (%) | 100 frames | 50 | 35 | 20 | 15 |
|---|---|---|---|---|---|
| F3Loc mono, as released | 89.2 | 70.5 | 55.9 | 34.0 | 28.4 |
| **F3Loc mono, corrected** | **94.6** | **85.9** | **62.2** | **44.5** | **39.9** |
| F3Loc mono, corrected, int8 | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 |
| F3Loc fusion | 94.6 | 84.6 | 69.4 | 46.0 | 41.8 |
| UnLoc, live | 97.3 | 92.3 | 88.3 | 70.5 | 65.3 |

- **int8 loses nothing measurable** at any length.
- **From 50 frames on, no clear difference between corrected F3Loc and UnLoc** (but only 78 and 37 walks).
- **At 35 frames and fewer, UnLoc is about 25 points better.** The correction closes about a third of the
  gap at 15 frames (from 37 to 25 points), not all of it.
- **Fusion is clearly better than one corrected network only at 35 frames.**
- "Live" is UnLoc without post-processing. The post-processing corrects the last 10
  positions together once the walk is over, so the earlier ones get help from photos taken later.
- The UnLoc paper prints 94.6 for fusion at 50 frames; our run gives 84.6. The printed value is probably a
  typo, because 94.6% of 78 walks is not a whole number of walks.

## How to run

Open `F3Loc_Short_Walks_Colab.ipynb` in Colab, choose a **T4 GPU**, then **Run all**. About 1 to 2
hours (estimate); it carries on after a disconnect. Results:
`MyDrive/Thesis/E1/results/short_walks_v1/summary.md`.
