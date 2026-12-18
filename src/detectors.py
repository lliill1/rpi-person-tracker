"""Детекторы людей. Каждый возвращает список (x, y, w, h, conf) в координатах входного кадра."""
import os
import cv2
import numpy as np
import config as C


class HOGDetector:
    """Классический HOG + линейный SVM (встроен в OpenCV, модель скачивать не нужно)."""
    name = "HOG+SVM"

    def __init__(self):
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def detect(self, frame):
        rects, weights = self.hog.detectMultiScale(
            frame, winStride=(8, 8), padding=(8, 8), scale=1.05)
        return [(int(x), int(y), int(w), int(h), float(s))
                for (x, y, w, h), s in zip(rects, np.ravel(weights))]


class MobileNetSSDDetector:
    """MobileNet-SSD (Caffe, 20 классов VOC), запуск через cv2.dnn. Нужен только класс person."""
    name = "MobileNet-SSD"
    PERSON_ID = 15

    def __init__(self, conf=C.MOBILENET_CONF):
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", C.MODELS_DIR)
        proto = os.path.join(base, C.MOBILENET_PROTO)
        model = os.path.join(base, C.MOBILENET_MODEL)
        if not (os.path.exists(proto) and os.path.exists(model)):
            raise FileNotFoundError("Нет модели. Выполните: bash tools/download_models.sh")
        self.net = cv2.dnn.readNetFromCaffe(proto, model)
        self.conf = conf

    def detect(self, frame):
        h, w = frame.shape[:2]
        blob = cv2.dnn.blobFromImage(cv2.resize(frame, (300, 300)), 0.007843,
                                     (300, 300), 127.5)
        self.net.setInput(blob)
        out = self.net.forward()
        res = []
        for i in range(out.shape[2]):
            cls, conf = int(out[0, 0, i, 1]), float(out[0, 0, i, 2])
            if cls == self.PERSON_ID and conf >= self.conf:
                x1, y1, x2, y2 = (out[0, 0, i, 3:7] * np.array([w, h, w, h])).astype(int)
                res.append((x1, y1, x2 - x1, y2 - y1, conf))
        return res


def make_detector(kind):
    return MobileNetSSDDetector() if kind == "mobilenet" else HOGDetector()
