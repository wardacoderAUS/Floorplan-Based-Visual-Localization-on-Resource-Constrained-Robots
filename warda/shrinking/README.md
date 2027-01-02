# Shrinking the models for the boards

Dr. Hassan's order (meeting 24 Nov 2026): first check whether the current models already fit
(memory, then speed), then shrink, starting with quantization.

| Folder | What | Status |
|---|---|---|
| [`fit-check/pi5-jetson/`](fit-check/pi5-jetson/) | Do F3Loc and UnLoc fit on the Pi 5, the Jetson Nano and the Orin Nano? Memory, then speed | desk estimate done |
| [`fit-check/microcontrollers/`](fit-check/microcontrollers/) | The same for the ESP32-P4 and GAP9 | desk estimate done |
| [`floorplan-and-output/`](floorplan-and-output/) | What the images are matched against, and what the output is | done |
| [`board-files/`](board-files/) | F3Loc: test images and expected outputs for the boards | done (Colab, 29 Nov) |
| [`int8-fix/`](int8-fix/) | F3Loc: repairing the int8 model, and new board files | done: 27 MB, 47.5 against 47.8 |
| [`int8-fast/`](int8-fast/) | F3Loc: an int8 file that runs fully in int8, for the Pi 5 | done: 85 ms against 288 ms on a computer, same accuracy |
| [`photo-size/`](photo-size/) | F3Loc with smaller photos: accuracy, memory and time, with the notebook | done on a computer |
| [`board/`](board/) | Board kit: memory and latency on the Pi 5 and the Jetsons | ready, to run after exams |
| [`unloc-export/`](unloc-export/) | UnLoc exported to ONNX (fp32, fp16, int8) | fp32 and most of int8 done (315 MB); fp16 fixed, to be tested |

The Jetson we have now is the **Jetson Nano**; the Orin Nano of the plan may come later.

The F3Loc notebook for fp16 and smaller photos is in [`photo-size/`](photo-size/).
