from datetime import datetime,timezone,timedelta
from unittest import TestCase
import tracker

LIVE='<title>Armani AR60087 - Men</title><p>No. 109669644</p> Current bid €12'
SOLD=LIVE.replace("Current bid €12","Sold <strong>Final bid</strong> €115")

class Follow(TestCase):
    def setUp(self):
        self.state=dict(watching={},sales={})
        self.now=datetime(2026,12,30,tzinfo=timezone.utc)
        self.db=dict(checked="2026-12-30",lots={},tracked={"109669644":dict(sku="AR60087",first=int(self.now.timestamp()))})
    def test_follow(self):
        tracker.reconcile(self.state,self.db,self.now)
        self.assertFalse(self.state['sales'])
        self.assertEqual(len(self.state['watching']),1)
        self.now+=timedelta(days=2)
        self.db['lots']['AR60087']=[dict(url='https://www.catawiki.com/en/l/109669644',eur=115)]
        for _ in range(2):
            tracker.reconcile(self.state,self.db,self.now)
        self.assertFalse(self.state['watching'])
        self.assertEqual(self.state['sales']['109669644']['amount'],11500)
    def test_reject(self):
        self.assertEqual(tracker.final(SOLD,'109669644','AR60087'),11500)
        for page in [LIVE,'',SOLD+' Final bid €220',SOLD+' Current bid €120',SOLD.replace('Sold',''),
                     SOLD.replace('AR60087','AR600870'),SOLD.replace('644','645'),SOLD.replace('€115','€1.15')]:
            self.assertIsNone(tracker.final(page,'109669644','AR60087'))
    def test_missing(self):
        tracker.reconcile(self.state,self.db,self.now+timedelta(days=15))
        self.assertTrue(self.state['unresolved'])
        self.assertFalse(self.state['sales'])
    def test_swiss_separate(self):
        r=dict(sku='AR60007',url='https://www.ricardo.ch/de/a/armani-1234567890/',
               amount=6100,currency='CHF',checked='2026-12-30')
        rows=[r,r,dict(r,amount=0),dict(r,url='https://other.invalid/1234567890/')]
        self.assertEqual(len(list(tracker.swiss(dict(ricardo=rows),self.now.date()))),1)
        for change in (dict(currency='EUR'),dict(checked='2030-01-01'),dict(amount=-1)):
            self.assertFalse(list(tracker.swiss(dict(ricardo=[dict(r,**change)]),self.now.date())))
