import json
from datetime import datetime,timezone
from tempfile import TemporaryDirectory
from pathlib import Path
import results, unittest

class SoldListings(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,31,tzinfo=timezone.utc)
        self.row=dict(sku="WATCH101",source="eBay",url="https://www.ebay.co.uk/itm/123456789012",
                      date="2026-12-29",checked="2026-12-30",amount=9250,buyerFee=250,
                      currency="GBP",fx=.8,fxDate="2026-12-28")
    def checkrows(self,rows,lots=None):
        with TemporaryDirectory() as d:
            p=Path(d)/'data.json'
            p.write_text(json.dumps(dict(lots=lots or {},research=rows,checked="2026-12-31")))
            _,medians,_=results.load(self.now,p)
            self.assertFalse(medians)
            return results.research(self.now,p)
    def test_fee_and_currency(self):
        a=self.checkrows([self.row,dict(self.row,url=self.row['url'].replace('co.uk','com'))])
        self.assertEqual(len(a['WATCH101']),1)
        self.assertEqual(a['WATCH101'][0]['cents'],11250)
    def test_no_inflation_of_eligible_counts(self):
        a=self.checkrows([dict(self.row,url=self.row['url']+str(i)) for i in range(3)])
        self.assertEqual(len(a['WATCH101']),3)
    def test_invalid(self):
        for delta in [dict(offer=True),dict(amount=-3),dict(currency="XYZ"),dict(fx=0),
                      dict(fxDate="2026-12-31"),dict(buyerFee=-1),dict(date="2027-01-01"),
                      dict(url="https://fake.co.uk/itm/123456789012"),dict(date="2023-01-01")]:
            self.assertFalse(self.checkrows([dict(self.row,**delta)]))
    def test_archived_lot_dedup(self):
        record=dict(self.row,url='https://www.catawiki.com/en/l/12345',currency='EUR',buyerFee=0,
                    archive='https://tempuseuropa.com/en/used/example/watch',source='Tempus Europa')
        self.assertTrue(self.checkrows([record]))
        self.assertFalse(self.checkrows([record],{"WATCH101":[dict(url='https://www.catawiki.com/de/l/12345',eur=92)]}))
