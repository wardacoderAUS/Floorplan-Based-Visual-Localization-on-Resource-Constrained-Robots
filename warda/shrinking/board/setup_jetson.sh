#!/usr/bin/env bash
# One-time setup on the Jetson Orin Nano (JetPack 6.x, TensorRT 10). Uses the system TensorRT.
set -euo pipefail
cd "$(dirname "$0")"
TRTEXEC="$(command -v trtexec || echo /usr/src/tensorrt/bin/trtexec)"
[ -x "$TRTEXEC" ] || { echo "trtexec not found: install with 'sudo apt install tensorrt' (JetPack)"; exit 1; }
sudo apt-get update -y
sudo apt-get install -y python3-venv python3-numpy python3-opencv util-linux
python3 -m venv --system-site-packages venv
./venv/bin/python -c "import numpy, cv2; print('numpy', numpy.__version__, '| opencv', cv2.__version__)"
"$TRTEXEC" --help 2>&1 | head -1
cat /etc/nv_tegra_release 2>/dev/null | head -1 || true
sudo nvpmodel -q || true
echo "Jetson ready. Next: ./run_jetson.sh DEPLOY_FOLDER"
