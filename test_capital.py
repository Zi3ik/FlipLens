import json
import unittest
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
from pathlib import Path
import paper
import results

def candidate(ask=8000,sale=16000,bid=18000,sku="TEST"):
    return dict(ask=ask,sale=sale,bid=bid,sku=sku,action="Paper buy",id=sku,t=100)

class Budget(unittest.TestCase):
    def setUp(self):
        self.s=paper.initial(100)

    def test_limit_no_overspend_and_rank(self):
        picks=[candidate(18200,33000,35000,str(i)) for i in range(8)]
        picks[-1]["sale"]=35000
        paper.allocate(self.s,picks,100)
        self.assertTrue(picks[-1]["funded"])
        self.assertEqual(self.s["wallet"]["cash"],0)
        self.assertEqual(self.s["wallet"]["locked"],100000)
        self.assertEqual(self.s["buys"],5)

    def test_risk_after_model(self):
        picks=[candidate(bid=None),candidate(18201,40000,40000),candidate(9895,13604)]
        paper.allocate(self.s,picks,100)
        self.assertEqual([x["action"] for x in picks],["Blocked"]*3)
        self.assertEqual(self.s["wallet"]["cash"],100000)

    def test_no_phantom_exit(self):
        paper.allocate(self.s,[candidate()],100)
        for t,quotes,bids in [(200,{"TEST":150},{"TEST":18000}),(90000,{},{"TEST":18000}),
                              (800000,{"TEST":150},{})]:
            paper.step(self.s,t,[],{},quotes,bids,{})
            self.assertEqual(self.s["wallet"]["cash"],90200)
        paper.step(self.s,800300,[],{},{"TEST":150},{"TEST":18000},{})
        wallet=self.s["wallet"]
        self.assertEqual(wallet["exits"],1)
        self.assertEqual(wallet["pnl"],-512)
        self.assertEqual(wallet["cash"],99488)
        self.assertEqual(wallet["locked"],0)
        paper.step(self.s,800300,[],{},{"TEST":150},{"TEST":18000},{})
        self.assertEqual(wallet["exits"],1)

    def test_legacy_repricing_kept_out_of_cash(self):
        self.s["positions"]=[candidate()]
        paper.step(self.s,90000,[],{},{"TEST":200},{},{})
        self.assertEqual(self.s["marks"],1)
        self.assertEqual(self.s["wallet"]["cash"],100000)
        self.assertFalse(self.s["wallet"]["exits"])

    def test_new_research_and_stale_bids(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            now=datetime(2026,12,31,tzinfo=timezone.utc)
            (root/"paper.json").write_text(json.dumps(dict(positions=[dict(sku="WATCH40",estimate=3500)],settled=[],picks=[])))
            best={i:(100,1,"WATCH"+str(i)) for i in range(45)}
            path=root/"comparables.json"
            path.write_text(json.dumps(dict(checked="2026-12-31",lots={"WATCH41":[
                dict(eur=105,url="https://www.catawiki.com/en/l/777"),
                dict(eur=5,url="https://www.catawiki.com/en/l/778",checked="2025-12-01")]})))
            results.discovery(root,now,best,path)
            rows=json.loads((root/"SEARCH.json").read_text())
            self.assertTrue(any(x["sku"]=="WATCH40" and x["paper_priority"] for x in rows))
            evidence={}
            self.assertFalse(results.load(now,path,evidence)[1])
            self.assertEqual(len(evidence["WATCH41"]),1)
