# Action items: meeting with Dr. Hassan, 24 Nov 2026

Only thesis items. (Fall detection was also discussed, but it is not part of the thesis.)

## Warda

1. ~~**Check first whether the current models already fit on the Pi 5 and the Jetson Orin Nano.**~~
   - ~~Check memory first, then computation (latency), before shrinking anything.~~
   - ~~If they don't fit, shrinking for these boards is worth it. If they already fit, it may not be worth it for these two boards.~~

   **Answer:** memory fits on both boards; speed does not, except F3Loc on the Jetson. So shrinking is worth it on the Pi 5 (both models) and for UnLoc on the Jetson. Memory is the real limit on the microcontrollers. Desk estimate; board measurements after exams (hardware is with Shams).
   → [`warda/shrinking/fit-check/pi5-jetson/`](../warda/shrinking/fit-check/pi5-jetson/), [`warda/shrinking/fit-check/microcontrollers/`](../warda/shrinking/fit-check/microcontrollers/)

2. **Shrinking: start with quantization.** *(in progress)*
   - ~~For each quantized model, check memory first, then computation.~~ Tools ready: int8 F3Loc models made and their board files done ([`board-files/`](../warda/shrinking/board-files/)); the board kit measures memory first, then latency, for each one ([`board/`](../warda/shrinking/board/)); UnLoc export ready, not run yet ([`unloc-export/`](../warda/shrinking/unloc-export/)). Measurements themselves wait for the boards.
   - Look into other ways to shrink afterwards. *(open; int8 already looks lossy for F3Loc, see [`board-files/`](../warda/shrinking/board-files/))*

3. ~~**Find out what the camera images are matched against: the 2D floorplan.** The input is camera images (already answered in the meeting). The open question is the floorplan itself: is it an image, or some other kind of data? Dr. Hassan mentioned that some methods use laser.~~

   **Answer:** a 2D image (`map.png`), turned once into a lookup table of wall distances every 10 cm and 10°; the camera acts like a virtual laser scanner. → [`warda/shrinking/floorplan-and-output/`](../warda/shrinking/floorplan-and-output/#3-what-are-the-camera-images-matched-against)

4. ~~**Find out the output representation: in what form it is stored.**~~

   **Answer:** a pose per frame (x, y in metres, heading), plus the filter's probability map; saved as `results.npz` and CSV files. → [`warda/shrinking/floorplan-and-output/`](../warda/shrinking/floorplan-and-output/#4-what-is-the-output-and-how-is-it-stored)

**Open question for Dr. Hassan:** which deadline should we use (33 ms = 30 frames/s, or 100 ms = 10 frames/s)?

## Shams

- *(to be added)*
