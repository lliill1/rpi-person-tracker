"""Фильтр цели и регулятор, независимые от GPIO и частоты кадров."""
import config as C

class Tracker:
    def __init__(self):
        self.reset()

    def reset(self):
        self.cx = None
        self.hits = 0
        self.last_seen = None
        self.last_move = float('-inf')
        self.moving = False
        self.fresh_after_move = False
        self.before_move = None
        self.wrong_count = 0
        self.blocked = False

    def present(self, now):
        return self.last_seen is not None and now - self.last_seen < C.LOST_TIMEOUT

    def observe(self, boxes, width, now):
        if not boxes:
            self.hits = 0
            if not self.present(now):
                self.cx = None
                self.moving = False
            return None
        # Пока цель видна, предпочтение ближайшей к прежнему положению.
        if self.cx is None or (self.last_seen is not None and not self.present(now)):
            box = max(boxes, key=lambda b: b[2]*b[3])
            self.hits = 0
            self.cx = None
            if not self.present(now): self.last_seen = None
        else:
            box = min(boxes, key=lambda b: abs((b[0]+b[2]/2)/width-self.cx))
        cx = (box[0]+box[2]/2)/width
        if self.fresh_after_move and self.before_move is not None:
            # A stationary target should approach the center after a correction.
            old = abs(self.before_move - .5)
            if abs(cx - .5) > old + .012:
                self.wrong_count += 1
            else:
                self.wrong_count = 0
            if self.wrong_count >= 3:
                self.blocked = True
        self.cx = cx if self.cx is None or self.fresh_after_move else C.SMOOTH_ALPHA*cx+(1-C.SMOOTH_ALPHA)*self.cx
        self.fresh_after_move = False
        self.hits += 1
        if self.hits >= C.CONFIRM_FRAMES or self.present(now):
            self.last_seen = now
        return box

    def step(self, now):
        if self.blocked or self.cx is None or self.hits < C.CONFIRM_FRAMES or not self.present(now):
            return 0
        err = 2*self.cx-1
        if abs(err) <= C.DEADZONE:
            self.moving = False
        elif abs(err) >= C.MOVE_START:
            self.moving = True
        if not self.moving or now-self.last_move < C.MOVE_INTERVAL:
            return 0
        step = max(-C.MAX_STEP, min(C.MAX_STEP, C.MOVE_GAIN*err))
        if abs(step) < C.MIN_STEP: return 0
        return -step if C.SERVO_INVERT else step

    def moved(self, now):
        self.last_move = now
        self.before_move = self.cx
        # Сохраняем координату для выбора прежней цели, но сбрасываем сглаживание.
        self.fresh_after_move = True
        self.hits = 0
