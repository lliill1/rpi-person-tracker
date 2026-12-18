"""Non-blocking, bounded servo trajectory; no camera buffers or GPIO threads."""
import config as C


class Motion:
    def __init__(self, servo, speed=None):
        self.servo = servo
        self.speed = C.SERVO_SPEED if speed is None else speed
        self.target = None
        self.last = 0.0
        self.manual = False

    @property
    def active(self):
        return self.target is not None

    def start(self, angle, now, manual=False):
        angle = max(C.SERVO_MIN_ANGLE, min(C.SERVO_MAX_ANGLE, angle))
        if abs(angle-self.servo.angle) < .3:
            return False
        self.target, self.last, self.manual = angle, now, manual
        return True

    def stop(self):
        self.target = None
        self.manual = False

    def tick(self, now):
        """Return True once a trajectory completes. Never detach mid-movement."""
        if not self.active:
            self.servo.relax()
            return False
        dt = now-self.last
        if dt < C.SERVO_UPDATE_INTERVAL:
            return False
        delta = self.target-self.servo.angle
        amount = min(abs(delta), self.speed*dt, C.SERVO_MAX_INCREMENT)
        # Avoid leaving a sub-deadband remainder at the end of a trajectory.
        if 0 < abs(delta)-amount < .3:
            amount = abs(delta) if abs(delta)<=min(self.speed*dt, C.SERVO_MAX_INCREMENT) else abs(delta)/2
        self.servo.set_angle(self.servo.angle + (amount if delta>0 else -amount))
        self.last = now
        if abs(self.target-self.servo.angle) < .3:
            self.stop()
            return True
        return False
