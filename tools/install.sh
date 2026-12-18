#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
sudo apt update
sudo apt install -y python3-opencv python3-numpy python3-gpiozero python3-psutil python3-lgpio python3-venv v4l-utils curl
if ! python3 -c 'import cv2; assert tuple(map(int,cv2.__version__.split(".")[:2])) >= (4,8)'; then
 python3 -m venv --system-site-packages .venv
 .venv/bin/python -m pip install 'opencv-python>=4.8,<5' 'numpy<2'
 echo 'Use: .venv/bin/python src/main.py --show --no-web'
else
 echo 'Use: python3 src/main.py --show --no-web'
fi
bash tools/download_models.sh face
