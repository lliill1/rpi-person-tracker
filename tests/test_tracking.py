import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import config as C
from tracking import Tracker


def face(cx, cy=80, size=40):
    return (cx-size/2,cy-size/2,size,size,.95)


class Tests(unittest.TestCase):
    def confirm(self,t,cx,start=0):
        for i in range(C.CONFIRM_FRAMES):
            t.observe([face(cx)],320,start+i*.1)

    def test_center(self):
        t=Tracker(); self.confirm(t,160); self.assertEqual(t.step(.2),0)

    def test_one_miss_recovery(self):
        t=Tracker(); self.confirm(t,250); self.assertGreater(t.step(.2),0)
        t.observe([],320,.3); self.assertTrue(t.lost); self.assertEqual(t.step(.3),0)
        t.observe([face(245)],320,.4); self.assertFalse(t.lost); self.assertEqual(t.step(.4),0)
        self.confirm(t,245,.5); self.assertGreater(t.step(.7),0)

    def test_during_motion(self):
        t=Tracker(); self.confirm(t,250); t.moved(.2)
        t.observe([],320,.3,settling=True)
        self.assertFalse(t.lost); self.assertEqual(t.step(.4),0)
        t.observe([face(240)],320,.4,settling=True)
        self.assertEqual(t.target,face(240)); self.assertEqual(t.raw_cx,250/320); self.assertTrue(t.present(.4))
        self.confirm(t,220,1); self.assertGreater(t.step(1.2),0); self.assertFalse(t.blocked)

    def test_recover_after_long_loss(self):
        t=Tracker(); self.confirm(t,250); t.moved(.2)
        for sec in (1,2,3,4,5): t.observe([],320,sec)
        self.assertFalse(t.present(5)); self.assertEqual(t.step(5),0)
        self.confirm(t,225,6); self.assertFalse(t.lost); self.assertGreater(t.step(6.2),0)

    def test_distant_face_no_switch(self):
        t=Tracker(); self.confirm(t,250); t.observe([],320,.3)
        for sec in (1,2,5,10):
            self.assertIsNone(t.observe([face(70)],320,sec)); self.assertEqual(t.step(sec),0)
        self.assertTrue(t.present(10)); self.confirm(t,230,11); self.assertFalse(t.lost)

    def test_ambiguity_recovers(self):
        t=Tracker(); self.confirm(t,250)
        t.observe([face(247),face(253)],320,.3); self.assertTrue(t.lost)
        self.confirm(t,244,1); self.assertFalse(t.lost); self.assertGreater(t.step(1.2),0)

    def test_single_worsening_not_blocked(self):
        t=Tracker(); self.confirm(t,230); t.moved(.2); self.confirm(t,236,1)
        self.assertFalse(t.blocked); self.assertEqual(t.direction,1); self.assertGreater(t.step(1.2),0)

    def test_reverse_after_three_moves(self):
        t=Tracker(); self.confirm(t,220)
        for i in range(3):
            t.moved(i+0.2); self.confirm(t,226+6*i,i+1)
        self.assertEqual(t.direction,-1); self.assertFalse(t.blocked)
        self.confirm(t,238,4); self.assertLess(t.step(4.2),0)

    def test_second_direction_failure_only_blocks_motion(self):
        t=Tracker(); self.confirm(t,200)
        for i in range(6):
            t.moved(i+.2); self.confirm(t,206+6*i,i+1)
        self.assertTrue(t.blocked); self.assertEqual(t.step(8),0)
        self.assertIsNotNone(t.observe([face(235)],320,8)); self.assertTrue(t.present(8))

    def test_missing_frame_cancels_direction_evidence(self):
        t=Tracker(); self.confirm(t,220); t.moved(.2); t.observe([],320,1)
        self.confirm(t,240,2); self.assertEqual(t.wrong_count,0); self.assertFalse(t.blocked)

if __name__=='__main__': unittest.main()
