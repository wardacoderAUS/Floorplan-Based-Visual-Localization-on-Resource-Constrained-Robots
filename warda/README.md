# Finding a robot's position from its camera and a floorplan, on small boards

GPS does not work well indoors, but most buildings have a floorplan. A robot can compare what its camera sees with
the floorplan and work out where it is. This is called **floorplan localization**.

**The problem:** the methods that do this well use large neural networks and are tested on powerful desktop hardware.
Small robots carry small boards, with far less memory and computing power.

**The question:** how small and fast can we make such a method while keeping its accuracy, and what limits it on
each board: memory, computation or accuracy?

> ### The contribution
>
> **Until now, a robot that finds its position on a floorplan has needed either a powerful computer or extra distance sensors.
> This work aims to do it with one ordinary camera on a small board, by designing the best trade-off between accuracy, memory and
> latency for each board.**

| | Powerful computer | Small board |
|---|---|---|
| **Extra distance sensors or a depth camera** | done before | done before |
| **One ordinary camera** | done before | **this work** |

**The trade-off design:** every choice below changes accuracy, memory or latency, so the best combination is different for each board (details in [part 7](#7-our-design-constraints-accuracy-memory-and-latency)).

| Design choice | What is gained | What it can cost |
|---|---|---|
| **Smaller network** | less memory, lower latency | accuracy |
| **int8 instead of full precision** | 4 times smaller file, lower latency if the board supports it | accuracy, if the wrong parts are converted |
| **Smaller photos** | less computation and memory | accuracy, unless the network is trained for it |
| **PadLoc, with 10 cm or 20 cm squares** | accuracy on short walks | memory with 10 cm, some accuracy with 20 cm |
| **Number of photos** | accuracy | time until the position is known |

**The boards:**

| Single-board computers | Microcontrollers |
|---|---|
| Raspberry Pi 5 (8 GB) | ESP32-P4 (0.77 MB of fast memory) |
| Jetson Nano (4 GB, to confirm) | GAP9 (1.5 MB of fast memory) |

<details>
<summary><b>Is this new? Our novelty check</b> (click to open)</summary>

<br>

**So far, yes.** We found no published work that predicts wall distances from a single camera image, matches them with an
unmodified floorplan, *and* measures what it costs to fit this on small boards. The closest works do only part of it.
For example, floorplan localization already runs on a GAP9, but distance sensors measure the walls. It also runs on a Jetson Orin Nano,
but with a stereo depth camera. Neither predicts the wall distances from one image.

| Round | Date | What was checked |
|---|---|---|
| 5 | 1&nbsp;Jan&nbsp;2027 | own check by hand, for floorplan localization on Jetson, Raspberry Pi 5, ESP32 and GAP9, and papers that cite F3Loc and UnLoc: 38 papers |
| 4 | 29&nbsp;Dec&nbsp;2026 | wider search, with older robotics papers |
| 3 | 29&nbsp;Dec&nbsp;2026 | newer papers, mostly on GAP9 and small depth networks |
| 2 | 25&nbsp;Dec&nbsp;2026 | first full search, papers from 2015 to 2026 |
| 1 | 29&nbsp;Oct&nbsp;2026 | our topic against the four papers in the thesis plan |

All papers, what they found, how we differ, and how strong each contribution is: **[literature review](literature-review.md)**

</details>

## 1. We reproduced two published methods

We ran **F3Loc** (CVPR 2024) and **UnLoc** (ICLR 2026) with their authors' code and trained networks. If we could not
get their numbers, we could not trust any later result.

A *walk* is a series of photos taken while the robot moves. It counts as correct when the last 10 estimated positions
are all less than 1 m from the true ones.

**F3Loc: correct positions (%)**

| | 100-photo walk | 50 | 35 | 20 | 15 | One photo |
|---|---|---|---|---|---|---|
| Published | 89.2 | 70.5 | 55.9 | 34.0 | 28.4 | 36.6 |
| **Our run** | **89.2** | **70.5** | **55.9** | **34.0** | **28.4** | **36.6** |

**UnLoc: correct positions (%)**

| | 100-photo walk | 50 | 35 | 20 | 15 |
|---|---|---|---|---|---|
| Published | 97.3 | 94.9 | 92.8 | 86.5 | 81.3 |
| **Our run** | **97.3** | **94.9** | **92.8** | **86.5** | **81.3** |
| Published, without the final step | 97.3 | 92.3 | 88.3 | 70.5 | 65.3 |
| **Our run, without the final step** | **97.3** | **92.3** | **88.3** | **70.5** | **65.3** |

**Both match.** UnLoc's *final step* corrects the last 10 positions together once the walk is over, using later photos.
F3Loc has no such step, so we compare the two without it.

<sub>F3Loc's published numbers for one photo and 100-photo walks are from its own paper; those for shorter walks are from
the UnLoc paper. More: [F3Loc run](baseline/), [UnLoc run](second-baseline/).</sub>

### How the two methods work

Both turn a photo into distances to the walls, and then look for the place on the floorplan where these distances fit.
The main difference is the size of the network (blue).

![The F3Loc and UnLoc pipelines](figures/pipelines-f3loc-unloc.png)

### F3Loc against UnLoc

| | F3Loc | UnLoc | |
|---|---|---|---|
| **Accuracy,** 100-photo walks | 89.2% | **97.3%** | UnLoc +8 points |
| **Accuracy,** 50-photo walks | 70.5% | **92.3%** | UnLoc +22 points |
| **Accuracy,** 15-photo walks | 28.4% | **65.3%** | UnLoc +37 points |
| **File size** | **104 MB** | 1225 MB | UnLoc 12 times bigger |
| **Memory while running** (estimate) | **~148 MB** | ~1.7 GB | UnLoc about 12 times more |
| **Computation per photo** | **41 billion operations** | 712 billion operations | UnLoc 17 times more |

**The trade-off:** UnLoc is clearly more accurate, above all when the robot takes few photos. It pays for that with
12 times more memory and 17 times more computation, which is exactly what small boards do not have.

<sub>F3Loc as its authors released it. The real gap is smaller, see [part 3](#3-one-test-setting-was-hiding-f3locs-real-accuracy).</sub>

## 2. Do they fit on our boards?

In the meeting of 24 November 2026 we were advised to check this **before** making anything smaller: first memory, then
computation ([meeting notes](../meetings/2026-11-24_action_items.md)). If a method already fits a board and is fast enough,
there is no need to shrink it for that board.

> **These are estimates made on paper.** Nothing has been run on the real boards yet.

| Board | Memory | F3Loc fits? | UnLoc fits? | F3Loc, time per photo | UnLoc, time per photo | What limits it |
|---|---|---|---|---|---|---|
| **Raspberry Pi 5** | 8 GB | ✅ yes | ✅ yes | ~0.2 s (int8) | ~4–15 s (int8) | computation |
| **Jetson Nano** | 4 GB | ✅ yes | ✅ yes, but tight | ~0.3–0.6 s (fp16) | ~6–10 s (fp16) | computation |
| **ESP32-P4** | 0.77 MB (fast) | ❌ no, 48 times too big | ❌ no, ~500 times too big | – | – | **memory** |
| **GAP9** | 1.5 MB (fast) | ❌ no, 25 times too big | ❌ no, ~300 times too big | – | – | **memory** |

*fp32, fp16 and int8* mean that each number in the network is stored in 4, 2 or 1 bytes. The table uses the smallest
format that helps on each board, so the microcontrollers fail even with int8.

- **Pi 5 and Jetson Nano:** both methods fit, but they are slow. Common limits are 0.1 s or 0.033 s per photo.
- **ESP32-P4 and GAP9:** neither method fits. This is where shrinking is needed most.

<details>
<summary><b>How we estimated this</b> (click to open)</summary>

<br>

**Memory = the network's stored numbers + the results that its layers pass on to each other**

| | Stored numbers | Results between layers | Total |
|---|---|---|---|
| F3Loc, fp32 | 25.9 million × 4 bytes = 104 MB | ~44 MB | ~148 MB |
| F3Loc, int8 | 25.9 million × 1 byte = 26 MB | ~11 MB | **~37 MB** |
| UnLoc, int8 | 305.6 million × 1 byte = 306 MB | ~120 MB | **~0.4 GB** |

Then we divide by the board's fast memory. F3Loc on the GAP9: 37 MB ÷ 1.5 MB = about 25 times too big.

**Time per photo = operations per photo ÷ operations per second on the board**

The speeds come from published measurements of similar networks on each board.

| Board | Speed used, for F3Loc | F3Loc: 41 billion operations |
|---|---|---|
| Raspberry Pi 5 (int8) | ~199 billion per second | ~0.2 s |
| Jetson Nano (fp16) | ~70 to 148 billion per second | ~0.3–0.6 s |
| GAP9 (int8) | ~8 billion per second | ~5 s, if it fitted |
| ESP32-P4 (int8) | ~2.5 billion per second | ~16 s, if it fitted |

Sources and full tables: [Pi 5 and Jetson](shrinking/fit-check/pi5-jetson/),
[ESP32-P4 and GAP9](shrinking/fit-check/microcontrollers/)

</details>

**Still to do:** measure memory and time on the four real boards.

## 3. One test setting was hiding F3Loc's real accuracy

While preparing F3Loc for the boards, our converted copy came out *more* accurate than the original. A copy should not
beat its original, so we looked for the cause. It was one setting in the authors' test scripts.

**The setting:** some layers of the network (*batch normalization*) rescale their values using an average. The setting
decides which average is used during testing.

| | F3Loc's authors | **Our choice** |
|---|---|---|
| Mode during testing | training mode | **evaluation mode** |
| The average comes from | only the one photo being tested | **the many photos seen during training** |
| In the code | `.eval()` is not called for this network | **`.eval()` is called** |

Evaluation mode is the usual choice for testing a network. F3Loc's paper does not say which mode was used.

**Correct positions (%), same trained network, nothing retrained**

| | 100-photo walk | 50 | 35 | 20 | 15 | One photo |
|---|---|---|---|---|---|---|
| F3Loc, published | 89.2 | 70.5 | 55.9 | 34.0 | 28.4 | 36.6 |
| **F3Loc, our setting** | **94.6** | **84.6** | **63.1** | **45.5** | **39.2** | **47.0** |
| Difference (points) | +5.4 | +14.1 | +7.2 | +11.5 | +10.8 | +10.5 |
| *UnLoc, for comparison* | *97.3* | *92.3* | *88.3* | *70.5* | *65.3* | |

- **F3Loc is better than its paper shows,** by about 10 points from one photo. A second test set gives the same picture:
  33.6% becomes 43.5%.
- **UnLoc is still better on short walks, but the gap is smaller:** 26 points instead of 37 on 15-photo walks.
- **This changes what we compare with.** A smaller network that reaches 42% from one photo looks better than the published
  36.6%, but it is really a loss against 47.0%.

<details>
<summary><b>More about this setting</b> (click to open)</summary>

<br>

**A simple picture:** training mode is like grading on a curve with only one student in the class. You can no longer tell
whether the result is unusual. We think this is why accuracy drops, but we have not proven it.

**Why the scripts may be like this:** the authors call `.eval()` only for their *fusion* model, which combines several
networks. That model crashes without it. The single-photo network does not crash, it only gives different numbers, so
this is easy to miss.

**How sure we are:** on the 2,007 single photos the gain is 10.5 ± 2.1 points. On 100-photo walks it is 2 more correct walks
out of 37, too few to be certain.

**The version we use from here on:** we also recomputed the stored averages from 256 training photos. We call it
**corrected F3Loc**, and it is our reference when we make the network smaller. It gives almost the same results: 47.8% from one photo, and 94.6, 85.9, 62.2,
44.5 and 39.9% on walks of 100, 50, 35, 20 and 15 photos.

Full test: [baseline/batchnorm-check](baseline/batchnorm-check/), walks: [baseline/short-walks](baseline/short-walks/)

</details>

## 4. Making the networks smaller with int8

Part 2 showed that neither method fits the microcontrollers. The first thing to try, without training anything, is
**int8**: store each number of the network in 1 byte instead of 4. The network gets about 4 times smaller, but its
numbers become less exact, like measuring with a ruler that has only about 250 marks.

### F3Loc: the first try failed, then we fixed it

| | From one photo | 100-photo walks |
|---|---|---|
| F3Loc in full precision | 47.8% | 35 of 37 correct |
| First int8 version ❌ | **5.8%** | 1 of 37 |
| Repaired int8 version ✅ | **47.5%** | 35 of 37 |

**What went wrong:** we had put the *whole* network in int8. The predicted wall distances were then about 1 m off on average.

**How we found the cause:** we put one part at a time in int8 and measured the error in the wall distances.

| Part stored in int8 | Average error |
|---|---|
| Everything (first version) | 0.96 m |
| Only the attention | **0.87 m** |
| Only the choice of the distance | **0.27 m** |
| Everything except these two parts (repaired) | **0.03 m** |

**The fix:** the image network (ResNet-50) is stored in int8, and the two small parts at the end stay in full precision.

![F3Loc and UnLoc in int8](figures/pipelines-int8.png)

**Why not int8 everywhere?** The last two parts need finer numbers, as the table shows. They are also tiny: keeping them in full
precision adds only about 0.3 MB to a 27 MB file, so there is almost nothing to gain from shrinking them.

### UnLoc: the same method

UnLoc is much bigger, but it is also much more accurate on short walks. So we checked whether int8 can make it
practical without losing that advantage. We used what we learned from F3Loc and kept its small last parts in full precision from the start.

### Results: does int8 cost accuracy?

Correct positions (%). ± is the 95% range: a change smaller than it may be chance.

| | File | 100-photo walk | 50 | 35 | 20 | 15 | One photo |
|---|---|---|---|---|---|---|---|
| F3Loc, full precision | 104 MB | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 | 47.8 |
| **F3Loc, int8** | **27 MB** | **94.6** | **85.9** | **63.1** | **45.0** | **40.3** | **47.5** |
| *Change* | *4 times smaller* | *0* | *0* | *+0.9 ± 1.8* | *+0.5 ± 2.2* | *+0.4 ± 1.9* | *−0.3 ± 1.1* |
| F3Loc, int8, older file | 27 MB | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 | 47.5 |
| UnLoc, full precision | 1225 MB | 97.3 | 92.3 | 88.3 | 70.5 | 65.3 | 64.7 |
| **UnLoc, int8** | **315 MB** | **97.3** | **91.0** | **85.6** | **68.0** | **61.2** | **58.0** |
| *Change* | *4 times smaller* | *0* | *−1.3 ± 2.5* | *−2.7 ± 3.0* | *−2.5 ± 4.3* | ***−4.1 ± 3.6*** | ***−6.7*** |

- **F3Loc loses nothing we can measure,** at any walk length.
- **UnLoc loses more as the walks get shorter.** On 15-photo walks and from one photo the loss is clear. Short walks are
  exactly where UnLoc was better.
- **UnLoc in int8 is still 12 times bigger than F3Loc in int8,** and even 3 times bigger than F3Loc in full precision.

<sub>We made two int8 files of F3Loc. The newer one is also faster ([part 6](#the-same-test-in-int8)). The PadLoc tests in part 5 used the older one. At 50
photos they differ by only 2 of 78 walks. F3Loc here is the corrected version from part 3. One-photo results of the two methods cannot be compared with each
other, because they use different photos. UnLoc is shown without its final step.</sub>

### Do they fit now?

| Memory while running (estimate) | Full precision | int8 | ESP32-P4 (0.77 MB) | GAP9 (1.5 MB) |
|---|---|---|---|---|
| F3Loc | ~148 MB | **~37 MB** | ❌ 48 times too big | ❌ 25 times too big |
| UnLoc | ~1.7 GB | **~0.4 GB** | ❌ ~500 times too big | ❌ ~300 times too big |

**int8 works, but it is not enough for the microcontrollers.** It makes a network at most 4 times smaller, and they need
at least 25 times. So they need a new, much smaller network, which has to be trained.

> **The int8 accuracy is simulated:** the numbers are rounded to int8, but computed on a graphics card. It still has to be
> confirmed on the real boards. Memory and time in int8 were measured on a computer: see [part 6](#the-same-test-in-int8).

<details>
<summary><b>Other ways we tried to shrink them</b> (click to open)</summary>

<br>

| What we tried | Result |
|---|---|
| **F3Loc in fp16** (2 bytes per number) | 52 MB, no measurable loss: 47.7% from one photo, 35 of 37 walks. The Jetson Nano needs this format, because its graphics unit has no int8 hardware |
| **UnLoc in fp16** | not working yet. Most likely, two sums inside it are too big for fp16. We have a fix that still has to be tested |
| **F3Loc with smaller photos,** not retrained | fails, see [part 6](#6-smaller-photos-they-fail-without-training) |

Details: [F3Loc int8](shrinking/int8-fix/), [UnLoc int8 and fp16](shrinking/unloc-export/)

</details>

## 5. PadLoc: better accuracy on short walks, without training

Part 3 showed that F3Loc is weak on short walks: only about 40% of 15-photo walks are correct. While widening our novelty check on 29 December, we
found **[PadLoc](https://github.com/mbookhahn/padloc)** (WACV 2027), a published method made for exactly this step.

**PadLoc is not a network.** It replaces only the last part, the matching and the filter. It works with the wall distances
of any network, so nothing has to be trained.

![F3Loc in int8 before and with PadLoc](figures/pipelines-padloc.png)

| | F3Loc's own matching | PadLoc |
|---|---|---|
| What it compares with the floorplan | one photo at a time | **5 photos joined** into one small map of the walls |
| What it keeps in memory | a table and a probability for every position | the floorplan and at most 10 candidate positions |

One photo shows only a few walls, and many rooms look alike. Five photos together show a bigger shape, which fits in fewer places.

### What its authors tested, and what we tested

| | PadLoc's authors | Us |
|---|---|---|
| F3Loc as released, full precision | ✅ | ✅ repeated, same numbers from their file |
| **Corrected F3Loc** (part 3) | – | ✅ |
| **F3Loc in int8** (part 4) | – | ✅ |
| **20 cm squares** to save memory | – (10 cm and finer on these homes) | ✅ |
| UnLoc, full precision | ✅ | not needed: UnLoc is planned only as a teacher |

### Results with and without PadLoc

Correct positions after a walk (%). PadLoc divides the floorplan into squares of 10 × 10 cm or 20 × 20 cm.

| Network | Matching | 100-photo walk | 50 | 35 | 20 | 15 |
|---|---|---|---|---|---|---|
| **Authors' results:** F3Loc as released | own | 89.2 | 70.5 | 55.9 | 34.0 | 28.4 |
| | PadLoc, 10 cm | 94.6 | 82.1 | 76.6 | 58.5 | 49.6 |
| **Ours:** corrected F3Loc, full precision | own | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 |
| | **PadLoc, 10 cm** | **94.6** | **88.5** | **86.5** | **66.5** | **58.6** |
| | PadLoc, 20 cm | 100 | 83.3 | 76.6 | 57.5 | 52.2 |
| **Ours:** corrected F3Loc, int8 (older file) | own | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 |
| | **PadLoc, 10 cm** | **100** | **89.7** | **83.8** | **64.0** | **59.3** |
| | PadLoc, 20 cm | 94.6 | 88.5 | 75.7 | 58.0 | 53.7 |

- **Clearly better on walks of 35 photos or fewer.** On 15-photo walks int8 F3Loc gains 19.0 ± 6.3 points with 10 cm squares,
  and 13.4 ± 6.6 with 20 cm.
- **On 50 and 100 photos** the differences are too small to be certain.
- **int8 still costs nothing we can measure,** also with PadLoc.
- **From one photo nothing changes** (47.8%, int8 47.5%), because PadLoc needs a walk.

### Does PadLoc need more memory and computation?

**Memory,** in our largest test home (estimates):

| F3Loc in int8 with | Network | Matching and filter | Together |
|---|---|---|---|
| its own matching | ~37 MB | ~8 MB | ~45 MB |
| PadLoc, 10 cm | ~37 MB | ~15 MB | ~52 MB |
| **PadLoc, 20 cm** | ~37 MB | **~4 MB** | **~41 MB** |

**Time of the matching step per photo,** both on the same processor, in made-up homes of the size of our test homes:

| | Smallest home | Largest home |
|---|---|---|
| F3Loc's own matching | 6 ms | 61 ms |
| PadLoc, 10 cm | 6 ms | 9 ms |
| PadLoc, 20 cm | 4 ms | 4 ms |

- **Memory:** PadLoc needs about 7 MB more with 10 cm squares, and about 4 MB less with 20 cm squares.
- **Computation:** PadLoc was not slower in this test ([details](baseline/padloc/results/matching_time.md)). In our real test homes it took
  22 ms per photo with 10 cm squares and 15 ms with 20 cm, on Colab's processor. The network itself does not change: 41 billion operations per photo,
  which we estimate at 200 to 600 ms on the Pi 5 and Jetson Nano. So the network is still the slow part.
- **Less computation in total:** with PadLoc, 35 photos are about as accurate (86.5%) as 50 photos without it (85.9%). That
  is 30% fewer runs of the network.

### Our decision

**PadLoc is now part of our pipeline.** The microcontrollers need 20 cm squares. The Pi 5 and Jetson Nano have enough memory for 10 cm, which
is more accurate. Whether they use it depends on an [open question](#one-version-for-all-boards-or-one-for-each): the same version on every board, or not.
For the microcontrollers, 4 MB is still too much. A simpler search could need about 0.55 MB by our calculation, but it is not built yet.

<sub>Not measured on the boards yet. More: [all PadLoc results and questions](baseline/padloc/),
[progress report, Section VIII](progress-report/Thesis_Progress_Report_IEEE.pdf).</sub>

## 6. Smaller photos: they fail without training

F3Loc works with photos of 640 × 480 pixels. A smaller photo has fewer pixels to process, so it needs less computation and
less memory. **We asked: can we simply give F3Loc smaller photos?**

**What we did:** we took the corrected F3Loc (part 3) and the same test photos, and only made the photos smaller. The network
was **not trained again**.

| Photo size | Computation per photo | Time per photo | Memory while running | Correct after a 100-photo walk | Correct from one photo |
|---|---|---|---|---|---|
| **640×480** (normal) | 41 billion | 288 ms | 185 MB | **94.6%** (35 of 37 walks) | **47.8%** |
| 480×360 | 23 billion | 155 ms | 162 MB | 73.0% (27 of 37) | 27.6% |
| 320×240 | 10 billion | **69 ms** | **137 MB** | 13.5% (5 of 37) | 8.7% |
| 240×180 | 6 billion | 43 ms | 128 MB | 5.4% (2 of 37) | 5.5% |

<sub>All in full precision. Time and memory were measured on a computer processor (2 cores), not on our boards
([details](shrinking/photo-size/)). In int8 only the accuracy at 320×240 was also tested: 16.2% (6 of 37 walks) and 8.8%.</sub>

- **The computation drops a lot.** At 320×240 it is 4 times lower, and the measured time also drops about 4 times.
- **The memory drops only a little,** from 185 to 137 MB. The network's own numbers take about 120 MB for every photo size. Only
  the working memory, for the intermediate results, shrinks: from about 61 to 17 MB.
- **The accuracy collapses,** because the network was never trained on small photos.

### The same test in int8

We also measured the memory and time of F3Loc in int8 (part 4), on the same computer:

| Photo size | Full precision | Older int8 file | New int8 file |
|---|---|---|---|
| 640×480 | 185 MB, 288 ms | 151 MB, 357 ms | **94 MB, 85 ms** |
| 480×360 | 162 MB, 155 ms | 108 MB, 199 ms | **75 MB, 52 ms** |
| 320×240 | 137 MB, 69 ms | 79 MB, 85 ms | **61 MB, 23 ms** |
| 240×180 | 128 MB, 43 ms | 73 MB, 52 ms | **52 MB, 15 ms** |

- **The older int8 file saved memory, but was not faster.** Only 34 of its 54 convolutions really ran in int8. The other 20 were
  changed back to full precision while running.
- **The new file runs all 54 in int8.** The change: values that are never negative now use the whole int8 range.

**Does the new file keep the accuracy? Yes.** Tested with the real network at 640×480 (1 January 2027):

| Correct positions (%) | 100-photo walk | 50 | 35 | 20 | 15 | One photo |
|---|---|---|---|---|---|---|
| Full precision | 94.6 | 85.9 | 62.2 | 44.5 | 39.9 | 47.8 |
| Older int8 file | 94.6 | 83.3 | 63.1 | 44.0 | 40.3 | 47.5 |
| **New int8 file** | **94.6** | **85.9** | **63.1** | **45.0** | **40.3** | **47.5** |

**How much faster depends on the processor:** 3.4 times faster than full precision on the newer processor above, which has special
int8 instructions, and 1.5 times on Colab's older one, which does not (491 against 751 ms). The Raspberry Pi 5 has such instructions, but we
have not measured it yet.

<sub>The accuracy was computed in float with int8 rounding, because Colab's older processor makes errors in real int8 (0.08 m on average).
We expect the Raspberry Pi 5 not to have this problem, but it has to be checked on the board. PadLoc was tested with the older int8 file.
[Details and notebook](shrinking/int8-fast/).</sub>

### Why do smaller photos fail?

![The same door in a smaller photo looks farther away](figures/photo-size-why.png)

At 320×240, F3Loc predicts the walls about **1.6 times too far away** (on 32 test photos). The likely reason is that it
learned to judge distance partly from how big things look, and it only ever saw 640×480 photos.

### What this does not tell us

**It does not mean that small photos cannot work.** It only shows that a network trained on 640×480 cannot be used with
smaller photos. A network **trained** on small photos could learn the right distances, but we have not tested that yet.
UnLoc was not tested with smaller photos, and neither were short walks or PadLoc.

### Next: an experiment on training with different photo sizes

Smaller photos save a lot of computation, so they are worth training for. **We will train the same network at three photo
sizes, 640×480, 480×360 and 320×240,** and compare accuracy, time and memory. We choose the smallest size that is still accurate enough.

Before that, one cheap test without training: divide the distances by one fixed factor. It shows how much of the loss is only
the wrong scale, and how much is lost detail.

**For the new small network, the photo size also matters for memory.** Its own numbers are only about 0.3 MB, so most of its
memory is intermediate results, and those shrink with the photo (estimates for MobileNetV3-Small in int8, not trained yet):

| Photo size | Memory, network only | GAP9 (1.5 MB) | ESP32-P4 (0.77 MB) |
|---|---|---|---|
| 640×480 | ~2.5 MB | ❌ | ❌ |
| 480×360 | ~1.5 MB | ❌ nothing left for the rest | ❌ |
| 320×240 | ~0.8 MB | network fits, but not yet with PadLoc and the program code | ❌ just over |

<sub>More: [plan](plan.md), [memory on the microcontrollers](shrinking/fit-check/microcontrollers/),
[progress report, Sections VII-E and XIII-C](progress-report/Thesis_Progress_Report_IEEE.pdf).</sub>

## 7. Our design constraints: accuracy, memory and latency

Everything so far leads to three constraints. The system has to satisfy all three at the same time, on each board.

| Constraint | The question |
|---|---|
| **Accuracy** | How often is the position correct (less than 1 m off)? |
| **Memory** | Does everything fit in the board's memory? |
| **Latency** | How long does the robot wait for its position? |

### Accuracy: what it depends on

| It depends on | What we saw |
|---|---|
| **The network** | on 15-photo walks: F3Loc 39.9%, UnLoc 65.3% |
| **The number of photos** | F3Loc: 94.6% on 100-photo walks, 39.9% on 15-photo walks |
| **The photo size** | F3Loc from one photo: 47.8% at 640×480, 8.7% at 320×240 (without training for it) |
| **The matching step** | F3Loc on 15-photo walks: 39.9% with its own matching, 58.6% with PadLoc |
| **The floorplan squares in PadLoc** | int8 F3Loc on 15-photo walks: 59.3% with 10 cm, 53.7% with 20 cm |
| **How int8 is done** | F3Loc from one photo: 5.8% with everything in int8, 47.5% with the last part in full precision |
| **The network's settings during the test** | F3Loc from one photo: 36.6% as released, 47.8% corrected |

**Not tested yet:** a real building (all our results are from simulated homes), and a robot's own motion measurements. Our tests use
the exact motion between photos, but a real robot measures it with small errors.

### Memory: what it depends on

| It depends on | What we saw |
|---|---|
| **The size of the network** | UnLoc has 12 times more stored numbers than F3Loc |
| **The number format** | int8 makes the stored numbers 4 times smaller |
| **The photo size** | smaller photos shrink only the results between the layers |
| **The matching step and the size of the building** | with int8 F3Loc in our largest home: ~8 MB with its own matching, ~4 to 15 MB with PadLoc |

The boards are very different (estimates, network only, in the smallest format that helps on each board):

| Board | Memory | F3Loc | UnLoc |
|---|---|---|---|
| **Raspberry Pi 5** | 8 GB | ✅ fits | ✅ fits |
| **Jetson Nano** | 4 GB | ✅ fits | ✅ fits, but tight |
| **ESP32-P4** | 0.77 MB (fast) | ❌ 48 times too big | ❌ ~500 times too big |
| **GAP9** | 1.5 MB (fast) | ❌ 25 times too big | ❌ ~300 times too big |

- **Single-board computers (Pi 5, Jetson Nano):** both networks fit as they are. Here the problem is latency.
- **Microcontrollers (ESP32-P4, GAP9): this is the big challenge.** int8 keeps F3Loc's accuracy, but makes it only 4 times smaller.
  They need a new, much smaller network, and it still has to be accurate.

### Latency: what it depends on

| It depends on | What we saw |
|---|---|
| **The computation of the network** | F3Loc 41 billion operations per photo, UnLoc 712 billion (17 times more) |
| **The photo size** | F3Loc: 288 ms at 640×480, 69 ms at 320×240 (on a computer) |
| **The number format, if the board can use it** | F3Loc on a computer: 288 ms in full precision, 85 ms with the new int8 file |
| **The board** | F3Loc in int8: ~0.2 s on the Pi 5. On the ESP32-P4 it would be ~16 s, if it fitted (estimates) |
| **The matching step and the size of the building** | largest home: 61 ms with F3Loc's own matching, 9 ms with PadLoc (on a computer) |
| **The number of photos** | does not change the time per photo, but the time until the robot knows its position |

**Time until the position is known = number of photos × time per photo** (if the computation is what the robot waits for). With
50 photos at 100 ms each, that is 5 s. PadLoc needs about 35 photos for the same accuracy, so 3.5 s.

**Latency also depends on where the data is stored.** Every board has a small fast memory and a big slower one. If the data does not fit in
the fast memory, the board has to wait for it. This can happen on the bigger boards too: F3Loc in int8 is 27 MB, and the Pi 5's shared
fast memory (cache) is 2 MB. How much time this really costs has to be measured on the boards.

> **Open question for the next meeting: what is our deadline per photo, 33 ms or 100 ms?** 33 ms means 30 photos per second,
> and 100 ms means 10. By our estimates F3Loc needs ~0.2 s on the Pi 5 and ~0.3 to 0.6 s on the Jetson Nano, so it meets neither.

### The trade-offs between the three

| If we use | Accuracy | Memory | Latency |
|---|---|---|---|
| a smaller network | usually worse | better | better |
| int8 | no measurable loss for F3Loc | better | better, if the board can use it |
| smaller photos | much worse without training, unknown with training | better | better |
| more photos | better | same | longer until the position is known |
| PadLoc, 20 cm | better on short walks | a little better | not slower in our test |

**So our goal is:** the most accurate system that fits the memory of each board and meets the deadline.

### One version for all boards, or one for each?

A version that fits the smallest board also fits the memory of all the others. So there are two options:

| | The same version on every board | A different version for each board |
|---|---|---|
| **What it is** | the small network and 20 cm squares everywhere | the same on the microcontrollers, but a bigger network and 10 cm squares on the Pi 5 and Jetson Nano |
| **Good** | one final system, and a fair comparison of the boards | probably more accurate where there is more memory |
| **Not so good** | the Pi 5 would use only a few MB of its 8 GB | more networks to train and test, and the boards are harder to compare |

For PadLoc we already know the difference: on 15-photo walks, int8 F3Loc is correct on 59.3% with 10 cm and 53.7% with 20 cm.

> **Open question for the next meeting:** should every board run the same version, or should each board run the most accurate one that fits?

## 8. The proposed pipeline and our next steps

int8 and PadLoc helped without any training, but they are not enough: F3Loc is still 25 to 48 times too big for the microcontrollers.
**So now we have to change the network itself, and that needs training.**

![Today's pipeline and the proposed one](figures/pipelines-proposed.png)

<sub>Dashed orange: new, not built yet. Green: PadLoc, already tested with F3Loc.</sub>

| Part | What we propose |
|---|---|
| **Photo** | a smaller photo, size to be chosen by experiment |
| **Network** | a much smaller network instead of ResNet-50 |
| **Attention and distances** | same design, kept in full precision, because int8 damaged them. They are small, and are trained together with the new network |
| **Matching and filter** | PadLoc, with 20 cm squares on the microcontrollers, and 10 or 20 cm on the Pi 5 and Jetson Nano |
| **Training** | UnLoc is the teacher |

### Step 1: learn from UnLoc (knowledge distillation)

**The trade-off:** UnLoc is much more accurate on short walks (65.3% against 39.9% on 15 photos), but it is 12 times bigger than F3Loc.

**So we use UnLoc only as a teacher.** A smaller network, the *student*, learns from the true distances and also from UnLoc's answers.
UnLoc never runs on the robot, so its size does not matter there. We start with **F3Loc as the student**.

It is not certain that a teacher helps, so we train with and without it and compare.

### Step 2: replace ResNet-50 with a much smaller network

Even a better F3Loc does not fit the microcontrollers. The heavy part is ResNet-50, with about 90% of F3Loc's 25.9 million numbers. We do
not know yet which small network is accurate enough, so we will try a **range of networks**:

| Network (int8, 320×240 photos) | Stored numbers | Memory, network only | Time on the GAP9 | GAP9 (1.5 MB) | ESP32-P4 (0.77 MB) |
|---|---|---|---|---|---|
| ResNet-50 (F3Loc now) | 26 MB | ~29 MB | ~1.3 s | ❌ | ❌ |
| **For the Pi 5 and Jetson Nano** | | | | | |
| ResNet-18, shortened | 3.1 MB | ~5.3 MB | ~0.3 s | ❌ | ❌ |
| MobileNetV3-Large | 1.0 MB | ~2.5 MB | ~36 ms | ❌ | ❌ |
| **For the microcontrollers** | | | | | |
| MobileNetV4-Small | 0.5 MB | ~1.3 MB | ~31 ms | ✅ alone | ❌ |
| **MobileNetV3-Small** | **0.3 MB** | **~0.8 MB** | **~10 ms** | ✅ alone | ❌ just over |
| MobileNetV3-Small, half width | 0.15 MB | ~0.5 MB | ~5 ms | ✅ alone | ✅ alone |
| MCUNet, designed for microcontrollers | to be checked | to be checked | to be checked | ? | ? |

<sub>All estimates, and none of the small networks is trained for our task yet, so **their accuracy is unknown**. The time assumes that the network fits.</sub>

<details>
<summary><b>Other networks we looked at</b> (click to open)</summary>

<br>

| Network (int8, 320×240 photos) | Stored numbers | Memory, network only | Why it is not in our first list |
|---|---|---|---|
| PP-LCNet, half width | 0.3 MB | ~0.8 MB | about the same as MobileNetV3-Small, a good reserve |
| ShuffleNetV2, half width | 0.2 MB | ~1.0 MB | needs more memory than MobileNetV3-Small |
| EfficientViT-B0 | 0.3 MB | ~1.1 MB | contains attention, which was difficult in int8 in F3Loc |
| StarNet-S050 | 0.3 MB | ~1.5 MB | fills the whole GAP9 |
| GhostNet | 0.2 MB | ~2.4 MB | few stored numbers, but large results between the layers |
| MobileNetV2 | 0.7 MB | ~3.0 MB | 4 times more memory than MobileNetV3-Small |
| EfficientNet-B0 | 1.0 MB | ~3.3 MB | too big for the microcontrollers |

**Few stored numbers do not always mean little memory:** GhostNet stores less than MobileNetV3-Small, but needs almost 3 times more memory.

**Two helpful examples from other work:**

- **[MCUNetV2](https://arxiv.org/abs/2110.15352)** processes the photo in patches, which lowers the memory for the results between the layers by 4 to 8 times. This could make
  larger networks or photos possible.
- **[GoDepthV2](https://huggingface.co/loganrickert/GoDepthV2)** (December 2026) is a small depth network trained with Depth Anything V2 Small as its teacher, and it runs on an
  ESP32-S3 in 0.4 to 0.9 s. UnLoc is built on the larger version of that teacher. It gives only relative depth, not metres, and does no localization.

</details>

**The trade-off:** the smaller the network, the easier it fits, but the less accurate it probably is. The bigger ones are still
useful for the Pi 5 and Jetson Nano, where latency is the problem.

### Step 3: train with smaller photos

- **What we found:** smaller photos need much less computation. For the small networks they also need much less memory:
  MobileNetV3-Small would go from ~2.5 MB at 640×480 to ~0.8 MB at 320×240.
- **The trade-off:** F3Loc's accuracy dropped a lot, from 47.8% to 8.7% from one photo.
- **But this does not prove that small photos cannot work,** because F3Loc was trained only on 640×480.

So we train the networks at **640×480, 480×360 and 320×240**, and measure how much accuracy each size really costs.

### Step 4: add PadLoc

PadLoc clearly raised F3Loc's accuracy on short walks, so we expect it to help the small network too. **Does it add a lot of memory?** It depends on the board:

| Matching and filter, largest test home | Memory | Pi 5, Jetson Nano | Microcontrollers |
|---|---|---|---|
| F3Loc's own | ~8 MB | fine | ❌ |
| PadLoc, 10 cm | ~15 MB | fine, less than 1% of their memory | ❌ |
| PadLoc, 20 cm | ~4 MB | fine | ❌ |
| PadLoc, 20 cm, simpler search (not built yet) | ~0.55 MB | – | possible, but tight |

**The trade-off:** 10 cm is more accurate (59.3% against 53.7% on 15 photos), 20 cm needs less memory. The microcontrollers need 20 cm. For the Pi 5 and Jetson Nano it
depends on the [open question in part 7](#one-version-for-all-boards-or-one-for-each).

**Everything together on the GAP9 is still too big:**

| | MobileNetV3-Small | Half width |
|---|---|---|
| Network | ~0.8 MB | ~0.5 MB |
| PadLoc, 20 cm, simpler search | ~0.55 MB | ~0.55 MB |
| Program code (value from a similar system, MiND-SLAM) | ~0.64 MB | ~0.64 MB |
| **Total, with 1.5 MB available** | **~2.0 MB** | **~1.7 MB** |

So some data has to go to slower memory, or the parts have to share memory. On the ESP32-P4 (0.77 MB) it is even harder.

### Last step: the anytime version

*Anytime* means that the robot always has an answer ready. It first finds a rough position quickly, and then improves it until the time is up.
On a slow board the position may be less exact, but it arrives in time, as long as the first rough step is fast enough.

### The order of the experiments

| | Step | What we learn |
|---|---|---|
| 1 | Run what we have on the boards: F3Loc with PadLoc on the Pi 5 and Jetson Nano, and the small networks, not trained yet, on the GAP9 and ESP32-P4 | do they really fit, and how long do they take? |
| 2 | Retrain F3Loc unchanged | is our training correct? It should give about 47.8% from one photo |
| 3 | F3Loc with and without UnLoc as the teacher | does a teacher help? |
| 4 | Three photo sizes | how small can the photo be? |
| 5 | The range of small networks | which one has the best trade-off of accuracy, memory and latency? |
| 6 | int8 and PadLoc on the best ones | does the accuracy hold? |
| 7 | Run the final system on the boards | the final accuracy, memory and latency |
| 8 | Our own data from a real building at AUS | does it work outside simulated homes? |
| 9 | The anytime version | how accurate is the position for each time limit? |

- **Why the boards come first:** all our board numbers are estimates until now. The memory and time of a network do not depend on its
  training, only its accuracy does. So we can check that a small network fits before we spend time training it.
- **F3Loc itself cannot run from the fast memory of the microcontrollers:** its int8 file alone is 27 MB, and they have 0.77 and 1.5 MB.
- **For the training** we use the computing cluster of AUS.
- **Step 8 comes once the system runs on the boards.** We record our own photos, train the network further on them, and test again. We have the
  ESB building in mind.

> **Open question for the next meeting:** can we get the floorplan of the ESB building, and permission to record there?

<sub>More: [plan](plan.md), [microcontroller estimates](shrinking/fit-check/microcontrollers/), [progress report, Section XIII](progress-report/Thesis_Progress_Report_IEEE.pdf).</sub>

<details>
<summary><b>What is in each folder</b> (click to open)</summary>

<br>

| Folder or file | What is inside | Status |
|---|---|---|
| [`baseline/`](baseline/) | F3Loc: reproduction, the test setting, short walks, PadLoc | done |
| [`second-baseline/`](second-baseline/) | UnLoc: reproduction | done |
| [`shrinking/`](shrinking/) | do the methods fit the boards, int8, smaller photos, files and scripts for the boards, UnLoc export | in progress |
| [`literature-review.md`](literature-review.md) | literature review and novelty check | five rounds |
| [`plan.md`](plan.md) | all findings and next steps in detail | |
| [`progress-report/`](progress-report/) | the full report, PDF and LaTeX | 2 January 2027 |

</details>
