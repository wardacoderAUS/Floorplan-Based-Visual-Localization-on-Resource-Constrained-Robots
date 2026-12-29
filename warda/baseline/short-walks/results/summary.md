# F3Loc on short walks

Share of walks (%) whose last 10 position estimates are all within 1 m of the truth. Same walks for every row.

| | 100 frames | 50 frames | 35 frames | 20 frames | 15 frames |
|---|---|---|---|---|---|
| Number of walks | 37 | 78 | 111 | 200 | 268 |
| F3Loc mono, as released | 89.2 | 70.5 | 55.9 | 34.0 | 28.4 |
| *the same, in the UnLoc paper* | *89.2* | *70.5* | *55.9* | *34.0* | *28.4* |
| F3Loc mono, evaluation mode | 94.6 | 84.6 | 63.1 | 45.5 | 39.2 |
| F3Loc mono, corrected | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 |
| F3Loc fusion, as released | 94.6 | 84.6 | 69.4 | 46.0 | 41.8 |
| *the same, in the UnLoc paper* | *94.6* | *94.6* | *69.4* | *46.0* | *41.8* |
| F3Loc mono, int8 repaired | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 |
| UnLoc, live (no post-processing) | 97.3 | 92.3 | 88.3 | 70.5 | 65.3 |
| UnLoc, with post-processing | 97.3 | 94.9 | 92.8 | 86.5 | 81.3 |

UnLoc's post-processing corrects the last 10 positions together once the walk is over, so the earlier ones get help from photos taken later. The fair comparison with F3Loc is the live row.

## Differences on the same walks (points, ±95%)

| | 100 frames | 50 frames | 35 frames | 20 frames | 15 frames |
|---|---|---|---|---|---|
| Corrected mono against mono as released | +5.4 ± 7.3 | +15.4 ± 8.0 | +6.3 ± 6.7 | +10.5 ± 5.4 | +11.6 ± 5.2 |
| Fusion against corrected mono | +0.0 ± 0.0 | -1.3 ± 5.6 | +7.2 ± 5.4 | +1.5 ± 4.5 | +1.9 ± 4.2 |
| int8 against corrected mono | +0.0 ± 0.0 | -2.6 ± 3.5 | +0.9 ± 1.8 | -0.5 ± 1.7 | +0.4 ± 2.4 |
| UnLoc (live) against corrected mono | +2.7 ± 5.2 | +6.4 ± 6.5 | +26.1 ± 8.2 | +26.0 ± 6.8 | +25.4 ± 5.8 |

The 94.6 printed in the UnLoc paper for fusion at 50 frames is probably a typo for 84.6: 94.6% of 78 walks is not a whole
number of walks (73 is 93.6%, 74 is 94.9%), while 66 of 78 is exactly 84.6%.
