#!/usr/bin/env bash
# Скачивает MobileNet-SSD (Caffe) в ./models (запускать из корня репозитория)
set -e
mkdir -p models && cd models
BASE=https://raw.githubusercontent.com/chuanqi305/MobileNet-SSD/master
[ -f MobileNetSSD_deploy.prototxt ] || curl -fL -o MobileNetSSD_deploy.prototxt $BASE/deploy.prototxt
[ -f MobileNetSSD_deploy.caffemodel ] || curl -fL -o MobileNetSSD_deploy.caffemodel $BASE/mobilenet_iter_73000.caffemodel
ls -lh
