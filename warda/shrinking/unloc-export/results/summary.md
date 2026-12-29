# UnLoc exported: results so far (28 Dec 2026)

Run on Colab (T4). The int8 test on 15-photo walks and the whole fp16 test are still missing, because Colab's
GPU time ran out.

## Accuracy: how often the position is correct (less than 1 m from the true one)

| | Walks | Paper | fp32 (1.2 GB) | int8 (315 MB) | int8 minus fp32 (±95%) |
|---|---|---|---|---|---|
| 100-photo walk | 37 | 97.3% | 97.3% | 97.3% | 0.0 |
| 50-photo walk | 78 | 92.3% | 92.3% | 91.0% | −1.3 ± 2.5 |
| 35-photo walk | 111 | 88.3% | 88.3% | 85.6% | −2.7 ± 3.0 |
| 20-photo walk | 200 | 70.5% | 70.5% | 68.0% | −2.5 ± 4.3 |
| 15-photo walk | 268 | 65.3% | 65.3% | not finished | |
| One photo | 3,700 photos | 64.7% | 64.7% | 58.0% | −6.7 |

Walks are without UnLoc's final step, which corrects the last 10 positions together once the walk is over. With that step:

| | 100 | 50 | 35 | 20 | 15 |
|---|---|---|---|---|---|
| Paper | 97.3 | 94.9 | 92.8 | 86.5 | 81.3 |
| fp32 | 97.3 | 94.9 | 92.8 | 86.5 | 81.3 |
| int8 | 97.3 | 94.9 | 90.1 | 85.0 | not finished |

Average error of the predicted wall distances: 0.25 m in fp32, 0.32 m in int8.

UnLoc's one-photo result cannot be compared with F3Loc's 47.8%: they are measured on different photos.

## The int8 ranges

Average distance error on 16 training images, for three ways to choose the ranges:

| Largest value | 99.99th percentile | Smallest rounding error (used) |
|---|---|---|
| 0.98 m | 0.19 m | **0.17 m** |

For F3Loc the best one gives 0.03 m, so UnLoc is more sensitive to int8.

## Memory (ONNX Runtime on Colab's CPU, one photo)

| Network | File | Memory while running, runtime excluded |
|---|---|---|
| UnLoc fp32 | 1225 MB | 1907 MB |
| UnLoc int8 | 315 MB | 944 MB |
| F3Loc fp32 | 104 MB | 262 MB |
| F3Loc int8 | 27 MB | 156 MB |

These are higher than the estimates for the microcontrollers (about 37 MB for int8 F3Loc), because ONNX
Runtime does not try to use as little memory as possible. The boards still have to be measured.

The floorplan table takes 0.7 to 4.1 MB per building (nine test buildings, float32).

## fp16

The first fp16 file gave no valid numbers on the GPU. The check ([notebook](../UnLoc_fp16_Check_Colab.ipynb)) found
no single value above 65,504, the largest number fp16 can hold. But two averages in UnLoc's head each add up
1,200 values, and those sums reach about 83,000 and 12 million. Every other average stays below about 1,100.

So the sums are the likely cause. The export now divides by 64 before averaging, and averages in two shorter
steps. The maths is the same. **Not yet tested on a GPU.**

## 15-photo walks in int8 (29 Dec 2026)

Same 268 walks, compared walk by walk with fp32 (live, i.e. without UnLoc's final step):

| | fp32 | int8 | difference | walks lost / gained |
|---|---|---|---|---|
| Live | 65.3% | 61.2% | **−4.1 ± 3.6** | 18 / 7 |
| With the final step | 81.3% | 80.2% | −1.1 ± 3.4 | 12 / 9 |

±: 95% interval of the walk-by-walk difference. fp16 was not tested in this run: it used an older copy of the
notebook without the fp16 fix, so its outputs were still not valid numbers.
