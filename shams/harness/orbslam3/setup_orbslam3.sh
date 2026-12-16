#!/usr/bin/env bash
# setup_orbslam3.sh - install and build ORB-SLAM3 with the harness checkpoints
# (Raspberry Pi 5 with Raspberry Pi OS 64-bit, or Jetson Orin Nano with JetPack / Ubuntu 22.04).
#
#   usage:  bash orbslam3/setup_orbslam3.sh [jobs]      (from shams/harness; jobs default 2)
#
# Builds in ~/orbslam3/: Pangolin v0.8, then ORB_SLAM3 patched by patch_orbslam3.py.
# The checkpoints can be switched off at run time with PMU_OFF=1, so ONE build serves both
# experiments (program unchanged under pmurun, and program with checkpoints).
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
JOBS=${1:-2}                       # Pi 5 (4-8 GB): 2 avoids running out of memory
ROOT=$HOME/orbslam3; mkdir -p "$ROOT"; cd "$ROOT"

# 1. libraries
sudo apt-get update
sudo apt-get install -y build-essential cmake git pkg-config libeigen3-dev libopencv-dev \
    libboost-serialization-dev libssl-dev libglew-dev libepoxy-dev python3 unzip
# a swap file helps the Pi build (g2o and ORB-SLAM3 need a lot of memory)
if [ "$(free -m | awk '/Mem:/{print $2}')" -lt 9000 ] && ! swapon --show | grep -q orbswap; then
  sudo fallocate -l 4G /orbswap && sudo chmod 600 /orbswap && sudo mkswap /orbswap && sudo swapon /orbswap || true
fi

# 2. Pangolin (ORB-SLAM3 needs it to build, even with the viewer off)
if [ ! -d Pangolin ]; then git clone --depth 1 -b v0.8 https://github.com/stevenlovegrove/Pangolin.git; fi
cmake -S Pangolin -B Pangolin/build -DCMAKE_BUILD_TYPE=Release -DBUILD_EXAMPLES=OFF -DBUILD_TESTS=OFF
cmake --build Pangolin/build -j"$JOBS"
sudo cmake --install Pangolin/build && sudo ldconfig

# 3. ORB-SLAM3, record the exact version, add the checkpoints
if [ ! -d ORB_SLAM3 ]; then git clone https://github.com/UZ-SLAMLab/ORB_SLAM3.git; fi
git -C ORB_SLAM3 rev-parse HEAD > ORB_SLAM3/VERSION_USED.txt
python3 "$HERE/patch_orbslam3.py" ORB_SLAM3 "$HERE/../pmu_harness"

# 4. build (build.sh uses unlimited "make -j": limit it)
cd ORB_SLAM3
sed -i "s/make -j[0-9]*$/make -j$JOBS/" build.sh
bash build.sh
ls -l Examples/Monocular/mono_euroc && echo "ORB-SLAM3 ready in $ROOT/ORB_SLAM3"
