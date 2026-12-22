#!/usr/bin/env bash
# run_linux.sh - the test-program experiment on any Linux machine
# (Raspberry Pi 5, Jetson Nano, a laptop, or Linux inside Docker).
#
#   usage:  bash reproducibility/run_linux.sh <board> [runs]        (from shams/harness)
#   e.g.:   bash reproducibility/run_linux.sh raspberry-pi-5 5
#
# Saves in experiments/<board>/test-programs/ (it refuses to overwrite an existing result):
#     system.txt          the machine and its settings, before and after
#     acceptance/         the acceptance test: can the harness be trusted on this board?
#                         If it fails, nothing is run or saved (ACCEPT=skip leaves the test out)
#     1-board-only/       harness only, no test program: counters, prices, memory levels
#     2-test-program/     the test program (workload.c) run unchanged under pmurun
#     3-checkpoints/      checkpoints_example.c: parts of one program measured separately
# Everything is kept, so that tries can be compared later. Every part runs <runs> times (default 5): output.txt, run<i>.csv, sweep<i>.csv (the raw calibration). The other groups of counters
# (instruction mix, mispredicts, instruction-cache misses ...) are counted before that, in one extra run each: detail.txt,
# pass<p>.csv. The runs then use the front-end events of those passes (PMU_CAUSES).
# OUT=<folder> chooses another output folder.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
CODE="$HERE/../pmu_harness"
. "$HERE/conditions.sh"
NAME=${1:?"give the board's name, e.g. raspberry-pi-5"}
RUNS=${2:-5}
OUT=${OUT:-"$HERE/../experiments/$NAME/test-programs"}
refuse_overwrite "$OUT"

# 1. the acceptance test, before anything is saved
ACC=$(mktemp -d)/acceptance
if [ "${ACCEPT:-run}" != skip ]; then
  python3 "$HERE/../acceptance/acceptance.py" "$ACC" || {
    echo; echo "The acceptance test did not pass: no experiment was run and nothing was saved in experiments/."
    echo "The output of the test is in $ACC"
    exit 1; }
fi
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
[ -d "$ACC" ] && mv "$ACC" "$OUT/acceptance"

# 2. the conditions of the run
conditions_before > "$OUT/system.txt" 2>&1

# 3. build (same flags on every machine)
gcc -O2 "$CODE/pmu.c" "$CODE/pmurun.c" -o "$OUT/pmurun" -pthread -lm || exit 1
gcc -O2 "$CODE/workload.c" -o "$OUT/workload" -pthread || exit 1
gcc -O2 "$CODE/pmu.c" "$CODE/checkpoints_example.c" -o "$OUT/checkpoints" -pthread -lm || exit 1

# 4. run
part() {                       # part <folder> <command...>
  local dir="$OUT/$1"; shift; mkdir -p "$dir"
  for i in $(seq 1 "$RUNS"); do
    echo "########## run $i of $RUNS ##########"
    PMU_CAUSES="$CAUSES" PMU_CSV="$dir/run$i.csv" PMU_SWEEP="$dir/sweep$i.csv" "$@"
  done 2>&1 | tee "$dir/output.txt"
}
CAUSES=
detail() {                     # detail <folder> <command...>: one run per further group of counters
  local dir="$OUT/$1" n; shift; mkdir -p "$dir"; CAUSES=
  n=$(sed -n 's/^pass: *[0-9]* of \([0-9]*\).*/\1/p' "$OUT/1-board-only/output.txt" | head -1)
  for p in $(seq 2 "${n:-1}"); do CAUSES="${CAUSES:+$CAUSES:}$dir/pass$p.csv"; done
  for p in $(seq 2 "${n:-1}"); do
    echo "########## counters: pass $p of $n ##########"
    PMU_PASS=$p PMU_CSV="$dir/pass$p.csv" PMU_SWEEP="$dir/sweep-pass$p.csv" "$@"
  done > "$dir/detail.txt" 2>&1
  [ -s "$dir/detail.txt" ] || rm -f "$dir/detail.txt"
}
cd "$OUT"                      # short program names in the output
part 1-board-only   ./pmurun
detail 2-test-program ./pmurun ./workload;  part 2-test-program ./pmurun ./workload
detail 3-checkpoints  ./checkpoints;        part 3-checkpoints  ./checkpoints

conditions_after >> "$OUT/system.txt" 2>&1
keep_code "$OUT"
rm -f "$OUT/pmurun" "$OUT/workload" "$OUT/checkpoints"
echo "saved in $OUT"
