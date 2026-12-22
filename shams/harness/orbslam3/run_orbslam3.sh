#!/usr/bin/env bash
# run_orbslam3.sh - profile ORB-SLAM3 (monocular, EuRoC MH_01_easy) with the harness.
#
#   usage:  bash orbslam3/run_orbslam3.sh <board> <path to MH_01_easy> [runs]     (from shams/harness)
#   e.g.:   bash orbslam3/run_orbslam3.sh raspberry-pi-5 ~/datasets/MH_01_easy 5
#
# Saves in experiments/<board>/orbslam3/ (it refuses to overwrite an existing result):
#   system.txt                 the machine and its settings, before and after
#   1-whole-program/           ORB-SLAM3 under pmurun, checkpoints OFF: every thread explained
#   2-checkpoints/             ORB-SLAM3 with its checkpoints ON: every function section explained
#   each: output.txt (everything printed), run<i>.csv, trajectories of each run
#   2-checkpoints/pass<p>.csv  one extra run per further group of counters (instruction mix, front end);
#                              DETAIL=no leaves them out
# OUT=<folder> chooses another output folder. LAYOUT=fixed switches address randomisation off
# (setarch -R), to test whether memory layout explains differences between runs.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../reproducibility/conditions.sh"
NAME=${1:?"board name, e.g. raspberry-pi-5"}
DATA=${2:?"path to the MH_01_easy folder (the one that contains mav0/)"}
RUNS=${3:-5}
ORB=$HOME/orbslam3/ORB_SLAM3
[ -d "$DATA/mav0/cam0/data" ] || { echo "no $DATA/mav0/cam0/data"; exit 1; }
DATA=$(cd "$DATA" && pwd)
# the program must contain this version of the harness (rebuild after an update)
cmp -s "$ORB/pmu/pmu.c" "$HERE/../pmu_harness/pmu.c" && [ "$ORB/lib/libORB_SLAM3.so" -nt "$ORB/pmu/pmu.c" ] || {
  echo "ORB-SLAM3 holds another version of the harness: run  bash orbslam3/update_harness.sh"; exit 1; }
grep -qs '^RESULT: PASS' "$HERE/../experiments/$NAME/test-programs/acceptance/acceptance.txt" ||
  echo "WARNING: no passed acceptance test in experiments/$NAME/test-programs/acceptance/: run run_linux.sh first"
OUT=${OUT:-"$HERE/../experiments/$NAME/orbslam3"}
refuse_overwrite "$OUT"
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)      # absolute: each run changes directory
FIXED=(); [ "${LAYOUT:-}" = fixed ] && FIXED=(setarch "$(uname -m)" -R)

{ conditions_before
  echo "== ORB-SLAM3 commit"; cat "$ORB/VERSION_USED.txt" 2>/dev/null
  echo "== memory layout"; echo "${LAYOUT:-random (system default)}"
  echo "== dataset"; echo "MH_01_easy"; ls "$DATA/mav0/cam0/data" | wc -l
  echo -n "fingerprint (cam0 + ground truth): "; python3 "$HERE/get_euroc.py" --fingerprint "$DATA"
} > "$OUT/system.txt" 2>&1

gcc -O2 "$HERE/../pmu_harness/pmu.c" "$HERE/../pmu_harness/pmurun.c" -o "$OUT/pmurun" -pthread -lm || exit 1
SLAM="$ORB/Examples/Monocular/mono_euroc $ORB/Vocabulary/ORBvoc.txt $ORB/Examples/Monocular/EuRoC.yaml $DATA $ORB/Examples/Monocular/EuRoC_TimeStamps/MH01.txt"

one() {                                   # one <folder> <csv name> <env setting> <command>
  local dir="$OUT/$1" csv="$2" envset="$3"; shift 3
  ( cd "$dir" && env $envset PMU_CSV="$dir/$csv.csv" PMU_SWEEP="$dir/sweep-$csv.csv" PMU_WHO=0 ${FIXED[@]+"${FIXED[@]}"} "$@" )
  for f in CameraTrajectory KeyFrameTrajectory; do       # keep each run's trajectory
    [ -e "$dir/$f.txt" ] && mv "$dir/$f.txt" "$dir/${f}_$csv.txt"
  done
}
run() {                                   # run <folder> <env setting> <command>
  local folder="$1" envset="$2"; shift 2; mkdir -p "$OUT/$folder"
  for i in $(seq 1 "$RUNS"); do
    echo "########## run $i of $RUNS ##########"
    one "$folder" "run$i" "$envset" "$@"
  done 2>&1 | tee "$OUT/$folder/output.txt"
}
# 1. whole program: pmurun explains each thread (Tracking = the main thread, LocalMapping,
#    LoopClosing, ...); the checkpoints inside are switched off
run 1-whole-program PMU_OFF=1 "$OUT/pmurun" $SLAM
# 2. checkpoints: each function section, per thread (no pmurun: the checkpoints measure)
run 2-checkpoints   PMU_PASS=1  $SLAM
# 3. the other groups of counters, one run each
if [ "${DETAIL:-yes}" != no ]; then
  n=$(sed -n 's/^pass: *[0-9]* of \([0-9]*\).*/\1/p' "$OUT/2-checkpoints/output.txt" | head -1)
  for p in $(seq 2 "${n:-1}"); do
    echo "########## counters: pass $p of $n ##########"
    one 2-checkpoints "pass$p" "PMU_PASS=$p" $SLAM
  done 2>&1 | tee "$OUT/2-checkpoints/detail.txt"
fi

conditions_after >> "$OUT/system.txt" 2>&1
keep_code "$OUT"
rm -f "$OUT/pmurun"
echo "saved in $OUT"
