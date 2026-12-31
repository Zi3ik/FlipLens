import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from datetime import datetime,timezone
import adaptive as a
import paper

def row(t, value, label):
    return [t,[value]+[0]*8,label]

class Adaptive(unittest.TestCase):
    def test_discovers_threshold_and_direction(self):
        for boundary,sign in [(25,1),(55,-1)]:
            data=[row(i*300,i%80,sign*(1 if i%80<boundary else -1)) for i in range(400)]
            policy=a.train(data,True)
            self.assertEqual(policy["tree"]["cut"],boundary-.5)
            self.assertEqual(a.predict(policy["tree"],[0]*9)[0],sign)
            self.assertEqual(a.predict(policy["tree"],[80]*9)[0],-sign)

    def test_small_and_overlapping_windows(self):
        self.assertIsNone(a.train([row(0,v,1) for v in range(120)],True))
        self.assertIsNone(a.train([row(i*500,0,1) for i in range(30)],True))
        self.assertEqual(a.train([row(i*600,0,1) for i in range(160)],False)["depth"],0)

    def test_no_hindsight_or_replay_scores(self):
        st=a.new()
        trial=dict(x=[0]*9,t=3,ask=10000,net=1500,forecast=.25,prob=.5,buy=True,old=False)
        self.assertIsNone(a.learn(st,trial,None))
        self.assertFalse(st["rows"])
        self.assertEqual(a.learn(st,trial,0,True),15)
        self.assertEqual(st["tests"],[])
        self.assertEqual(st["forecasts"],[])
        trial["next"]=9600
        self.assertEqual(a.learn(st,trial,1),-4)
        self.assertEqual(st["tests"],[[3,-4,0]])
        self.assertEqual(st["forecasts"],[[.5625,.25]])

    def test_first_later_offer_not_best(self):
        st=paper.initial(1)
        def run(i,price):
            return paper.step(st,1+i*300,[dict(sku="X",auction=str(i),price=price)],
                              {"X":20000},{},{},{"X":[9000]*6})
        run(0,60)
        run(1,58)
        for i in range(2,13):
            run(i,40)
        self.assertAlmostEqual(st["adaptive"]["gains"][0][2],-3.3333)
        self.assertEqual(st["cheaper"],1)

    def test_shadow_then_live_and_rollback(self):
        m=a.new()
        m["policy"]={"tree":{"n":10,"value":-1}}
        m["tests"]=[[i*3600,1,0] for i in range(29)]
        a.evaluate(m,1)
        self.assertEqual(m["mode"],"Shadow")
        m["tests"].append([30*3600,1,0])
        a.evaluate(m,2)
        self.assertEqual(m["mode"],"Adaptive")
        st=paper.initial(0)
        st["adaptive"]=m
        picks,_=paper.step(st,100,[dict(sku="X",auction="one",price=60)],
                            {"X":20000},{},{},{"X":[8000]*6})
        self.assertTrue(picks[0]["old"])
        self.assertEqual(picks[0]["action"],"Wait")
        self.assertEqual(st["positions"],[])
        m["tests"].extend([[i*3600,0,1] for i in range(31,41)])
        a.evaluate(m,3)
        self.assertEqual(m["mode"],"Shadow")

    def test_migration_keeps_open_decision(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            (root/"paper").mkdir()
            st=paper.initial(100)
            st["pending"]=[dict(t=100,sku="X",id="id",group="low-rare",checks=0,
                                prob=.5,base=.5,ask=100,best=100)]
            st["positions"]=[dict(t=100,sku="X",id="id",ask=100)]
            (root/"paper/state.json").write_text(json.dumps(st))
            paper.publish(root,datetime.fromtimestamp(300,timezone.utc),[],{},{},{},{})
            data=json.loads((root/"paper.json").read_text())
            self.assertEqual(data["pending"],1)
            self.assertEqual(data["positions"],st["positions"])
            self.assertEqual(data["learning"]["mode"],"Shadow")
