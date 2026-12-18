#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
cd models
fetch() {
  if [ ! -s "$1" ] || head -c 100 "$1" | grep -q 'git-lfs.github.com'; then
    curl -fL --retry 3 -o "$1.tmp" "$2"
    if head -c 100 "$1.tmp" | grep -q 'git-lfs.github.com'; then rm -f "$1.tmp"; return 1; fi
    mv "$1.tmp" "$1"
  fi
}
case "${1:-face}" in
 face|all) fetch face_detection_yunet_2023mar.onnx https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx ;;
 mobilenet) ;;
 *) echo 'Usage: download_models.sh [face|mobilenet|all]'; exit 2;;
esac
if [[ ${1:-face} == mobilenet || ${1:-face} == all ]]; then
 BASE=https://raw.githubusercontent.com/chuanqi305/MobileNet-SSD/master
 fetch MobileNetSSD_deploy.prototxt "$BASE/deploy.prototxt"
 fetch MobileNetSSD_deploy.caffemodel "$BASE/mobilenet_iter_73000.caffemodel"
fi
ls -lh
