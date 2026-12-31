import unittest, paper, tempfile, json
from datetime import datetime, timezone
from pathlib import Path

class Bot(unittest.TestCase):
    def setUp(self):
        self.s = paper.initial(100)
        self.row = dict(auction="A",sku="XYZ",price=60,endMs=5000000)
        self.past = {"XYZ":[7000,8000,9000,10000,11000]}
    def run_step(self,t,rows=None,fresh=None):
        return paper.step(self.s,t,[self.row] if rows is None else rows,
                          {"XYZ":20000},fresh or {},{"XYZ":18000},self.past)[0]
    def test_math_and_duplicates(self):
        first=self.run_step(100,[self.row,dict(self.row,auction="B",price=80)])
        self.assertEqual(len(first),1)
        self.assertEqual(first[0]["estimate"],5960)
        self.assertEqual(first[0]["action"],"Paper buy")
        self.assertEqual(self.run_step(100),[])
        self.assertEqual(self.run_step(400)[0]["action"],"Hold")
        self.assertEqual(self.s["buys"],1)
        self.assertEqual(paper.value(20000,13000),13000)
    def test_frozen_and_trained(self):
        first=self.run_step(100)[0]
        for i in range(1,13):
            self.run_step(100+i*300,[dict(self.row,auction="B",price=57)])
        self.assertEqual(first["prob"],.5)
        self.assertEqual(self.s["cheaper"],1)
        self.assertEqual(self.s["scored"],1)
        self.assertGreater(self.s["pending"][0]["prob"],.5)
    def test_gaps_and_same_lot(self):
        self.run_step(100)
        self.run_step(3800)
        self.assertEqual(self.s["skipped"],1)
        for i in range(1,13):
            self.run_step(3800+i*300,[dict(self.row,price=50)])
        self.assertEqual(self.s["cheaper"],0)
        self.assertEqual(self.s["scored"],1)
    def test_learning_changes_action(self):
        self.s["buckets"]["low-rare"]=[10,10]
        self.assertEqual(self.run_step(100)[0]["action"],"Wait")
        self.assertEqual(self.s["buys"],0)
    def test_later_repricing(self):
        self.run_step(100)
        self.run_step(100+86400,[])
        self.assertEqual(self.s["marks"],0)
        self.run_step(200+86400,[],{"XYZ":80})
        self.assertEqual(self.s["wallet"]["exits"],1)
        self.assertEqual(self.s["wallet"]["pnl"],-2846)
        self.assertEqual(self.s["settled"][0]["estimate"],5960)
    def test_missing_and_late(self):
        self.past={}
        self.assertEqual(self.run_step(100)[0]["action"],"Skip")
        self.setUp()
        self.run_step(100)
        self.run_step(100+86400*8,[],{"XYZ":200})
        self.assertEqual(self.s["wallet"]["exits"],1)
        self.assertEqual(self.s["marks"],0)
    def test_storage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i in range(2):
                paper.publish(root,datetime.fromtimestamp(100,timezone.utc),
                    [self.row,dict(self.row,auction="C",endMs=90000)],{"XYZ":200},{},{},{})
            report=json.loads((root/"paper.json").read_text())
            self.assertEqual(report["active"],1)
            self.assertEqual(report["decisions"],1)
            self.assertEqual(len(next((root/"paper").glob("*.jsonl")).read_text().splitlines()),1)
