import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from tracking import Tracker
class Tests(unittest.TestCase):
    def test_confirm_and_loss(self):
        t=Tracker(); b=[(500,0,100,200,.9)]
        t.observe(b,640,0); self.assertFalse(t.present(0)); self.assertEqual(t.step(0),0)
        t.observe(b,640,.1); self.assertFalse(t.present(.1)); self.assertEqual(t.step(.1),0)
        t.observe(b,640,.2); self.assertTrue(t.present(.2)); self.assertEqual(t.step(.2),2)
        t.moved(.2); self.assertEqual(t.step(.3),0)
        t.observe(b,640,.4); self.assertEqual(t.step(.4),0)
        t.observe(b,640,.5); self.assertEqual(t.step(.5),0)
        t.observe(b,640,.8); self.assertEqual(t.step(.8),2)
        self.assertFalse(t.present(2.1))
    def test_center(self):
        t=Tracker(); b=[(270,0,100,200,.9)]
        t.observe(b,640,0); t.observe(b,640,.1); t.observe(b,640,.2); self.assertEqual(t.step(.2),0)
    def test_wrong_direction(self):
        t=Tracker()
        for i in range(4):
            now=i*1.0
            b=[(430+i*12,0,50,50,.9)]
            for j in range(3): t.observe(b,640,now+j*.1)
            if i<3:
                self.assertGreater(t.step(now+.2),0); t.moved(now+.2)
        self.assertTrue(t.blocked)
        self.assertEqual(t.step(4),0)
    def test_correct_direction(self):
        t=Tracker()
        for i,x in enumerate((480,450,420,390,300)):
            now=i*1.0
            for j in range(3): t.observe([(x,0,40,40,.9)],640,now+j*.1)
            if t.step(now+.2): t.moved(now+.2)
        self.assertFalse(t.blocked)
        self.assertEqual(t.step(5),0)
if __name__=='__main__': unittest.main()
