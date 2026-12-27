# BatchNorm check on F3Loc

F3Loc's evaluation scripts call `.eval()` only on the fusion network, so mono, multi-view and hard
selection run BatchNorm in training mode. This check runs the authors' own scripts with `.eval()`
on every network: same released weights, no training.

## What one setting changes

- **It sets the right reference.** A shrunk model at 42 looks better than the published 36.6, but it
  is a loss against the corrected 47.0.
- **It is free accuracy:** about 10 points from one setting.
- **It may save two networks.** One corrected network does about as well at 1 m as the fusion model,
  which needs three. On a small board that is a big difference.

## Result

**Status: done (Colab T4, 25 Dec 2026). The finding is confirmed.** The control matched the baseline
run (36.6). Full tables: [`results/summary.md`](results/summary.md).

| Mono | As released | Evaluation mode | Fusion, as released |
|---|---|---|---|
| Gibson(f), R@1m | 36.6 | **47.0** (+10.5 ± 2.1) | 47.4 |
| Gibson(g), R@1m | 33.6 | **43.5** (+9.9 ± 1.5) | 44.4 |
| 100-frame walks within 1 m | 33 of 37 | **35 of 37** | 35 of 37 |

- At 1 m, one corrected mono network does about as well as the full fusion model. Fusion stays better
  at 10 cm (14.2 against 9.2 on Gibson(f), 12.2 against 8.6 on Gibson(g)).
- The mono and multi-view networks inside the fusion checkpoint are **not** the separately released
  ones (none of the weights are equal). So fusion and mono differ in training as well as in BatchNorm
  mode, and the comparison is between released models, not a test of the fusion idea alone.

**Probable reason the scripts are like this:** the fusion network has a BatchNorm layer that crashes
in training mode with one sample at a time, so it had to be switched. The other networks do not
crash; they only give different numbers. Switching the fusion network also switches the mono and
multi-view networks inside it, so the released scripts run fusion in evaluation mode and mono in
training mode.

## How to run

Open `F3Loc_BatchNorm_Check_Colab.ipynb` in Colab, choose a **T4 GPU**, then **Run all**. About 3.5
to 4 hours in all; if Colab disconnects, Run all again and finished runs are skipped. Results go
to `MyDrive/Thesis/E1/results/batchnorm_v1/` (`summary.md` first).

## Files

| File | Purpose |
|---|---|
| `F3Loc_BatchNorm_Check_Colab.ipynb` | the whole run |
| `f3loc-batchnorm.patch` | adds the `--bn` switch, on top of `../f3loc-e1-logging.patch` |
| `results/summary.md` | the results |
| `compare_bn.py` | as released against evaluation mode, sample by sample, and whether fusion still helps |
