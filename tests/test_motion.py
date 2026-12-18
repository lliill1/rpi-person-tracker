import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import config as C
from motion import Motion
from tracking import Tracker

class ServoFake:
    def __init__(self, angle=90): self.angle=angle; self.commands=[]; self.relaxes=0
    def set_angle(self, a): self.angle=a; self.commands.append(a)
    def relax(self): self.relaxes+=1

class MotionTests(unittest.TestCase):
    def test_long_turn_without_detach(self):
        s=ServoFake(); m=Motion(s); self.assertTrue(m.start(104,0))
        for i in range(1,21):
            if not m.active: break
            m.tick(i*.07)
        self.assertAlmostEqual(s.angle,104); self.assertFalse(m.active)
        self.assertEqual(s.relaxes,0)
        self.assertGreater(len(s.commands),4)
        self.assertTrue(all(0<b-a<=C.SERVO_MAX_INCREMENT+1e-8 for a,b in zip([90]+s.commands,s.commands)))
        m.tick(2); self.assertEqual(s.relaxes,1)
    def test_slow_frames_do_not_jump(self):
        s=ServoFake(); m=Motion(s); m.start(104,0); m.tick(2)
        self.assertLessEqual(s.angle-90,C.SERVO_MAX_INCREMENT+1e-8)
    def test_cancel(self):
        s=ServoFake(); m=Motion(s); m.start(104,0); m.tick(.1); m.stop(); a=s.angle
        m.tick(.5); self.assertEqual(s.angle,a); self.assertEqual(s.relaxes,1)
    def test_limit(self):
        s=ServoFake(158); m=Motion(s); m.start(190,0); m.tick(.1)
        self.assertEqual(s.angle,C.SERVO_MAX_ANGLE); self.assertFalse(m.active)
        self.assertFalse(m.start(190,1))
    def test_tracking_large_error(self):
        t=Tracker(); b=(240,80,40,40,.95)
        for i in range(3): t.observe([b],320,i*.13)
        self.assertGreaterEqual(abs(t.step(.27)),10)
        t.moved(.27); t.observe([],320,.4,settling=True)
        self.assertEqual(t.step(.4),0)
        # Update anchor during motion, but keep the pre-move error for direction check.
        for i,x in enumerate((220,200,180)):
            t.observe([(x,80,40,40,.95)],320,.5+i*.15,settling=True)
        self.assertEqual(t.raw_cx,260/320)
        for i in range(3): t.observe([(155,80,40,40,.95)],320,1.3+i*.13)
        self.assertFalse(t.blocked); self.assertGreater(t.step(1.6),0)
    def test_simulated_convergence(self):
        s=ServoFake(); m=Motion(s); t=Tracker(); now=0.; settled=0.
        # Idealized camera: 60-degree horizontal field, 1:1 servo rotation.
        for i in range(240):
            now=i*.10
            cx=160+(118-s.angle)*320/60
            box=(cx-15,80,30,30,.95)
            in_motion=m.active or now<settled
            t.observe([box],320,now,settling=in_motion)
            if not in_motion:
                step=t.step(now)
                if step and m.start(s.angle+step,now): t.moved(now)
            if m.tick(now): settled=now+C.SETTLE_TIME
        self.assertFalse(t.blocked); self.assertLess(abs(118-s.angle),4)
        self.assertFalse(m.active)
if __name__=='__main__': unittest.main()
