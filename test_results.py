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

    def test_new_review_does_not_refresh_old_bids(self):
        day = datetime(2026,12,30,tzinfo=timezone.utc)
        items = [{"url":f"https://www.catawiki.com/en/l/{i}", "eur":v,
                  "checked":"2026-11-30" if i==0 else "2026-12-30"}
                 for i,v in enumerate([999,130,140,150])]
        with TemporaryDirectory() as d:
            p = Path(d)/"bids.json"
            for expected in [{"ABC":140},{}]:
                p.write_text(json.dumps({"checked":"2026-12-30","lots":{"ABC":items}}))
                self.assertEqual(results.load(day,p)[1],expected)
                items.pop()

    def test_discovery_and_sold_filter(self):
        from bid_search import screen
        with TemporaryDirectory() as d:
            root = Path(d)
            results.discovery(root,datetime(2026,12,30),{"id":(99,0,"SKU101")},root/"empty")
            self.assertEqual(json.loads((root/"SEARCH.json").read_text())[0]["sku"],"SKU101")
        row = dict(sku="SKU101",url="https://www.catawiki.com/en/l/777",
                   text="No. 777\nSold\nImage: Watch - SKU101 - Men\nFinal bid\n€ 1,299\n")
        bad = [dict(row,text=row["text"].replace(a,b)) for a,b in
               [("Sold","Unsold"),("SKU101","SKU101-A"),("Final","Current"),("€","$"),("777","778")]]
        self.assertEqual([x["eur"] for x in screen(bad+[row,row],{"lots":{}})],[1299])

    def test_locales_and_reference_boundaries(self):
        from bid_search import screen
        row = dict(sku="M001-431-22-036-92",url="https://www.catawiki.com/de/l/123",
                   text="Nr. 123\nVerkauft\nImage: Mido - M001.431.22.036.92 - Herren\nHöchstgebot\n€ 1.240\n")
        bad = [dict(row,text=row["text"].replace(a,b)) for a,b in
               [("Verkauft","Unverkauft"),("036.92","036.920"),("1.240","1.24"),("Höchstgebot","Final bid")]]
        mirror = dict(row,url=row["url"].replace("/de/","/en/"))
        self.assertEqual([x["eur"] for x in screen(bad+[row,mirror],{"lots":{}})],[1240])
