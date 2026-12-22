#!/usr/bin/env bash
# update_harness.sh - after a change in pmu_harness/, put the new pmu.c and pmu.h into the ORB-SLAM3
# that setup_orbslam3.sh built, and build only what depends on them (a few minutes, not an hour).
#
#   usage:  bash orbslam3/update_harness.sh [jobs]       (from shams/harness; jobs default 2)
#
# The checkpoints call the harness through pmu.h; the sources that include it are compiled again,
# the rest of ORB-SLAM3 is kept, and the library and mono_euroc are linked again.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
ORB=$HOME/orbslam3/ORB_SLAM3
[ -d "$ORB/build" ] || { echo "no $ORB/build: run setup_orbslam3.sh first"; exit 1; }
cp "$HERE/../pmu_harness/pmu.c" "$HERE/../pmu_harness/pmu.h" "$ORB/pmu/"
cmake --build "$ORB/build" --target mono_euroc -- -j"${1:-2}"
cmp "$ORB/pmu/pmu.c" "$HERE/../pmu_harness/pmu.c" && echo "ORB-SLAM3 now uses this version of the harness"
