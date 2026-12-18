#!/usr/bin/env bash
# Установка зависимостей на Raspberry Pi OS (запускать из корня репозитория)
set -e
sudo apt update
sudo apt install -y python3-opencv python3-numpy python3-gpiozero python3-psutil \
     pigpio python3-pigpio v4l-utils htop curl
sudo systemctl enable --now pigpiod || echo "pigpiod недоступен (Pi 5?) - будет использован lgpio"
python3 -c "import cv2; print('OpenCV', cv2.__version__)"
bash tools/download_models.sh
