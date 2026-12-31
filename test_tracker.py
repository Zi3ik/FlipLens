from datetime import datetime,timezone,timedelta
from unittest import TestCase
import tracker

LIVE='<a href="/ir/en-usado-l109669644?u=https%3A%2F%2Fwww.catawiki.com%2Fen%2Fl%2F109669644-armani-ar60087-men">bid €10</a>'
SOLD='<h2>Latest sales</h2><table><tr><td>30 Dec</td><td>no reserve Ref. AR60087 · 2020</td><td>€115</td><td>'+LIVE.replace('en-usado','precio').replace('bid €10','View')+'</td></tr></table>'

class Follow(TestCase):
    def setUp(self):
        self.state=dict(watching={},sales={})
        self.now=datetime(2026,12,30,tzinfo=timezone.utc)
    def feed(self,page):
        tracker.apply(self.state,page,{'AR60087'},self.now,'emporio-armani')
    def test_follow(self):
        self.feed(LIVE)
        self.feed('')
        self.assertFalse(self.state['sales'])
        self.assertEqual(len(self.state['watching']),1)
        self.now+=timedelta(days=2)
        self.feed(SOLD)
        self.feed(SOLD)
        self.feed(LIVE)
        self.assertFalse(self.state['watching'])
        row=self.state['sales']['109669644']
        self.assertEqual((row['date'],row['amount']),('2026-12-30',11500))
        self.assertTrue(row['first'])
    def test_reject(self):
        for a,b in [('Ref. AR60087','Ref. AR600870'),('no reserve','damaged'),
                    ('€115','€1.15'),('l109669644','l109669645'),('Latest sales','Open'),
                    ('30 Dec','04 Oct'),('€115','€115</td><td>€100')]:
            self.feed(SOLD.replace(a,b))
            self.assertFalse(self.state['sales'])
    def test_missing(self):
        self.feed(LIVE)
        self.now+=timedelta(days=15)
        self.feed('')
        self.assertTrue(self.state['unresolved'])
        self.assertFalse(self.state['sales'])
