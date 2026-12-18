"""ЛР №02, самостоятельная работа, вариант 1.
Камера -> детектор человека -> светодиод + поворот серво так, чтобы человек был в центре кадра.
Кнопка: короткое нажатие - пауза/возобновление слежения, длинное (1.5 с) - возврат серво в центр.
"""
import argparse
import threading
import time
import cv2
import config as C
from hardware import Led, Servo, Btn, HAS_GPIO
from detectors import make_detector
import webserver


class LatestFrame:
    """Читает камеру в отдельном потоке и хранит только самый свежий кадр (убирает задержку из-за буфера)."""
    def __init__(self, cap, is_file=False):
        self.cap, self.is_file = cap, is_file
        self.frame, self.ok, self.lock = None, True, threading.Lock()
        self.new = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while self.ok:
            ok, f = self.cap.read()
            if not ok:
                self.ok = False
                break
            with self.lock:
                self.frame = f
            self.new.set()
            if self.is_file:
                time.sleep(1 / 30)

    def read(self):
        self.new.wait(2)
        self.new.clear()
        with self.lock:
            return (self.frame is not None), self.frame


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--detector", choices=["hog", "mobilenet"], default=C.DETECTOR_DEFAULT)
    ap.add_argument("--camera", type=int, default=C.CAMERA_INDEX)
    ap.add_argument("--sim", action="store_true", help="без GPIO (запуск на ПК)")
    ap.add_argument("--show", action="store_true", help="окно OpenCV (нужен монитор)")
    ap.add_argument("--no-web", action="store_true")
    ap.add_argument("--video", help="видеофайл вместо камеры (для отладки)")
    args = ap.parse_args()

    led, servo = Led(sim=args.sim), Servo(sim=args.sim)
    state = {"tracking": True}

    def toggle():
        state["tracking"] = not state["tracking"]
        print("tracking:", state["tracking"])

    def center():
        servo.center(); print("servo -> center")

    btn = Btn(toggle, center, sim=args.sim)
    det = make_detector(args.detector)
    shared = webserver.Shared()
    if not args.no_web:
        webserver.start(shared, C.HTTP_HOST, C.HTTP_PORT)
        print(f"Web: http://<ip-raspberry>:{C.HTTP_PORT}/")

    cap = cv2.VideoCapture(args.video if args.video else args.camera)
    if not args.video:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))   # сжатый поток: меньше нагрузка на USB
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, C.FRAME_W)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, C.FRAME_H)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if not cap.isOpened():
        raise SystemExit("Камера не открылась. Проверьте: ls /dev/video*")

    reader = LatestFrame(cap, is_file=bool(args.video))
    last_seen, fps, t0 = 0.0, 0.0, time.time()
    sign = -1 if C.SERVO_INVERT else 1
    print(f"GPIO: {HAS_GPIO and not args.sim}, детектор: {det.name}. Ctrl+C - выход")
    try:
        while True:
            ok, frame = reader.read()
            if not ok:
                if not reader.ok:
                    break
                continue
            frame = frame.copy()
            small = cv2.resize(frame, (C.PROC_W, C.PROC_H))
            boxes = det.detect(small)
            sx = frame.shape[1] / C.PROC_W
            person = len(boxes) > 0
            if person:
                last_seen = time.time()
                x, y, w, h, conf = max(boxes, key=lambda b: b[2] * b[3])   # самый крупный
                cx = x + w / 2
                err = (cx - C.PROC_W / 2) / (C.PROC_W / 2)                 # -1..1
                if state["tracking"] and abs(err) > C.DEADZONE:
                    servo.set_angle(servo.angle + sign * C.KP_DEG * err)
                cv2.rectangle(frame, (int(x * sx), int(y * sx)),
                              (int((x + w) * sx), int((y + h) * sx)), (0, 255, 0), 2)
                cv2.putText(frame, f"person {conf:.2f}", (int(x * sx), int(y * sx) - 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            led.set(last_seen > 0 and time.time() - last_seen < C.LOST_TIMEOUT)
            servo.relax()

            dt = max(time.time() - t0, 1e-6); t0 = time.time()
            fps = 0.9 * fps + 0.1 / dt if fps else 1 / dt
            cv2.line(frame, (frame.shape[1] // 2, 0), (frame.shape[1] // 2, frame.shape[0]),
                     (255, 0, 0), 1)
            cv2.putText(frame, f"{det.name} {fps:.1f} FPS servo {servo.angle:.0f}deg "
                        f"{'TRACK' if state['tracking'] else 'PAUSE'}", (5, 20),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)
            shared.update(frame, {"person": person, "led": led.state, "angle": round(servo.angle, 1),
                                  "tracking": state["tracking"], "fps": round(fps, 1),
                                  "detector": det.name})
            with shared.lock:
                cmds, shared.commands = shared.commands, []
            for c in cmds:                      # команды, пришедшие по сети
                if c.get("tracking") in ("0", "1"):
                    state["tracking"] = c["tracking"] == "1"
                if c.get("center") == "1":
                    center()
            if args.show:
                cv2.imshow("tracker", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        reader.ok = False; led.set(False); servo.center(); time.sleep(0.4); servo.close()


if __name__ == "__main__":
    main()
