# Time of the matching step: F3Loc's own against PadLoc

Both on the same processor (2 cores, Intel Xeon 2.3 GHz), matching and filter only, without the network. The homes are
**stand-ins** with the size of our largest and smallest test home, not the real ones. Median of three runs.

| Milliseconds per photo | Smallest home (49 m²) | Largest home (285 m²) |
|---|---|---|
| F3Loc's own matching and filter | 6.2 | 60.8 |
| PadLoc, 10 cm squares | 6.3 | 9.1 |
| PadLoc, 20 cm squares | 4.1 | 4.0 |

On our **real** test homes, on Colab's processor (all walk lengths, 30 Dec 2026), PadLoc took about 22 ms per photo with 10 cm
squares and about 15 ms with 20 cm squares. F3Loc's own matching was not timed on that processor.

F3Loc's own matching scores every position and all 36 headings of the building for every photo, so its time grows with the
building. PadLoc tries only a few headings and searches once per 5 photos. These are not board times.
