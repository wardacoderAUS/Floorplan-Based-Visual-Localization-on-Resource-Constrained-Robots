# Board kit: memory and latency on the Pi 5 and the Jetson Orin Nano

Measures the networks (F3Loc and UnLoc) on the boards: **memory first, then latency**. It follows
the plan's Appendix C: fixed clocks or power mode, pinned cores, `SCHED_FIFO`, warm-up until the
temperature stops rising, at least 2000 frames, and p50 / p99 / p99.9 / max (never a mean).

Before timing, each model is checked on test images against the outputs Colab expects, so a
wrong model or a wrong preprocessing step can't give a number.

## What the board needs

A deploy folder made in Colab, plus this folder:

| Model | Colab notebook that makes the deploy folder | Deploy folder on Drive |
|---|---|---|
| F3Loc | [`../board-files/F3Loc_Board_Files_Colab.ipynb`](../board-files/F3Loc_Board_Files_Colab.ipynb) (CPU, ~10 min) | `MyDrive/Thesis/E9/deploy/f3loc_mono_v1/` |
| UnLoc | [`../unloc-export/UnLoc_Export_Colab.ipynb`](../unloc-export/UnLoc_Export_Colab.ipynb) (T4 GPU, several hours) | `MyDrive/Thesis/E9/deploy/unloc_v1/` |

Each deploy folder holds `models/*.onnx`, `golden/` and `board_manifest.json`.

## How to run

Copy the deploy folder and this `board/` folder to the board, then:

```
Raspberry Pi 5:     ./setup_pi5.sh       then   ./run_pi5.sh    ~/f3loc_mono_v1
Jetson Orin Nano:   ./setup_jetson.sh    then   ./run_jetson.sh ~/f3loc_mono_v1
```

Same for UnLoc with `~/unloc_v1`. On the Pi 5, UnLoc takes about 15–45 s per image, so use
fewer frames there: `FRAMES=100 ./run_pi5.sh ~/unloc_v1`. Runs with fewer than 2000 frames are
marked "not valid" for the paper.

Options (environment variables):

| | |
|---|---|
| `CORES=0-3` | cores the run is pinned to |
| `THREADS=4` | ONNX Runtime threads (Pi 5) |
| `FRAMES=2000` | measured frames |
| `NVP_MODE=2` | Jetson power mode id (check `sudo nvpmodel -q --verbose`); unset keeps the current one |
| `PRECISIONS=fp16,int8` | Jetson: which engines to build and time |
| second argument | models, e.g. `mono_640x480_fp32,mono_320x240_int8` (default: the full-size ones) |

## What each board runs

- **Pi 5:** ONNX Runtime on the CPU, for the fp32 and int8 files.
- **Jetson:** TensorRT through `trtexec`. It builds fp32 and fp16 engines from the fp32 file and
  an int8 engine from the int8 (QDQ) file, so all boards use the same int8 file. Built engines
  are kept in `results/.../engines/`.

## Results

In `results/<board>_<deploy>/`:
- `summary.md`: one row per model and precision: file size, **peak extra memory**, preprocessing
  time, network latency p50/p99/p99.9/max, frames, golden check;
- one CSV per model and precision (all settings in the `#` header lines);
- `results.json` and `bench.log`. A rerun skips the finished rows.

Memory is the drop in the system's available memory while the model runs, sampled every
20 ms. On the Jetson the CPU and GPU share the same 8 GB, so this covers both. The Pi 5 also
reports the process's peak resident memory.

These are micro-benchmarks of the network alone. The paper's end-to-end numbers go through
Shams's timing harness.

## Files

| File | Purpose |
|---|---|
| `bench.py` | the measurements (both boards) |
| `run_pi5.sh`, `setup_pi5.sh` | Pi 5: settings, then `bench.py` with ONNX Runtime |
| `run_jetson.sh`, `setup_jetson.sh` | Jetson: settings, then `bench.py` with TensorRT |
| `summarize.py` | `results.json` → `summary.md` |

Tested here only with small stand-in models and a fake `trtexec`, not on real boards yet.
JetPack 6 ships TensorRT 10, which still has the `--fp16` / `--int8` flags used here.
