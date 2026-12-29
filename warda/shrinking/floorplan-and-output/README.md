# What the images are matched against, and what the output is

Answers to points 3 and 4 of the meeting on 24 Nov 2026. From F3Loc's and UnLoc's code and the
Gibson data we ran (E1, E2).

## The floorplan takes memory too

The floorplan table is part of what a board has to hold and read, not only the network. On the
microcontrollers it is too big for the fast memory by itself, so it has to shrink too.

## 3. What are the camera images matched against?

**The floorplan is a 2D image.** Each Gibson scene has a `map.png`: a top-down picture of walls
and free space, 1 pixel = 1 cm.

**The methods don't match against the picture directly.** Before running, a lookup table is
made from it once, `desdf.npy`:
- a grid of positions every 10 cm, and 36 headings (every 10°) at each position;
- for each, the distance to the nearest wall in that direction (capped at 10 m in F3Loc);
- stored as an array (height × width × 36) in float32, plus where the grid sits on the map.

**How matching works:**
1. The network looks at one camera image and predicts the distance to the wall for each of
   40 image columns (UnLoc also says how unsure it is about each one).
2. These are turned into a few wall-distance "rays", 10° apart.
3. The rays are compared with the table at every position and heading; where they agree
   gets a high score.

**About laser:** F3Loc and UnLoc use only the camera. Classic robot localization on floorplans
uses a laser scanner (LiDAR), which measures exactly these distances to walls in many
directions. F3Loc and UnLoc make the camera act like a virtual laser scanner. *LASER*, one of
the four papers in our plan, is a method name (it compares the image with the floorplan in a
learned feature space), not a laser sensor. Worth asking Dr. Hassan which one he meant.

The plan also mentions storing floorplans as vectors (wall lines), which is only kilobytes. The
lookup table above is 0.7 to 4.1 MB per test scene, which matters on the microcontrollers.

## 4. What is the output, and how is it stored?

**Main output, every frame: a pose (x, y, heading).**
- x, y are found on the 10 cm grid and converted to metres on the map.
- The heading is one of the 36 directions, in radians.

**Also kept:**
- **The filter's probability map:** for every position and heading, how likely the robot is
  there. Same size as the lookup table, updated each frame.
- **The network's direct output:** 40 depths per image (F3Loc); UnLoc adds 40 uncertainties.
- **UnLoc's post-processing:** a corrected version of the last 10 positions.

**Where it is saved:**
- UnLoc's script writes `results.npz` (predicted poses and scores).
- Our patches write CSV files: one row per frame (F3Loc, E1) and one row per walk (UnLoc, E2).
- The plan's shared format (Appendix A) is one row per frame with `pose_x`, `pose_y`,
  `pose_yaw` and the true pose next to them.
