"""Камера, распознавание, LED и плавное управление сервоприводом."""
import argparse
import os
import queue
import time
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
import cv2
import config as C
from hardware import Led, Servo, Btn, HAS_GPIO
from detectors import make_detector
from tracking import Tracker
from motion import Motion
import webserver

class LatestFrame:
    """Single-thread capture; each frame belongs exclusively to the main loop."""
    def __init__(self, cap, is_file=False):
        self.cap = cap
        self.running = True
        self.seq = 0
        self.failures = 0
        self.is_file = is_file

    def read(self, after):
        ok, frame = self.cap.read()
        if not ok or frame is None:
            self.failures += 1
            if self.is_file or self.failures >= 15:
                self.running = False
            time.sleep(.04)
            return None
        self.failures = 0
        self.seq += 1
        return self.seq, time.monotonic(), frame.copy(order='C')

    def close(self):
        self.running = False
        self.cap.release()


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
    ap.add_argument('--no-gpio', action='store_true', help='detector without any physical GPIO')
    ap.add_argument('--no-servo', action='store_true', help='распознавание и LED без движения')
    ap.add_argument('--invert-servo', action='store_true', help='reverse configured direction')
    ap.add_argument('--relax-servo', action='store_true', help='release PWM between corrections')
    ap.add_argument('--servo-speed', type=float, default=C.SERVO_SPEED, help='trajectory speed in degrees/sec')
    ap.add_argument('--max-step', type=float, default=C.MAX_STEP, help='maximum total correction in degrees')
    ap.add_argument('--hold-servo', action='store_true', help='keep PWM active at rest (only if needed)')
    ap.add_argument('--servo-test', action='store_true', help='fixed angle test without camera')
    ap.add_argument('--pwm-chip', help='explicit RP1 PWM0 sysfs path, e.g. /sys/class/pwm/pwmchip2')
    ap.add_argument("--width", type=int, default=C.FRAME_W)
    ap.add_argument("--height", type=int, default=C.FRAME_H)
    args = ap.parse_args()
    if not 5 <= args.servo_speed <= 60 or not 2 <= args.max_step <= 20:
        ap.error("servo-speed must be 5..60, max-step 2..20")
    C.MAX_STEP = args.max_step
    if args.hold_servo: C.SERVO_RELAX = False
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    print("Tracker: smooth-motion v7 | Video pipeline: synchronous, OpenCV threads=1, OpenCL disabled", flush=True)
    if args.invert_servo: C.SERVO_INVERT = not C.SERVO_INVERT
    if args.relax_servo: C.SERVO_RELAX = True
    if args.pwm_chip: C.PWM_CHIP = args.pwm_chip
    if args.servo_test:
        if not HAS_GPIO and not args.sim: raise SystemExit('GPIO unavailable')
        servo = Servo(sim=args.sim)
        try:
            motion = Motion(servo, args.servo_speed)
            for angle in (90, 105, 90, 75, 90):
                motion.start(angle, time.monotonic(), manual=True)
                while motion.active:
                    motion.tick(time.monotonic()); time.sleep(.01)
                print(f'HOLD {angle} deg', flush=True)
                end = time.monotonic() + 2
                while time.monotonic() < end:
                    servo.relax(); time.sleep(.05)
        finally: servo.close()
        return
    sim = args.sim or args.camera_only or args.no_gpio or bool(args.video)
    if not sim and not HAS_GPIO:
        raise SystemExit('GPIO недоступен. Проверьте gpiozero/lgpio или используйте --sim.')
    det = None if args.camera_only else make_detector(args.detector)
    cap = cv2.VideoCapture(args.video) if args.video else cv2.VideoCapture(args.camera, cv2.CAP_V4L2)
    if not cap.isOpened():
        raise SystemExit('Камера не открылась: v4l2-ctl --list-devices')
    if not args.video:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*args.format))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
        cap.set(cv2.CAP_PROP_FPS, args.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
        print('Camera:', ''.join(chr((fourcc >> (8*i)) & 255) for i in range(4)),
              cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT), cap.get(cv2.CAP_PROP_FPS))
    led = servo = btn = reader = server = motion = None
    commands = queue.SimpleQueue()
    tracker = Tracker()
    tracking = not args.no_servo and not args.camera_only and not args.no_gpio
    shared = webserver.Shared()
    generation = 0
    try:
        if not args.camera_only:
            led = Led(sim=sim)
            if not args.no_servo and not args.no_gpio:
                servo = Servo(sim=sim)
                motion = Motion(servo, args.servo_speed)
            btn = Btn(lambda: commands.put({'toggle':'1'}), lambda: commands.put({'center':'1'}), sim=sim)
        if not args.no_web:
            server = webserver.start(shared, C.HTTP_HOST, C.HTTP_PORT)
            print(f'Web: http://<ip-raspberry>:{C.HTTP_PORT}/')
        reader = LatestFrame(cap, bool(args.video))
        seq, fps, prev, last_detect, settled = 0, 0., time.monotonic(), float('-inf'), 0.
        if servo:
            settled = time.monotonic() + C.SETTLE_TIME
        box = None
        while True:
            with shared.lock:
                pending, shared.commands = shared.commands, []
            while not commands.empty():
                pending.append(commands.get())
            for cmd in pending:
                if cmd.get('toggle') == '1' or cmd.get('tracking') in ('0','1'):
                    tracking = servo is not None and (not tracking if cmd.get('toggle') == '1' else cmd['tracking']=='1')
                    if motion and motion.active:
                        motion.stop()
                        settled = time.monotonic()+C.SETTLE_TIME
                    generation += 1
                    box = None
                    tracker.reset()
                if cmd.get('center') == '1' and servo:
                    motion.stop()
                    motion.start(C.SERVO_CENTER, time.monotonic(), manual=True)
                    tracking = False
                    generation += 1
                    box = None
                    tracker.reset()
                    settled = time.monotonic()+.5
                    box = None
            item = reader.read(seq)
            now = time.monotonic()
            if item is None:
                if motion:
                    # No valid video: cancel automatic motion; allow manual centering.
                    if motion.active and not motion.manual:
                        motion.stop()
                        settled = now+C.SETTLE_TIME
                    if motion.tick(now): settled = now+C.SETTLE_TIME
                if led: led.set(tracker.present(now))
                if not reader.running: break
                if args.show and cv2.waitKey(1)&255 == ord('q'): break
                continue
            seq, captured, frame = item
            frame = frame.copy()
            stamp, epoch, boxes = 0, -1, []
            if det and now-last_detect >= C.DETECT_INTERVAL:
                small = cv2.resize(frame, (C.PROC_W, C.PROC_H)).copy(order='C')
                last_detect = now
                boxes = det.detect(small)
                stamp, epoch = captured, generation
                now = time.monotonic()
            if det and epoch == generation and now-stamp < .8:
                old_direction, old_blocked, old_lost = tracker.direction, tracker.blocked, tracker.lost
                in_motion = (motion is not None and motion.active) or stamp < settled
                box = tracker.observe(boxes, C.PROC_W, now, settling=in_motion)
                if tracking and not in_motion:
                    if tracker.lost and not old_lost:
                        print('SEARCHING: target temporarily lost; servo holding.', flush=True)
                    elif old_lost and not tracker.lost:
                        print('REACQUIRED: confirming target.', flush=True)
                    if old_direction != tracker.direction:
                        print('DIRECTION: reversed automatically after repeated worsening.', flush=True)
                    if tracker.blocked and not old_blocked:
                        print('CHECK DIR: repeated worsening after reversal; detection continues. R resets.', flush=True)
                if tracking and servo and not in_motion and now-stamp < .8:
                    step = tracker.step(now)
                    if step:
                        old = servo.angle
                        if motion.start(old+step, now):
                            tracker.moved(now)
                            print(f'MOVE {old:.1f} -> {motion.target:.1f} deg, error={(tracker.cx-.5)*100:+.1f}% width', flush=True)
            present = tracker.present(time.monotonic())
            if led: led.set(present)
            if motion:
                tick_now = time.monotonic()
                if (motion.active and not motion.manual and
                        tracker.motion_seen is not None and
                        tick_now-tracker.motion_seen > C.MOTION_LOST_TIMEOUT):
                    motion.stop()
                    settled = tick_now+C.SETTLE_TIME
                    print('SEARCHING: face lost during movement; stopped trajectory.', flush=True)
                if motion.tick(tick_now):
                    settled = tick_now+C.SETTLE_TIME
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
                cv2.putText(frame,f'{det.name} {fps:.1f} FPS {servo.angle if servo else 0:.0f}deg '+('PAUSE' if not tracking else 'CHECK DIR' if tracker.blocked else 'MOVING' if motion and motion.active else 'SETTLING' if now < settled else 'SEARCHING' if tracker.lost or tracker.target is None else 'CONFIRM' if tracker.hits < C.CONFIRM_FRAMES else 'TRACK'),(5,20),cv2.FONT_HERSHEY_SIMPLEX,.55,(0,255,255),2)
            if server:
                shared.update(frame,dict(person=present if args.detector != "face" else False,face=present if args.detector == "face" else False,led=led.state if led else False,angle=round(servo.angle,1) if servo else None,tracking=tracking and not tracker.blocked,searching=tracker.lost or tracker.target is None,direction=tracker.direction,fps=round(fps,1),detector=det.name if det else 'camera'))
            if args.show:
                cv2.imshow('tracker',frame)
                key = cv2.waitKey(1)&255
                if key == ord('q'): break
                if key == ord('s'):
                    cv2.imwrite('frame_debug.png', frame)
                    print('Saved frame_debug.png', flush=True)
                if key == ord('r'): commands.put({'tracking':'1'})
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
