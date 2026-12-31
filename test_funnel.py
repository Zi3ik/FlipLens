import json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import funnel

class Counts(unittest.TestCase):
    def test_backfill_and_update(self):
        with TemporaryDirectory() as d:
            folder=Path(d)
            state={"wallet":{"start":100}}
            row=dict(event="decision",t=100,ask=18200,bid=None,reason="Missing",signal="Paper buy")
            path=folder/"2026-12-31.jsonl"
            path.write_text("\n".join(map(json.dumps,[dict(row,t=99),dict(row,event="review"),row])))
            def run(events):
                return funnel.update(state,folder,events,[],[{"sku":"AA"}],{},{"AA":1},folder)
            self.assertEqual(run([])["decisions"],1)
            r=run([dict(row,ask=18201,bid=5),dict(row,bid=8,funded=True)])
            self.assertEqual([r[k] for k in ("decisions","both","inBudget","withBids","bidOnly")],[3,1,2,2,1])
            self.assertEqual(r["reasons"],{"Missing":2})
