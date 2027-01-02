# F3Loc int8 that really runs in int8

Corrected F3Loc, 640×480, no retraining. Ranges: smallest rounding error, chosen on 64 training images. Accuracy of the new file: float computation with int8 rounding. The other two rows are from our earlier runs.

## How often the position is correct (error under 1 m), %

| Version | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos | one photo |
|---|---|---|---|---|---|---|
| Full precision | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 | 47.8 |
| int8, old file | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 | 47.5 |
| **int8, new file** | 94.6 | 85.9 | 63.1 | 45.0 | 40.3 | 47.5 |

## Change of the new file, on the same walks and photos (points, ±95%)

| Against | 100 photos | 50 photos | 35 photos | 20 photos | 15 photos | one photo |
|---|---|---|---|---|---|---|
| Full precision | +0.0 ± 0.0 | +0.0 ± 0.0 | +0.9 ± 1.8 | +0.5 ± 2.2 | +0.4 ± 1.9 | -0.3 ± 1.1 |
| int8, old file | +0.0 ± 0.0 | +2.6 ± 3.5 | +0.0 ± 2.5 | +1.0 ± 2.0 | +0.0 ± 1.8 | +0.0 ± 1.1 |

## Time and memory of the network (Intel(R) Xeon(R) CPU @ 2.00GHz, 2 cores, not the Raspberry Pi 5)

| Version | File | Convolutions in int8 | Time per photo | Memory while running |
|---|---|---|---|---|
| Full precision | 103.8 MB | - | 751 ms | 181 MB |
| int8, old file | 26.9 MB | 34 of 54 | 853 ms | 162 MB |
| **int8, new file** | 26.8 MB | 54 of 54 | 491 ms | 98 MB |

## Versions tried (training images)

| Version | Distance error, average (m) | 95% of errors below (m) |
|---|---|---|
| old int8 file | 0.028 | 0.093 |
| largest value | 0.098 | 0.300 |
| 99.99th percentile | 0.023 | 0.074 |
| smallest rounding error (chosen) | 0.018 | 0.057 |

Real int8 on Intel(R) Xeon(R) CPU @ 2.00GHz against the float computation: 0.0787 m on average, 2.111 m at most.
