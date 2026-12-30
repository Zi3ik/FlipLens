"""Small offline regression tests. Run python3 -m unittest."""
import unittest
from collect import items, prices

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


if __name__ == '__main__':
    unittest.main()
