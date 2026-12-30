# PadLoc on a coarser floorplan grid

Correct position after a walk (%): each of the last 10 live estimates is within 1 m. Same walks for every row.

## F3Loc corrected

| Matching | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos |
|---|---|---|---|---|---|
| F3Loc's own matching | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 |
| PadLoc, 10 cm, authors' settings | 94.6 | 88.5 | 86.5 | 66.5 | 58.6 |
| PadLoc, 15 cm, scaled | 97.3 | 93.6 | 82.9 | 60.5 | 55.6 |
| PadLoc, 20 cm, scaled | 100.0 | 84.6 | 76.6 | 57.5 | 51.9 |
| PadLoc, 20 cm, authors' settings | 73.0 | 79.5 | 73.0 | 60.0 | 52.6 |
| PadLoc, 20 cm, scaled, floorplan in 1 byte per square | 100.0 | 83.3 | 76.6 | 57.5 | 52.2 |

Change from the 10 cm grid, on the same walks (points, ±95%)

| Grid | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos |
|---|---|---|---|---|---|
| 15 cm, scaled | +2.7 ± 9.1 | +5.1 ± 6.0 | -3.6 ± 7.5 | -6.0 ± 5.8 | -3.0 ± 5.6 |
| 20 cm, scaled | +5.4 ± 7.3 | -3.8 ± 7.5 | -9.9 ± 7.5 | -9.0 ± 6.4 | -6.7 ± 5.8 |
| 20 cm, authors' settings | -21.6 ± 17.0 | -9.0 ± 8.1 | -13.5 ± 7.7 | -6.5 ± 5.9 | -6.0 ± 5.5 |
| 20 cm, scaled, floorplan in 1 byte per square | +5.4 ± 7.3 | -5.1 ± 7.9 | -9.9 ± 7.5 | -9.0 ± 6.4 | -6.3 ± 5.8 |

## F3Loc corrected, int8

| Matching | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos |
|---|---|---|---|---|---|
| F3Loc's own matching | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 |
| PadLoc, 10 cm, authors' settings | 100.0 | 89.7 | 83.8 | 64.0 | 59.3 |
| PadLoc, 15 cm, scaled | 97.3 | 89.7 | 83.8 | 59.5 | 53.0 |
| PadLoc, 20 cm, scaled | 94.6 | 88.5 | 75.7 | 58.0 | 53.7 |
| PadLoc, 20 cm, authors' settings | 70.3 | 79.5 | 75.7 | 60.5 | 52.6 |
| PadLoc, 20 cm, scaled, floorplan in 1 byte per square | 94.6 | 88.5 | 75.7 | 58.0 | 53.7 |

Change from the 10 cm grid, on the same walks (points, ±95%)

| Grid | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos |
|---|---|---|---|---|---|
| 15 cm, scaled | -2.7 ± 5.2 | +0.0 ± 6.2 | +0.0 ± 7.9 | -4.5 ± 6.5 | -6.3 ± 5.2 |
| 20 cm, scaled | -5.4 ± 7.3 | -1.3 ± 5.6 | -8.1 ± 8.7 | -6.0 ± 6.3 | -5.6 ± 5.7 |
| 20 cm, authors' settings | -29.7 ± 14.7 | -10.3 ± 7.6 | -8.1 ± 7.5 | -3.5 ± 5.4 | -6.7 ± 5.1 |
| 20 cm, scaled, floorplan in 1 byte per square | -5.4 ± 7.3 | -1.3 ± 5.6 | -8.1 ± 8.7 | -6.0 ± 6.3 | -5.6 ± 5.7 |

## Memory for matching and filter

| Grid | PadLoc's own search, smallest to largest home (measured here) | Simpler search with small numbers (calculated, not built) |
|---|---|---|
| 10 cm | 8.6 to 14.8 MB | 0.89 to 1.73 MB |
| 15 cm | 3.7 to 6.6 MB | 0.49 to 0.87 MB |
| 20 cm | 2.2 to 3.8 MB | 0.33 to 0.55 MB |

The GAP9 has 1.5 MB of fast memory and the ESP32-P4 0.77 MB, which the network and the program code also need.
