"""Small offline regression tests. Run python3 -m unittest."""
import unittest
from datetime import datetime, timedelta, timezone
from collect import items, prices, delta
import collect as c
import json, os, tempfile
from urllib.error import HTTPError
from unittest.mock import patch
from contextlib import chdir
from pathlib import Path

UID = '00000000-0000-0000-0000-000000000001'
CARD = (f'<a href="/de/auctions/{UID}">Watch 75,00 € 159,00 €</a>'
        f'<script>id:"{UID}",priceAlgorithm:"model",sku:"FS1234"</script>')


class PriceChecks(unittest.TestCase):
    def test_euro_currency(self):
        self.assertEqual(prices('1.234,56 € 79,00 € 129,00 DKK'), [1234.56, 79.0])

    def test_exact_join_and_duplicates(self):
        rows = list(items(CARD + CARD))
        self.assertEqual(rows, [dict(sku='FS1234', price=75, rrp=159, auction=UID)])

    def test_unavailable_card(self):
        for text in ['Beendet', 'Beginnt', 'Ended']:
            self.assertFalse(list(items(CARD.replace('Watch', text))))

    def test_missing_reference(self):
        self.assertFalse(list(items(CARD.replace('sku:', 'other:'))))


    def test_explicit_close_only(self):
        closed = {}
        self.assertEqual(list(items(CARD.replace("Watch", "Beendet bei"), closed)), [])
        self.assertEqual(closed[UID]["price"], 75)
        closed.clear()
        list(items(CARD.replace("Watch", "Beendet bei 60,00 € Beendet bei"), closed))
        self.assertEqual(closed, {})

    def test_missing_is_not_a_sale(self):
        added, changes, missing = delta(
            [{"auction":"a", "price":10}, {"auction":"b", "price":9}],
            [{"auction":"c", "price":5}, {"auction":"a", "price":8.51}])
        self.assertEqual((added, changes, missing), (1, {"a":-1.49}, [{"auction":"b", "price":9}]))

    def test_retail_cadence(self):
        now = datetime.now(timezone.utc)
        checked = [{"time": now.isoformat(), "shops": {"FS1111": 1}, "attempted": ["FS1111","FS2222"]}]
        options = {k:[f"https://www.christ.at/product/123/watch-{k.lower()}/index.html"] for k in checked[0]["attempted"]}
        due = lambda minutes: [k for k,u in c.plan_checks(now + timedelta(minutes=minutes), checked, options, [], {})["christ.at"]]
        self.assertEqual(due(59), [])
        self.assertEqual(due(239), ["FS2222"])
        self.assertEqual(due(240), ["FS1111", "FS2222"])

    def test_active_first_bounded(self):
        opts = {f"FS{i}":[f"https://www.christ.at/product/123/watch-fs{i}/index.html"] for i in range(1000,1050)}
        result = c.plan_checks(datetime.now(timezone.utc), [], opts, [{"sku":"FS1049"}], {})["christ.at"]
        self.assertEqual(len(result), c.PER_STORE)
        self.assertEqual(result[0][0], "FS1049")

    def test_only_exact_new_in_stock(self):
        def price(name="Fossil FS1234", **args):
            offer = dict(priceCurrency="EUR", price="115.50", availability="https://schema.org/InStock")
            offer.update(args)
            data = {"@graph": [{"@type": "Product", "name": name, "offers": [offer]}]}
            return c.retail_price('<script type="application/ld+json">'+json.dumps(data)+'</script>', "FS1234")
        self.assertEqual(price(), 115.5)
        for name in ("FS12345", "FS1234B", "FS1234 Watch strap", "XFS1234"):
            self.assertIsNone(price(name))
        self.assertIsNone(price(priceCurrency="USD"))
        self.assertIsNone(price(availability="https://schema.org/OutOfStock"))
        self.assertIsNone(price(itemCondition="https://schema.org/UsedCondition"))

    @patch('collect.time.sleep')
    def test_no_retry_after_rate_limit(self, sleep):
        with patch("collect.get", side_effect=HTTPError("test", 429, "", {}, None)) as get:
            with self.assertRaises(HTTPError):
                c.retrieve("test")
            get.assert_called_once()
            sleep.assert_not_called()
        with patch("collect.get", side_effect=[TimeoutError(), CARD]):
            self.assertEqual(c.retrieve("test"), CARD)

    @patch('collect.time.sleep')
    def test_brand_dedup(self, sleep):
        extra = CARD.replace(UID, UID[:-1]+"2")
        jewellery = CARD.replace(UID, UID[:-1]+"3").replace("FS1234","JF1234")
        with patch("collect.get", side_effect=[CARD, CARD + extra + jewellery]):
            rows, closed, tags = c.auction_quotes([], ["FS1234"])
        self.assertEqual(len(rows), 2)
        self.assertEqual(tags, {"catalogue": 1, "fossil": 1})

    def test_follow_up_and_preserve_last_good_report(self):
        with tempfile.TemporaryDirectory() as d, chdir(d), patch.dict(os.environ, {
            "GITHUB_EVENT_NAME":"schedule", "GITHUB_RUN_ID":"42","FLIP_SAMPLE":"1","GITHUB_OUTPUT":"output"
        }):
            Path("sources.json").write_text("{}")
            Path("retailers.json").write_text("{}")
            Path("reference.json").write_text(json.dumps({"time":datetime.now(timezone.utc).isoformat(),"shops":{}}))
            with patch("collect.get", return_value=CARD):
                c.collect()
                first = json.loads(c.DATA.read_text())[0]
                self.assertEqual(first["event"], "schedule")
                start = int(datetime.fromisoformat(first["time"]).timestamp())
                self.assertEqual(Path("output").read_text(), f"follow_at={start+300}\n")
                os.environ["FLIP_SAMPLE"] = "2"
                c.collect()
            self.assertEqual(len(Path("output").read_text().splitlines()), 1)
            report = Path("MARKET.md").read_text()
            self.assertIn("1 scheduled runs", report)
            with patch("collect.get", return_value=""):
                with self.assertRaises(RuntimeError):
                    c.collect()
            self.assertEqual(Path("MARKET.md").read_text(), report)
            self.assertEqual(len(json.loads(c.DATA.read_text())), 2)


if __name__ == '__main__':
    unittest.main()
