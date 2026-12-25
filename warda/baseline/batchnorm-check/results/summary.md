# BatchNorm check: F3Loc as released against evaluation mode

## In short

- **Control:** mono as released gives R@1m 36.6 now and 36.6 in the baseline run (6 of 2007 predictions moved by more than 5 cm): **OK**.
- **Mono on gibson_f:** 36.6 → 47.0 (+10.5 ± 2.1 points). Evaluation mode: **better**.
- **Mono on gibson_g:** 33.6 → 43.5 (+9.9 ± 1.5 points). Evaluation mode: **better**.
- **Fusion against corrected mono on gibson_f:** 47.4 against 47.0 (+0.3 ± 2.0 points). Fusion: **no clear difference**.
- **Fusion against corrected mono on gibson_g:** 44.4 against 43.5 (+0.9 ± 1.4 points). Fusion: **no clear difference**.

## Single images (R@1m, %)

| Test set | Network | Samples | As released | Evaluation mode | Change (±95%) | Gained / lost | Scenes better / worse |
|---|---|---|---|---|---|---|---|
| gibson_f | mono | 2007 | 36.6 | 47.0 | +10.5 ± 2.1 | 351 / 141 | 9 / 0 |
| gibson_f | multi-view | 2007 | 45.2 | 47.2 | +2.0 ± 1.6 | 159 / 119 | 7 / 2 |
| gibson_f | hard selection | 2007 | 45.2 | 47.1 | +1.9 ± 1.6 | 159 / 121 | 7 / 2 |
| gibson_g | mono | 4014 | 33.6 | 43.5 | +9.9 ± 1.5 | 702 / 303 | 9 / 0 |
| gibson_g | multi-view | 4014 | 30.9 | 33.4 | +2.4 ± 1.1 | 323 / 225 | 9 / 0 |
| gibson_g | hard selection | 4014 | 39.6 | 44.6 | +5.0 ± 1.3 | 471 / 271 | 9 / 0 |

## Single images, every metric (%)

| Test set | Network | Mode | R@0.1m | R@0.5m | R@1m | R@1m30° |
|---|---|---|---|---|---|---|
| gibson_f | mono | as released | 4.7 | 28.6 | 36.6 | 35.0 |
| gibson_f | mono | evaluation | 9.2 | 41.3 | 47.0 | 45.5 |
| gibson_f | multi-view | as released | 13.3 | 40.8 | 45.2 | 43.7 |
| gibson_f | multi-view | evaluation | 14.5 | 42.5 | 47.2 | 45.4 |
| gibson_f | hard selection | as released | 13.3 | 40.8 | 45.2 | 43.7 |
| gibson_f | hard selection | evaluation | 14.5 | 42.4 | 47.1 | 45.4 |
| gibson_f | fusion | evaluation (as released) | 14.2 | 42.1 | 47.4 | 45.6 |
| gibson_g | mono | as released | 4.3 | 26.6 | 33.6 | 32.2 |
| gibson_g | mono | evaluation | 8.6 | 37.5 | 43.5 | 42.0 |
| gibson_g | multi-view | as released | 9.3 | 27.0 | 30.9 | 29.2 |
| gibson_g | multi-view | evaluation | 9.9 | 28.6 | 33.4 | 30.9 |
| gibson_g | hard selection | as released | 10.5 | 34.2 | 39.6 | 38.0 |
| gibson_g | hard selection | evaluation | 12.5 | 39.3 | 44.6 | 42.8 |
| gibson_g | fusion | evaluation (as released) | 12.2 | 39.3 | 44.4 | 43.1 |

## Does fusion still help? (R@1m, %, every network in evaluation mode)

| Test set | Compared with fusion | That network | Fusion | Fusion's advantage (±95%) |
|---|---|---|---|---|
| gibson_f | mono | 47.0 | 47.4 | +0.3 ± 2.0 |
| gibson_f | multi-view | 47.2 | 47.4 | +0.2 ± 1.9 |
| gibson_f | hard selection | 47.1 | 47.4 | +0.3 ± 1.9 |
| gibson_g | mono | 43.5 | 44.4 | +0.9 ± 1.4 |
| gibson_g | multi-view | 33.4 | 44.4 | +11.1 ± 1.5 |
| gibson_g | hard selection | 44.6 | 44.4 | -0.1 ± 1.3 |

## 100-frame walks with the filter (gibson_t)

| Network | Mode | Walks that succeed (within 1 m) | SR@1m (%) | Mean RMSE, all walks (m) |
|---|---|---|---|---|
| mono | as released | 33 of 37 | 89.2 | 0.88 |
| mono | evaluation | 35 of 37 | 94.6 | 0.54 |
| multi-view | as released | 30 of 37 | 81.1 | 1.24 |
| multi-view | evaluation | 33 of 37 | 89.2 | 0.80 |
| hard selection | as released | 35 of 37 | 94.6 | 0.52 |
| hard selection | evaluation | 35 of 37 | 94.6 | 0.50 |
| fusion | evaluation (as released) | 35 of 37 | 94.6 | 0.51 |

Only 37 walks: one walk is 2.7 points, so differences of a few walks can be chance.

## Checkpoints

- mono.ckpt against the copy inside comp.ckpt: 0 of 174 weights identical, 0 of 108 stored BatchNorm averages identical
- mv.ckpt against the copy inside comp.ckpt: 0 of 86 weights identical, 0 of 44 stored BatchNorm averages identical
