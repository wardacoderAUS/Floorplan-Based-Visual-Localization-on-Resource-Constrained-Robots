# PadLoc with F3Loc's wall distances

Correct position after a walk (%): each of the last 10 live estimates is within 1 m. Same walks for every row.

| | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos |
|---|---|---|---|---|---|
| Number of walks | 37 | 78 | 111 | 200 | 268 |
| F3Loc as released, F3Loc's own matching | 89.2 | 70.5 | 55.9 | 34.0 | 28.4 |
| F3Loc as released, **PadLoc's matching** | **94.6** | **78.2** | **72.1** | **55.0** | **46.3** |
| F3Loc corrected, F3Loc's own matching | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 |
| F3Loc corrected, **PadLoc's matching** | **94.6** | **88.5** | **86.5** | **66.5** | **58.6** |
| F3Loc corrected, int8, F3Loc's own matching | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 |
| F3Loc corrected, int8, **PadLoc's matching** | **100.0** | **89.7** | **83.8** | **64.0** | **59.3** |
| F3Loc corrected, PadLoc's matching from the 4th photo | 97.3 | 89.7 | 83.8 | 64.0 | 57.1 |
| Check: PadLoc on the authors' own file | 94.6 | 82.1 | 76.6 | 58.5 | 49.6 |
| *the same, in the PadLoc paper* | *94.6* | *82.1* | *76.6* | *58.5* | *49.6* |

## Differences on the same walks (points, ±95%)

| | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos |
|---|---|---|---|---|---|
| F3Loc as released: PadLoc against F3Loc's matching | +5.4 ± 12.9 | +7.7 ± 11.1 | +16.2 ± 11.0 | +21.0 ± 7.7 | +17.9 ± 6.5 |
| F3Loc corrected: PadLoc against F3Loc's matching | +0.0 ± 10.6 | +2.6 ± 9.4 | +24.3 ± 9.7 | +22.0 ± 8.0 | +18.7 ± 6.6 |
| F3Loc corrected, int8: PadLoc against F3Loc's matching | +5.4 ± 7.3 | +6.4 ± 8.9 | +20.7 ± 9.4 | +20.0 ± 7.8 | +19.0 ± 6.3 |
| Corrected, from the 4th photo: PadLoc against F3Loc's matching | +2.7 ± 9.1 | +3.8 ± 9.0 | +21.6 ± 10.1 | +19.5 ± 7.8 | +17.2 ± 6.6 |
| With PadLoc: int8 against corrected | +5.4 ± 7.3 | +1.3 ± 5.6 | -2.7 ± 4.6 | -2.5 ± 4.5 | +0.7 ± 4.0 |

Correct position from one photo does not change here, because the network is the same: 36.6% released, 47.8% corrected, 47.5% int8 (F3Loc's matching). PadLoc needs a walk.

Time for PadLoc's matching on this computer's CPU: 22 ms per photo on average. This is not a Jetson or microcontroller time.
