#!/usr/bin/env bash
# Memory and latency on the Jetson Orin Nano (TensorRT via trtexec), following plan Appendix C:
# fixed power mode + jetson_clocks, pinned cores, SCHED_FIFO, warm-up to a temperature plateau,
# >= 2000 frames, p50/p99/p99.9/max. Builds fp32 and fp16 engines from the fp32 ONNX files and
# an int8 engine from the int8 (QDQ) files. Needs sudo.
#
#   ./run_jetson.sh DEPLOY [models]
#   NVP_MODE=2 PRECISIONS=fp16,int8 ./run_jetson.sh DEPLOY
#   (NVP_MODE: the nvpmodel mode id; check 'sudo nvpmodel -q --verbose'. Unset = keep the current mode.)
set -euo pipefail
cd "$(dirname "$0")"
DEPLOY="$(realpath "$1")"; MODELS="${2:-}"
CORES="${CORES:-0-3}"; FRAMES="${FRAMES:-0}"; PRIO="${PRIO:-50}"; PRECISIONS="${PRECISIONS:-}"
OUT="${OUT:-results/jetson_$(basename "$DEPLOY")}"
mkdir -p "$OUT"

# Appendix C 1: fixed power mode, then max clocks
if [ -n "${NVP_MODE:-}" ]; then sudo nvpmodel -m "$NVP_MODE"; fi
sudo jetson_clocks
sudo nvpmodel -q | tee "$OUT/power_mode.txt"
sudo jetson_clocks --show > "$OUT/clocks.txt" 2>&1 || true

# Appendix C 2-3: pinned cores, SCHED_FIFO
sudo chrt -f "$PRIO" taskset -c "$CORES" ./venv/bin/python bench.py "$DEPLOY" --backend trt \
  --frames "$FRAMES" --out "$OUT" ${MODELS:+--models "$MODELS"} ${PRECISIONS:+--precisions "$PRECISIONS"}
sudo chown -R "$(id -u):$(id -g)" "$OUT"
./venv/bin/python summarize.py "$OUT/summary.md" "$OUT"
