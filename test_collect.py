"""Small offline regression tests. Run python3 -m unittest."""
import unittest
from datetime import datetime, timedelta, timezone
from collect import items, prices, retail_due, delta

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
        checked = [{"time": now.isoformat(), "shops": {"ABC": 1}}]
        self.assertFalse(retail_due(now + timedelta(minutes=239), checked))
        self.assertTrue(retail_due(now + timedelta(hours=4), checked))


if __name__ == '__main__':
    unittest.main()
