#!/usr/bin/env bash
# One-time setup on the Raspberry Pi 5 (64-bit Raspberry Pi OS). Creates ./venv.
set -euo pipefail
cd "$(dirname "$0")"
sudo apt-get update -y
sudo apt-get install -y python3-venv python3-dev util-linux
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install numpy opencv-python-headless onnxruntime
./venv/bin/python -c "import onnxruntime, cv2, numpy; print('onnxruntime', onnxruntime.__version__, '| opencv', cv2.__version__)"
echo "Pi 5 ready. Next: ./run_pi5.sh DEPLOY_FOLDER"
