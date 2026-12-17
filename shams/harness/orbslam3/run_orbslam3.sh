#!/usr/bin/env bash
# run_orbslam3.sh - profile ORB-SLAM3 (monocular, EuRoC MH_01_easy) with the harness.
#
#   usage:  bash orbslam3/run_orbslam3.sh <board-name> <path to MH_01_easy> [runs]
#   e.g.:   OUT=experiments/04-raspberry-pi-5-orbslam3 \
#           bash orbslam3/run_orbslam3.sh raspberry-pi-5 ~/datasets/MH_01_easy 3
#
# Saves in $OUT (default experiments/<date>-<board>-orbslam3/):
#   system.txt                 the machine and its settings (same as run_linux.sh)
#   1-whole-program/           ORB-SLAM3 under pmurun, checkpoints OFF: every thread explained
#   2-checkpoints/             ORB-SLAM3 with its checkpoints ON: every function section explained
#   each: output.txt (everything printed), run<i>.csv, trajectory of each run
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=${1:?"board name, e.g. raspberry-pi-5"}
DATA=${2:?"path to the MH_01_easy folder (the one that contains mav0/)"}
RUNS=${3:-3}
ORB=$HOME/orbslam3/ORB_SLAM3
OUT=${OUT:-"$HERE/../experiments/$(date +%Y%m%d-%H%M)-$NAME-orbslam3"}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)      # absolute: each run changes directory
[ -d "$DATA/mav0/cam0/data" ] || { echo "no $DATA/mav0/cam0/data"; exit 1; }

# conditions of the run (system.txt), the same way as run_linux.sh
temps() { cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null | tr '\n' ' '; echo; }
{
  echo "== date"; date; echo "== kernel"; uname -a
  echo "== os"; cat /etc/os-release 2>/dev/null; cat /etc/nv_tegra_release 2>/dev/null
  echo "== cpu"; lscpu 2>/dev/null; echo "== cores"; nproc
  echo "== frequency governor"; cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor 2>/dev/null | sort | uniq -c
  echo "== perf_event_paranoid"; cat /proc/sys/kernel/perf_event_paranoid
  echo "== ORB-SLAM3 commit"; cat "$ORB/VERSION_USED.txt" 2>/dev/null
  echo "== compiler"; gcc --version | head -1
  echo "== dataset"; echo "$DATA"; ls "$DATA/mav0/cam0/data" | wc -l
  echo -n "fingerprint (cam0 + ground truth): "; python3 "$HERE/get_euroc.py" --fingerprint "$DATA"
  echo "== temperatures before (milli-degC)"; temps
} > "$OUT/system.txt" 2>&1

gcc -O2 "$HERE/../pmu_harness/pmu.c" "$HERE/../pmu_harness/pmurun.c" -o "$OUT/pmurun" -pthread -lm || exit 1
SLAM="$ORB/Examples/Monocular/mono_euroc $ORB/Vocabulary/ORBvoc.txt $ORB/Examples/Monocular/EuRoC.yaml $DATA $ORB/Examples/Monocular/EuRoC_TimeStamps/MH01.txt"

run() {                                   # run <folder> <env setting> <command>
  local dir="$OUT/$1" envset="$2"; shift 2; mkdir -p "$dir"
  for i in $(seq 1 "$RUNS"); do
    echo "########## run $i of $RUNS ##########"
    ( cd "$dir" && env $envset PMU_CSV="$dir/run$i.csv" PMU_WHO=0 "$@" )
    for f in CameraTrajectory KeyFrameTrajectory; do       # keep each run's trajectory
      [ -e "$dir/$f.txt" ] && mv "$dir/$f.txt" "$dir/${f}_run$i.txt"
    done
  done 2>&1 | tee "$dir/output.txt"
}
# 1. whole program: pmurun explains each thread (Tracking = the main thread, LocalMapping,
#    LoopClosing, ...); the checkpoints inside are switched off
run 1-whole-program PMU_OFF=1 "$OUT/pmurun" $SLAM
# 2. checkpoints: each function section, per thread (no pmurun: the checkpoints measure)
run 2-checkpoints   PMU_ON=1  $SLAM

echo "== temperatures after (milli-degC)" >> "$OUT/system.txt"; temps >> "$OUT/system.txt"
rm -f "$OUT/pmurun"
echo "saved in $OUT"
