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
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                if x2 > x1 and y2 > y1:
                    res.append((x1, y1, x2 - x1, y2 - y1, conf))
        return res


class YuNetDetector:
    """Обнаружение лиц без идентификации личности."""
    name = "YuNet face"

    def __init__(self):
        path = os.path.join(os.path.dirname(__file__), '..', C.MODELS_DIR, C.YUNET_MODEL)
        if not os.path.isfile(path):
            raise FileNotFoundError("Нет YuNet. Выполните bash tools/download_models.sh face")
        if tuple(map(int, cv2.__version__.split('.')[:2])) < (4, 8):
            raise RuntimeError("YuNet требует OpenCV >= 4.8. Запустите bash tools/install.sh и используйте .venv/bin/python")
        self.net = cv2.FaceDetectorYN.create(path, '', (C.PROC_W, C.PROC_H), C.FACE_CONF, C.FACE_NMS, 5000)

    def detect(self, frame):
        h, w = frame.shape[:2]
        self.net.setInputSize((w, h))
        _, faces = self.net.detect(frame)
        result = []
        if faces is None:
            return result
        for row in faces:
            if not np.isfinite(row).all():
                continue
            x, y, bw, bh = row[:4]
            x1, y1 = max(0, int(x)), max(0, int(y))
            x2, y2 = min(w, int(x+bw)), min(h, int(y+bh))
            if x2 > x1 and y2 > y1:
                result.append((x1, y1, x2-x1, y2-y1, float(row[14])))
        return result


def make_detector(kind):
    return {'face': YuNetDetector, 'mobilenet': MobileNetSSDDetector, 'hog': HOGDetector}[kind]()
