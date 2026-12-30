# A better matching step for short walks: PadLoc

F3Loc works in two steps: a network turns each photo into wall distances, and a matching step finds where on
the floorplan they fit. Here only the matching step is replaced, with PadLoc. The network stays the same and
nothing is trained.

## What PadLoc is, and what it adds

[PadLoc](https://github.com/mbookhahn/padloc) is a published method by M. Bookhahn and F. Neumann
([paper](https://arxiv.org/abs/2611.05172), WACV 2027). It is not a new version of F3Loc, and it has no network of
its own. It takes wall distances from any source, such as F3Loc, UnLoc or a laser scanner, and finds the position on the floorplan.

| | F3Loc's own matching | PadLoc |
|---|---|---|
| Photos compared with the floorplan | one at a time | 5 joined into one small map of the walls |
| Positions kept in memory | a probability for every position and heading | at most 10 candidates |
| Needs a table of wall distances | yes | no |
| Training | none | none |

## What the authors did, and what we did

| | PadLoc's authors | Us |
|---|---|---|
| The method and the code | created them | used them unchanged |
| F3Loc as released | 49.6% | 46.3% (with our own distances) |
| F3Loc **corrected** | no | **58.6%** |
| F3Loc **in int8** | no, no network in the paper is compressed | **59.3%** |
| UnLoc in full precision | 73.1% | not tested, see below |
| Grid squares on these homes | 1, 5 and 10 cm | 10, **15 and 20 cm** |
| Other sensors and real buildings | laser scanners, depth camera, fisheye camera | no |
| Speed | desktop GPU and laptop; only the matching calculation on a phone | Colab's processor; boards still to come |

Percentages: correct position after a 15-photo walk.

In short: the authors showed that PadLoc works with full-size networks. We showed that it still works when F3Loc
is compressed to int8, and with a coarser grid that needs less memory, which is what small boards need.

## Result

**Status: done (Colab CPU, 30 Dec 2026). PadLoc clearly helps on walks of 35 photos or fewer.**

Correct position after a walk (%), same walks in every row:

| Network + matching | 100 photos | 50 | 35 | 20 | 15 |
|---|---|---|---|---|---|
| Corrected F3Loc + its own matching | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 |
| **Corrected F3Loc + PadLoc** | **94.6** | **88.5** | **86.5** | **66.5** | **58.6** |
| int8 F3Loc + its own matching | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 |
| **int8 F3Loc + PadLoc** | **100.0** | **89.7** | **83.8** | **64.0** | **59.3** |
| *UnLoc + its own matching (12 times larger)* | *97.3* | *92.3* | *88.3* | *70.5* | *65.3* |

- **On 15-photo walks: 58.6% instead of 39.9%** (+18.7 ± 6.6 points). At 50 and 100 photos the difference is
  too small to be certain.
- **int8 still loses nothing measurable,** at any walk length. The 100% at 100 photos is 37 walks instead of 35,
  too few to call it better.
- **A clear difference to UnLoc can no longer be shown.** On 15-photo walks UnLoc was 25 points ahead. Now it is
  6.7 points, which may be chance (± 9.5 when counted by home). At 20 photos or more there is no clear difference either.
- **But UnLoc gains from PadLoc too.** The PadLoc paper reports 73.1% for UnLoc with PadLoc on 15-photo walks. So
  UnLoc's distances are still better, and it is still the right teacher for a small network.

From one photo nothing changes (47.8% corrected, 47.5% int8), because PadLoc needs a walk.

## Why the results look like this

- **Why PadLoc helps on short walks:** one photo shows only a few walls, and many rooms look alike. Five photos
  joined together show a bigger shape, which fits in fewer places. The authors tested this with UnLoc's distances:
  matching each photo alone gave about 11% on 15-photo walks, against 73% for the full method.
- **Why it changes little at 100 photos:** by then F3Loc has seen enough to rule out the wrong places by itself.
- **Why int8 loses nothing:** the rounding changes the wall distances by only about 3 cm on average, much less than a 10 cm square.
- **Why a coarser grid costs accuracy on short walks:** bigger squares hide small details such as doorways and
  corners. A long walk makes up for that with more photos; a 15-photo walk has only 3 groups of 5.

The first reason is supported by the authors' test. The others are our explanation and were not tested separately.

## Why PadLoc is not tested with UnLoc here

In our next version, UnLoc is only the **teacher**: it helps to train the small network and never runs on the robot.
On the robot, PadLoc gets its distances from the small network. F3Loc in int8 gives the same kind of output, so it
is the right stand-in until the small network exists. If a smaller UnLoc is built later for the Pi 5 and Jetson
Nano, it will be tested with PadLoc then.

## What this means for small boards: fewer photos, less computation

The network runs once per photo, so the time to find the position is:

> **number of photos × time per photo**

PadLoc lowers the first number. The small network we will train lowers the second.

F3Loc on the Jetson Nano, at about 0.3 to 0.6 s per photo (estimate, not measured on the board):

| Matching | Photos | Correct walks | Network time until the position is known |
|---|---|---|---|
| F3Loc's own | 50 | 85.9% | about 15 to 30 s |
| **PadLoc** | **35** | **86.5%** | **about 10 to 21 s** |

About the same accuracy with **30% less network computation**. The computation per photo and the network's memory do
not change, and PadLoc's own time on the boards still has to be measured.

## Can it be made small enough for the microcontrollers?

PadLoc lays a grid over the floorplan and checks one position per square. With squares of 20 × 20 cm instead of
10 × 10 cm there are 4 times fewer, so it needs less memory. We ran the same walks again with bigger squares, and
with the floorplan stored in 1 byte per square.

int8 F3Loc, correct position after a walk (%), and memory for matching and filter in the largest test home:

| Matching | 100 photos | 50 | 35 | 20 | 15 | Memory, PadLoc's own search | Memory, simpler search (not built) |
|---|---|---|---|---|---|---|---|
| F3Loc's own | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 | | |
| PadLoc, 10 cm | 100.0 | 89.7 | 83.8 | 64.0 | 59.3 | 14.8 MB | 1.73 MB |
| PadLoc, 15 cm | 97.3 | 89.7 | 83.8 | 59.5 | 53.0 | 6.6 MB | 0.87 MB |
| **PadLoc, 20 cm, 1 byte per square** | **94.6** | **88.5** | **75.7** | **58.0** | **53.7** | **3.8 MB** | **0.55 MB** |

- **The 20 cm grid costs about 6 points on 15-photo walks** (5.6 ± 5.7). It is **still clearly better than F3Loc's
  own matching:** 53.7% instead of 40.3% (+13.4 ± 6.6).
- **Storing the floorplan in 1 byte per square costs nothing** (same results as 4 bytes).
- **15 cm is not clearly better than 20 cm on 15-photo walks,** so 20 cm is the choice for the microcontrollers. The Pi 5 and
  Jetson Nano have enough memory for 10 cm.
- **PadLoc's settings must be scaled with the squares.** Some are counted in squares. Left unchanged at 20 cm, only
  70% of 100-photo walks succeed.

The first memory column is worked out from one search measured on Colab, keeping only one group of 5 photos at a
time. The second is a calculation for a simpler search with smaller numbers, which still has to be written and tested.

## Can the result be trusted?

- **The setup is right:** on the PadLoc authors' own file we get exactly their numbers at all five lengths
  (49.6% at 15 photos).
- **The comparison is fair:** PadLoc uses every photo, while F3Loc's filter starts at the 4th. Starting PadLoc at
  the 4th photo too still gives 57.1% on 15-photo walks.
- **The gain holds in different homes:** the walks come from only nine homes, so we also computed the margins by
  home. The gain is then 18.7 ± 6.9 points ([all margins](results/margins_by_home.md)).
- **int8 is simulated** on the GPU; real int8 still has to be confirmed on the boards.
- **Live estimates only:** no position is corrected afterwards with later photos.
- With our distances from F3Loc *as released*, PadLoc gives 46.3%, not the paper's 49.6%. The two sets of
  distances come from the same network but differ by 3 cm on average; we have not looked for the reason.

## Not known yet

- **Memory and speed on the boards.** On Colab's processor the matching takes about 22 ms per photo with the 10 cm
  grid. Nothing has been measured on a board yet.
- **A real robot.** As in all our tests, the filter is given the true movement between photos.

## How to run

Both notebooks run in Colab on a **CPU**: open one, then **Run all**. They need the wall distances saved by the
[short-walks notebook](../short-walks/).

| Notebook | Question | Time | All rows and error ranges |
|---|---|---|---|
| `PadLoc_F3Loc_Colab.ipynb` (first) | does PadLoc help F3Loc? | about 40 min | [`summary.md`](results/summary.md) |
| `PadLoc_Grid_Colab.ipynb` | does it still work with bigger squares? | about 55 min | [`grid_summary.md`](results/grid_summary.md) |
