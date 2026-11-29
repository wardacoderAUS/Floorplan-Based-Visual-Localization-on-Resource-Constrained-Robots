#!/usr/bin/env bash
# Memory and latency on the Raspberry Pi 5 (ONNX Runtime, CPU), following plan Appendix C:
# performance governor with the clock pinned, pipeline pinned to cores, SCHED_FIFO, warm-up to a
# temperature plateau, >= 2000 frames, p50/p99/p99.9/max. Needs sudo (governor and SCHED_FIFO).
#
#   ./run_pi5.sh DEPLOY [models]       e.g. ./run_pi5.sh ~/f3loc_mono_v1
#   CORES=0-3 THREADS=4 FRAMES=2000 ./run_pi5.sh DEPLOY mono_640x480_fp32,mono_640x480_int8
set -euo pipefail
cd "$(dirname "$0")"
DEPLOY="$(realpath "$1")"; MODELS="${2:-}"
CORES="${CORES:-0-3}"; THREADS="${THREADS:-4}"; FRAMES="${FRAMES:-0}"; PRIO="${PRIO:-50}"
OUT="${OUT:-results/pi5_$(basename "$DEPLOY")}"
mkdir -p "$OUT"

# Appendix C 1: performance governor, clock pinned to the maximum
for c in /sys/devices/system/cpu/cpu[0-9]*/cpufreq; do
  echo performance | sudo tee "$c/scaling_governor" >/dev/null
  sudo sh -c "cat $c/cpuinfo_max_freq > $c/scaling_min_freq"
done
echo "governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor), clock: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq) kHz"
if command -v vcgencmd >/dev/null; then vcgencmd get_throttled; fi

# Appendix C 2-3: pinned cores, SCHED_FIFO
sudo chrt -f "$PRIO" taskset -c "$CORES" ./venv/bin/python bench.py "$DEPLOY" --backend ort \
  --threads "$THREADS" --frames "$FRAMES" --out "$OUT" ${MODELS:+--models "$MODELS"}
sudo chown -R "$(id -u):$(id -g)" "$OUT"
./venv/bin/python summarize.py "$OUT/summary.md" "$OUT"
if command -v vcgencmd >/dev/null; then echo "throttled after run: $(vcgencmd get_throttled)" | tee -a "$OUT/bench.log"; fi
