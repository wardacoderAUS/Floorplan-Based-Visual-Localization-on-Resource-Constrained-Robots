# Board kit: memory and latency on the Pi 5 and the Jetsons

Measures the networks (F3Loc and UnLoc) on the boards: **memory first, then latency**. It follows
the plan's Appendix C: fixed clocks or power mode, pinned cores, `SCHED_FIFO`, warm-up until the
temperature stops rising, at least 2000 frames, and p50 / p99 / p99.9 / max (never a mean).

## From estimates to real measurements

The speeds so far are estimates. The thesis asks whether memory or computing speed limits each board,
and only measurements can answer that.

**Which Jetson:** the board we have now is the **Jetson Nano**. The same kit also runs on the Orin
Nano, if we get one.

Before timing, each model is checked on test images against the outputs Colab expects, so a
wrong model or a wrong preprocessing step can't give a number.

## What the board needs

A deploy folder made in Colab, plus this folder:

| Model | Colab notebook that makes the deploy folder | Deploy folder on Drive |
|---|---|---|
| F3Loc | [`../int8-fix/F3Loc_int8_Fix_Colab.ipynb`](../int8-fix/F3Loc_int8_Fix_Colab.ipynb) (T4 GPU, ~1–2 h) | `MyDrive/Thesis/E9/deploy/f3loc_mono_v2/` |
| UnLoc | [`../unloc-export/UnLoc_Export_Colab.ipynb`](../unloc-export/UnLoc_Export_Colab.ipynb) (T4 GPU, several hours) | `MyDrive/Thesis/E9/deploy/unloc_v1/` |

Each deploy folder holds `models/*.onnx`, `golden/` and `board_manifest.json`.

## How to run

Copy the deploy folder and this `board/` folder to the board, then:

```
Raspberry Pi 5:   ./setup_pi5.sh       then   ./run_pi5.sh    ~/f3loc_mono_v2
Jetson:           ./setup_jetson.sh    then   ./run_jetson.sh ~/f3loc_mono_v2
```

First time on a board, do a short trial: `FRAMES=50 ./run_jetson.sh ~/f3loc_mono_v2 mono_320x240_fp32`,
then delete its `results/` folder.

Same for UnLoc with `~/unloc_v1`. It takes seconds per image on the Pi 5 and the Jetson Nano, so use
fewer frames there: `FRAMES=100 ./run_pi5.sh ~/unloc_v1`. Runs with fewer than 2000 frames are
marked "not valid" for the paper.

Options (environment variables):

| | |
|---|---|
| `CORES=0-3` | cores the run is pinned to |
| `THREADS=4` | ONNX Runtime threads (Pi 5) |
| `FRAMES=2000` | measured frames |
| `NVP_MODE=0` | Jetson power mode id. Jetson Nano: 0 = 10 W, 1 = 5 W. Orin Nano: check `sudo nvpmodel -q --verbose`. Unset keeps the current one |
| `PRECISIONS=fp16,int8` | Jetson: which engines to build and time |
| second argument | models, e.g. `mono_640x480_fp32,mono_320x240_int8` (default: the full-size ones) |

## What each board runs

- **Pi 5:** ONNX Runtime on the CPU, for the fp32 and int8 files.
- **Jetson:** TensorRT through `trtexec`. It builds fp32 and fp16 engines from the fp32 file and
  an int8 engine from the int8 (QDQ) file, so all boards use the same int8 file. Built engines
  are kept in `results/.../engines/`.
- **Jetson Nano:** the same, without int8, because its GPU has no int8 hardware. It needs JetPack
  4.6 (TensorRT 8.2, Python 3.6), the last version for this board. For the 10 W mode, power it
  through the barrel plug, not micro-USB.

## Results

In `results/<board>_<deploy>/`:
- `summary.md`: one row per model and precision: file size, **peak extra memory**, preprocessing
  time, network latency p50/p99/p99.9/max, frames, golden check;
- one CSV per model and precision (all settings in the `#` header lines);
- `results.json` and `bench.log`. A rerun skips the finished rows;
- `failures.json`: models that did not run. "Does not fit in memory" is a result too.

Memory is the drop in the system's available memory while the model runs, plus what was pushed out
to swap, sampled every 20 ms. On the Jetsons the CPU and GPU share the same memory, so this covers
both; the memory needed to **build** each engine is listed too, because it can be higher. The Pi 5
also reports the process's peak resident memory.

These are micro-benchmarks of the network alone. The paper's end-to-end numbers go through
Shams's timing harness.

## Files

| File | Purpose |
|---|---|
| `bench.py` | the measurements (both boards) |
| `run_pi5.sh`, `setup_pi5.sh` | Pi 5: settings, then `bench.py` with ONNX Runtime |
| `run_jetson.sh`, `setup_jetson.sh` | Jetson: settings, then `bench.py` with TensorRT |
| `summarize.py` | `results.json` → `summary.md` |

Not run on a real board yet. Tested with stand-ins for `trtexec` that accept only the options of
TensorRT 8.2 (taken from NVIDIA's source) or of TensorRT 10.
