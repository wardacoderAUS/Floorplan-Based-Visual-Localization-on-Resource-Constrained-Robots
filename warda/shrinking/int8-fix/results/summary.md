# F3Loc int8, repaired

Full-precision reference: `recal`. int8 ranges: smallest rounding error, chosen on 64 training images.

## Accuracy

| Model | File | R@1m (%) | Change from full precision (±95%) | R@0.5m (%) | Walks within 1 m |
|---|---|---|---|---|---|
| Full precision, 640×480 | 103.8 MB | 47.8 |  | 41.5 | 35 of 37 |
| **int8 repaired, 640×480** | 26.9 MB | 47.5 | -0.3 ± 1.2 | 41.1 | 35 of 37 |
| int8 first export, 640×480 | 26.6 MB | 5.8 | -42.0 ± 2.3 | 1.8 | 1 of 37 |
| int8 repaired, 320×240 (input too small without retraining) | 26.8 MB | 8.8 | -39.0 ± 2.4 | 3.5 | 6 of 37 |

## What breaks in int8 (640×480, training images)

| Version | Depth error, average (m) | 95% of errors below (m) | Different output values | Smallest output (m) |
|---|---|---|---|---|
| first export (November) | 0.966 | 2.909 | 73 | 0.00 |
| everything in int8, made again | 0.964 | 2.919 | 78 | 0.00 |
| only the attention in int8 | 0.865 | 2.229 | 362 | 0.13 |
| only the depth step in int8 | 0.271 | 0.558 | 97 | 0.10 |
| backbone in int8, head in float, ranges: largest value | 0.137 | 0.437 | 1868 | 0.13 |
| backbone in int8, head in float, ranges: 99.99th percentile | 0.031 | 0.105 | 1939 | 0.13 |
| **backbone in int8, head in float, ranges: smallest rounding error** | 0.028 | 0.093 | 1946 | 0.13 |
| only stem in int8 (smallest rounding error) | 0.020 | 0.067 | 1956 | 0.13 |
| only layer1 in int8 (smallest rounding error) | 0.028 | 0.100 | 1932 | 0.13 |
| only layer2 in int8 (smallest rounding error) | 0.003 | 0.010 | 1958 | 0.13 |
| only layer3 in int8 (smallest rounding error) | 0.004 | 0.012 | 1944 | 0.13 |
| only layer4 in int8 (smallest rounding error) | 0.003 | 0.011 | 1961 | 0.13 |
| only conv in int8 (smallest rounding error) | 0.003 | 0.007 | 1941 | 0.13 |

## Real int8 on Colab's processor against the float computation

- first export (November): 0.042 m on average, 3.573 m at most
- repaired: 0.090 m on average, 0.756 m at most
