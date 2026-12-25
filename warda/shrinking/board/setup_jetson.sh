#!/usr/bin/env bash
# One-time setup on a Jetson. Uses the TensorRT and OpenCV that come with JetPack.
# Jetson Nano: JetPack 4.6.x (TensorRT 8.2, Python 3.6). Orin Nano: JetPack 6.x (TensorRT 10).
set -euo pipefail
cd "$(dirname "$0")"
TRTEXEC="$(command -v trtexec || echo /usr/src/tensorrt/bin/trtexec)"
sudo apt-get update -y
[ -x "$TRTEXEC" ] || sudo apt-get install -y tensorrt libnvinfer-bin || true
[ -x "$TRTEXEC" ] || { echo "trtexec not found in /usr/src/tensorrt/bin. Install JetPack's TensorRT, then run this again."; exit 1; }
sudo apt-get install -y python3-venv python3-numpy util-linux
# JetPack brings its own OpenCV; Ubuntu's would replace it, so install that only if there is none
python3 -c "import cv2" 2>/dev/null || sudo apt-get install -y python3-opencv
python3 -m venv --system-site-packages venv
./venv/bin/python -c "import sys, numpy, cv2; print('python', sys.version.split()[0], '| numpy', numpy.__version__, '| opencv', cv2.__version__)"
echo "board:    $(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo unknown)"
echo "system:   $(head -1 /etc/nv_tegra_release 2>/dev/null || echo unknown)"
echo "tensorrt: $(dpkg-query -W -f='${Version}' tensorrt 2>/dev/null || echo unknown)"
free -m | awk '/^Mem/ {print "memory:   " $2 " MB"} /^Swap/ {print "swap:     " $2 " MB"}'
sudo nvpmodel -q || true
echo "Jetson ready. Send the lines above to Claude, then: ./run_jetson.sh DEPLOY_FOLDER"
