#!/usr/bin/env bash
# Memory and latency on a Jetson (Nano or Orin Nano; TensorRT via trtexec), following plan Appendix C:
# fixed power mode + jetson_clocks, pinned cores, SCHED_FIFO, warm-up to a temperature plateau,
# >= 2000 frames, p50/p99/p99.9/max. Builds fp32 and fp16 engines from the fp32 ONNX files and
# an int8 engine from the int8 (QDQ) files (skipped on the Jetson Nano, whose GPU has no int8).
# Needs sudo.
#
#   ./run_jetson.sh DEPLOY [models]
#   NVP_MODE=0 PRECISIONS=fp16 ./run_jetson.sh DEPLOY
#   (NVP_MODE: the power mode id. Jetson Nano: 0 = 10 W, 1 = 5 W. Orin Nano: check
#    'sudo nvpmodel -q --verbose'. Unset = keep the current mode.)
set -euo pipefail
cd "$(dirname "$0")"
DEPLOY="$(realpath "$1")"; MODELS="${2:-}"
CORES="${CORES:-0-3}"; FRAMES="${FRAMES:-0}"; PRIO="${PRIO:-50}"; PRECISIONS="${PRECISIONS:-}"
case "$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || true)" in
  *Orin*Nano*) BOARD=jetson-orin-nano ;;
  *Nano*)      BOARD=jetson-nano ;;
  *)           BOARD=jetson ;;
esac
OUT="${OUT:-results/${BOARD}_$(basename "$DEPLOY")}"
mkdir -p "$OUT"

# Appendix C 1: fixed power mode, then max clocks
if [ -n "${NVP_MODE:-}" ]; then sudo nvpmodel -m "$NVP_MODE"; fi
sudo jetson_clocks
sudo nvpmodel -q | tee "$OUT/power_mode.txt"
sudo jetson_clocks --show > "$OUT/clocks.txt" 2>&1 || true

# Appendix C 2-3: pinned cores, SCHED_FIFO
sudo env PYTHONIOENCODING=utf-8 chrt -f "$PRIO" taskset -c "$CORES" ./venv/bin/python bench.py "$DEPLOY" --backend trt \
  --frames "$FRAMES" --out "$OUT" ${MODELS:+--models "$MODELS"} ${PRECISIONS:+--precisions "$PRECISIONS"}
sudo chown -R "$(id -u):$(id -g)" "$OUT"
PYTHONIOENCODING=utf-8 ./venv/bin/python summarize.py "$OUT/summary.md" "$OUT"
