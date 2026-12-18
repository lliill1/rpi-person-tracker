"""Spatial target lock with automatic recovery and motion-aware observations."""
import math
from statistics import median
import config as C


class Tracker:
    def __init__(self):
        self.reset()

    def reset(self):
        self.cx = self.raw_cx = self.target = self.last_seen = self.before_move = None
        self.hits = self.wrong_count = 0
        self.last_move = float('-inf')
        self.moving = self.blocked = self.lost = False
        self.any_seen = None
        self.direction = -1 if C.SERVO_INVERT else 1
        self.direction_reversed = False
        self.pending_samples = []
        self.motion_seen = None

    def present(self, now):
        return self.any_seen is not None and now-self.any_seen < C.LOST_TIMEOUT

    def _match(self, boxes, width, now):
        if self.target is None:
            return max(boxes, key=lambda b: b[2]*b[3], default=None)
        x,y,w,h,_ = self.target
        elapsed = max(0, now-self.last_seen)
        # Allow larger displacement during camera motion or a missed detection,
        # but do not switch to a distant face just because it is the only one.
        recovery = self.lost or self.before_move is not None
        gate = max(18, min(width*.16, w*.8))
        if recovery:
            gate = max(gate, min(width*C.REACQUIRE_MAX_FRACTION,
                                 max(width*.18, w*1.1) + width*.06*elapsed))
        candidates = []
        for b in boxes:
            a,d,u,v,_ = b
            dist = math.hypot(a+u/2-x-w/2, d+v/2-y-h/2)
            ratio = u*v/(w*h)
            lo,hi = (.35,2.8) if recovery else (.50,2.0)
            if dist <= gate and lo <= ratio <= hi:
                score = dist/gate + .35*abs(math.log(ratio))
                candidates.append((score,b))
        candidates.sort(key=lambda c: c[0])
        if not candidates or (len(candidates)>1 and
                candidates[1][0]-candidates[0][0]<C.MATCH_MARGIN):
            return None
        return candidates[0][1]

    def observe(self, boxes, width, now, settling=False):
        if boxes:
            self.any_seen = now
        box = self._match(boxes, width, now)
        # Show live detections and update LED while servo moves, but never
        # update the lock, confirmation counter or direction evidence then.
        if settling:
            # Keep the association anchor current during a longer turn, but
            # never use moving-frame observations for the control error.
            if box is not None:
                self.target = box
                self.last_seen = now
                self.motion_seen = now
            return box
        if box is None:
            self.hits = 0
            self.moving = False
            self.lost = self.target is not None
            self.before_move = None  # missing frames invalidate direction evidence
            self.pending_samples.clear()
            self.wrong_count = 0
            return None
        raw = (box[0]+box[2]/2)/width
        self.raw_cx = raw
        recovered = self.lost
        self.lost = False
        self.target = box
        self.last_seen = now
        self.cx = raw if self.cx is None or recovered or self.hits == 0 else (
            C.SMOOTH_ALPHA*raw+(1-C.SMOOTH_ALPHA)*self.cx)
        self.hits += 1
        if self.before_move is not None:
            self.pending_samples.append(raw)
            if len(self.pending_samples) >= C.CONFIRM_FRAMES:
                after = median(self.pending_samples)
                before = self.before_move
                self.cx = after
                self.before_move = None
                self.pending_samples.clear()
                # Only consecutive, measurable worsening after completed moves
                # counts. Crossing the center is not a reversed direction.
                same_side = (after-.5)*(before-.5)>0
                worse = same_side and abs(after-.5)>abs(before-.5)+C.DIR_ERROR_MARGIN
                self.wrong_count = self.wrong_count+1 if worse else 0
                if self.wrong_count >= C.DIR_CONFIRM_MOVES:
                    self.wrong_count = 0
                    self.moving = False
                    self.hits = 0
                    if not self.direction_reversed:
                        self.direction *= -1
                        self.direction_reversed = True
                    else:
                        self.blocked = True
        return box

    def step(self, now):
        if (self.blocked or self.lost or self.cx is None or
                self.hits<C.CONFIRM_FRAMES or self.before_move is not None or
                self.last_seen is None or now-self.last_seen>C.LOST_TIMEOUT):
            return 0
        err = 2*self.cx-1
        if abs(err)<=C.DEADZONE:
            self.moving = False
        elif abs(err)>=C.MOVE_START:
            self.moving = True
        if not self.moving or now-self.last_move<C.MOVE_INTERVAL:
            return 0
        step = max(-C.MAX_STEP,min(C.MAX_STEP,C.MOVE_GAIN*err))
        return self.direction*step if abs(step)>=C.MIN_STEP else 0

    def moved(self, now):
        self.last_move = now
        # Compare actual observed position rather than lagging filtered value.
        self.before_move = self.raw_cx
        self.motion_seen = now
        self.pending_samples.clear()
        self.hits = 0
