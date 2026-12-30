from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
import replay


class ReplayTest(unittest.TestCase):
    def test_best_per_id_across_both_feeds_and_midnight(self):
        now = datetime(2026,1,1,0,2,tzinfo=timezone.utc)
        with TemporaryDirectory() as d:
            root = Path(d)
            for age, origin, uid, ask in [(5,"google-","a",30),(1,"","a",40),(0,"google-","b",60),
                                           (1441,"","old",10),(0,"","c",1)]:
                t = now - timedelta(minutes=age)
                row = dict(time=t.isoformat(),lots=[dict(auction=uid,sku="X" if uid=="c" else "F",price=ask)])
                with (root/f"{origin}{t.date()}.jsonl").open("a") as out:
                    print(json.dumps(row), file=out)
            count, extra, matches = replay.totals(root,now,{"F":100})
            self.assertEqual((count,extra,len(matches)),(3,1,2))
            self.assertEqual(matches[0][0][1],2080)
            self.assertIn("1 positive", replay.publish(now,{"F":100},root))
            self.assertIn("GitHub + Google", (root/"REVIEW.md").read_text())

    def test_lower_quote_sensitivity_without_stale_or_unmatched_models(self):
        now = datetime.now(timezone.utc)
        offers = [{"time":(now-timedelta(days=days)).isoformat(), "shops":{"ES5443":price, "X":2}}
                  for days, price in [(1,108.60),(8,60),(-1,20)]]
        quotes = {"ES5443":159, "FS":10}
        lows = replay.low_quotes(now,quotes,offers)
        self.assertEqual(lows,{"ES5443":108.60,"FS":10})
        self.assertEqual(replay.surplus(quotes["ES5443"],74.65,80),1674)
        self.assertEqual(replay.surplus(lows["ES5443"],74.65,80),-1793)
