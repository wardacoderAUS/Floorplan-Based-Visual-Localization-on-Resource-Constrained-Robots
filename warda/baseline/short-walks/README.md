# F3Loc on short walks

How many frames does F3Loc need before it knows where it is, compared with UnLoc? Walk lengths of
100, 50, 35, 20 and 15 frames, on the same `gibson_t` walks as the UnLoc run.

**Status: ready, not run yet.** Tested on made-up data, where it matched the authors' own script on
every walk.

- **Rows:** mono as released, mono in evaluation mode, corrected mono, fusion, and the repaired int8
  model if it exists, next to the UnLoc paper's F3Loc numbers and our UnLoc run.
- **How:** a frame's depths don't depend on the walk length, so each network runs once per frame.
  F3Loc's own matching and filter then run for every length.
- **Check:** at 100 frames every walk must succeed or fail as in the baseline run, or it stops.

Open `F3Loc_Short_Walks_Colab.ipynb` in Colab, choose a **T4 GPU**, then **Run all**. About 1 to 2
hours (estimate); it carries on after a disconnect. Results:
`MyDrive/Thesis/E1/results/short_walks_v1/summary.md`.
