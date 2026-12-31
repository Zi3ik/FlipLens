import unittest
from datetime import datetime,timezone
from economics import audit
from replay import surplus

class Economics(unittest.TestCase):
    def test_waterfall(self):
        stamp=datetime.now(timezone.utc)
        data=audit({str(i):(p,stamp,"WATCH1") for i,p in enumerate((101,90,68,67.99,182,182.01))},
                   {"WATCH1":100},surplus)
        self.assertEqual(data["counts"],dict(observed=6,matched=6,gross=3,afterFee=2,
                         positive=1,budget=5,budgetMatched=5,budgetPositive=1))
        self.assertEqual(data["models"]["WATCH1"]["ceiling"],6800)
        self.assertEqual(data["models"]["WATCH1"]["net"],1)
    def test_unmatched(self):
        out=audit({"id":(45,None,"X")},{},surplus)
        self.assertEqual(out["counts"]["budget"],1)
        self.assertEqual(out["counts"]["matched"],0)

class Cards(unittest.TestCase):
    def test_strict_separation(self):
        from bid_search import sold_cards
        r=dict(sku='AR60086',url='https://www.catawiki.com/en/l/109289332-armani-ar60086-men',
               text='Sold\n\n# Armani - AR60086 - Men\n\n€ 103')
        self.assertEqual(len(list(sold_cards([r,r],{'lots':{}}))),1)
        self.assertFalse(list(sold_cards([r],{'lots':{'AR60086':[r]}})))
        for text in ['Sold by',r['text']+'\nCurrent bid',r['text']+'\n€ 20',r['text']+'0.05',
                     r['text'].replace('AR60086','AR600861')]:
            self.assertFalse(list(sold_cards([dict(r,text=text)],{'lots':{}})))
