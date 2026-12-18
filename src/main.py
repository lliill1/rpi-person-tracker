"""Камера, распознавание, LED и плавное управление сервоприводом."""
import argparse
import queue
import threading
import time
import cv2
import config as C
from hardware import Led, Servo, Btn, HAS_GPIO
from detectors import make_detector
from tracking import Tracker
import webserver

class LatestFrame:
    def __init__(self, cap, is_file=False):
        self.cap, self.is_file = cap, is_file
        self.cv = threading.Condition()
        self.running = True
        self.item = None
        self.seq = 0
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        failures = 0
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        delay = 1 / (fps if 1 <= fps <= 120 else 30)
        try:
            while self.running:
                ok, frame = self.cap.read()
                if not ok or frame is None:
                    failures += 1
                    if self.is_file or failures >= 15:
                        break
                    time.sleep(.04)
                    continue
                failures = 0
                with self.cv:
                    self.seq += 1
                    self.item = (self.seq, time.monotonic(), frame.copy())
                    self.cv.notify_all()
                if self.is_file:
                    time.sleep(delay)
        finally:
            with self.cv:
                self.running = False
                self.cv.notify_all()
            self.cap.release()

    def read(self, after):
        with self.cv:
            self.cv.wait_for(lambda: self.seq > after or not self.running, timeout=.2)
            return self.item if self.seq > after else None

    def close(self):
        self.running = False
        self.thread.join(timeout=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--detector', choices=['face','hog','mobilenet'], default=C.DETECTOR_DEFAULT)
    ap.add_argument('--camera', type=int, default=C.CAMERA_INDEX)
    ap.add_argument('--format', choices=['YUYV','MJPG'], default=C.CAMERA_FORMAT)
    ap.add_argument('--fps', type=int, default=C.CAMERA_FPS)
    ap.add_argument('--sim', action='store_true')
    ap.add_argument('--show', action='store_true')
    ap.add_argument('--no-web', action='store_true')
    ap.add_argument('--video')
    ap.add_argument('--camera-only', action='store_true', help='без GPIO и детектора')
    ap.add_argument('--no-servo', action='store_true', help='распознавание и LED без движения')
    ap.add_argument('--invert-servo', action='store_true', help='reverse configured direction')
    ap.add_argument('--relax-servo', action='store_true', help='release PWM between corrections')
    ap.add_argument('--servo-test', action='store_true', help='fixed angle test without camera')
    ap.add_argument('--pwm-chip', help='explicit RP1 PWM0 sysfs path, e.g. /sys/class/pwm/pwmchip2')
    args = ap.parse_args()
    if args.invert_servo: C.SERVO_INVERT = not C.SERVO_INVERT
    if args.relax_servo: C.SERVO_RELAX = True
    if args.pwm_chip: C.PWM_CHIP = args.pwm_chip
    if args.servo_test:
        if not HAS_GPIO and not args.sim: raise SystemExit('GPIO unavailable')
        servo = Servo(sim=args.sim)
        try:
            for angle in (90, 95, 90, 85, 90):
                servo.set_angle(angle)
                print(f'HOLD {angle} deg', flush=True)
                end = time.monotonic() + 4
                while time.monotonic() < end:
                    servo.relax(); time.sleep(.05)
        finally: servo.close()
        return
    sim = args.sim or args.camera_only or bool(args.video)
    if not sim and not HAS_GPIO:
        raise SystemExit('GPIO недоступен. Проверьте gpiozero/lgpio или используйте --sim.')
    det = None if args.camera_only else make_detector(args.detector)
    cap = cv2.VideoCapture(args.video) if args.video else cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
    if not cap.isOpened():
        raise SystemExit('Камера не открылась: v4l2-ctl --list-devices')
    if not args.video:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*args.format))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, C.FRAME_W)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, C.FRAME_H)
        cap.set(cv2.CAP_PROP_FPS, args.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
        print('Camera:', ''.join(chr((fourcc >> (8*i)) & 255) for i in range(4)),
              cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT), cap.get(cv2.CAP_PROP_FPS))
    led = servo = btn = reader = server = None
    commands = queue.SimpleQueue()
    tracker = Tracker()
    tracking = not args.no_servo and not args.camera_only
    shared = webserver.Shared()
    try:
        if not args.camera_only:
            led = Led(sim=sim)
            if not args.no_servo:
                servo = Servo(sim=sim)
            btn = Btn(lambda: commands.put({'toggle':'1'}), lambda: commands.put({'center':'1'}), sim=sim)
        if not args.no_web:
            server = webserver.start(shared, C.HTTP_HOST, C.HTTP_PORT)
            print(f'Web: http://<ip-raspberry>:{C.HTTP_PORT}/')
        reader = LatestFrame(cap, bool(args.video))
        seq, fps, prev, last_detect, settled = 0, 0., time.monotonic(), float('-inf'), 0.
        box = None
        while True:
            with shared.lock:
                pending, shared.commands = shared.commands, []
            while not commands.empty():
                pending.append(commands.get())
            for cmd in pending:
                if cmd.get('toggle') == '1' or cmd.get('tracking') in ('0','1'):
                    tracking = servo is not None and (not tracking if cmd.get('toggle') == '1' else cmd['tracking']=='1')
                    tracker.reset()
                if cmd.get('center') == '1' and servo:
                    servo.center()
                    tracking = False
                    tracker.reset()
                    settled = time.monotonic()+.5
                    box = None
            item = reader.read(seq)
            now = time.monotonic()
            if item is None:
                if led: led.set(tracker.present(now))
                if not reader.running: break
                if args.show and cv2.waitKey(1)&255 == ord('q'): break
                continue
            seq, captured, frame = item
            frame = frame.copy()
            if det and captured >= settled and now-captured < .5 and now-last_detect >= C.DETECT_INTERVAL:
                small = cv2.resize(frame, (C.PROC_W,C.PROC_H))
                boxes = det.detect(small)
                now = time.monotonic()
                last_detect = now
                box = tracker.observe(boxes, C.PROC_W, now)
                if tracking and tracker.blocked:
                    tracking = False
                    print('STOP: target moving away from center. Check --invert-servo with stationary face.', flush=True)
                if tracking and servo and now-captured < .5:
                    step = tracker.step(now)
                    if step:
                        old = servo.angle
                        servo.set_angle(old+step)
                        if servo.angle != old:
                            tracker.moved(time.monotonic())
                            settled = time.monotonic()+C.SETTLE_TIME
                            box = None
            present = tracker.present(time.monotonic())
            if led: led.set(present)
            if servo: servo.relax()
            if box and present:
                x,y,w,h,conf = box
                sx,sy = frame.shape[1]/C.PROC_W,frame.shape[0]/C.PROC_H
                cv2.rectangle(frame,(int(x*sx),int(y*sy)),(int((x+w)*sx),int((y+h)*sy)),(0,255,0),2)
                cv2.putText(frame, f'{"Face" if args.detector == "face" else "Person"} {conf:.2f}', (int(x*sx),max(15,int(y*sy)-5)),cv2.FONT_HERSHEY_SIMPLEX,.5,(0,255,0),1)
            now = time.monotonic()
            instant = 1/max(now-prev,1e-6); prev = now
            fps = .9*fps+.1*instant if fps else instant
            if not args.camera_only:
                mid = frame.shape[1]//2
                cv2.line(frame,(mid,0),(mid,frame.shape[0]-1),(255,0,0),1)
                cv2.putText(frame,f'{det.name} {fps:.1f} FPS {servo.angle if servo else 0:.0f}deg '+('CHECK DIR' if tracker.blocked else ('TRACK' if tracking else 'PAUSE')),(5,20),cv2.FONT_HERSHEY_SIMPLEX,.55,(0,255,255),2)
            if server:
                shared.update(frame,dict(person=present if args.detector != "face" else False,face=present if args.detector == "face" else False,led=led.state if led else False,angle=round(servo.angle,1) if servo else None,tracking=tracking,fps=round(fps,1),detector=det.name if det else 'camera'))
            if args.show:
                cv2.imshow('tracker',frame)
                if cv2.waitKey(1)&255 == ord('q'): break
    except KeyboardInterrupt:
        pass
    finally:
        if btn: btn.close()
        if led: led.set(False); led.close()
        if servo: servo.close()
        if reader: reader.close()
        else: cap.release()
        if server: server.shutdown(); server.server_close()
        if args.show: cv2.destroyAllWindows()

if __name__ == '__main__':
    main()
