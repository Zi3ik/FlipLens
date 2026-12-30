from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
import results, replay


class BidsTest(unittest.TestCase):
    def test_exact_lot_minimum_expiration_and_duplicates(self):
        day = datetime(2026,12,30,tzinfo=timezone.utc)
        data = {"checked":"2026-12-30","lots":{"ABC":[{"url":f"https://www.catawiki.com/en/l/{n}", "eur":v} for n,v in enumerate([150,190,630])]}}
        with TemporaryDirectory() as d:
            p = Path(d)/"bids.json"
            p.write_text(json.dumps(data))
            self.assertEqual(results.load(day,p)[1],{"ABC":190})
            self.assertFalse(results.load(day+timedelta(days=30),p)[1])
            items = data["lots"]["ABC"]
            items.pop()
            p.write_text(json.dumps(data))
            self.assertFalse(results.load(day,p)[1])
            items.append(items[0])
            p.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                results.load(day,p)

    def test_scenario_reversal(self):
        self.assertEqual(replay.surplus(720,303.62,80),17374)
        self.assertEqual(replay.surplus(183,303.62,100),-16424)
