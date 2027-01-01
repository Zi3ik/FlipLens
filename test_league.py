import league as l
import unittest

def lot(i,p=70):
    return dict(auction=str(i),sku='AAA',price=p)

class League(unittest.TestCase):
    def setUp(self):
        self.s=l.new(100)
        for i in range(5):
            l.tick(self.s,101+i,[lot(i,100)])
        self.s['shops']['AAA']=[105,20000]

    def test_isolation_and_repeats(self):
        l.tick(self.s,106,[lot(6)])
        l.tick(self.s,106,[lot(7)])
        a,b,c=self.s['accounts'].values()
        self.assertEqual((a['cash'],b['cash'],c['cash']),(100000,91200,91200))
        self.assertEqual(self.s['frames'],6)
        l.tick(self.s,106+l.DAY,[])
        self.assertEqual(len(b['open']),1)
        self.s['shops']['AAA']=[107+l.DAY,19000]
        l.tick(self.s,108+l.DAY,[])
        self.assertEqual(b['cash'],100000+b['marks'])
        self.assertEqual(len(b['closed']),1)

    def test_evidence_timing(self):
        l.play(self.s,[(110,'evidence',dict(sku='AAA',bid=18000)),(109,'minute',dict(lots=[lot(6)]))])
        self.assertFalse(self.s['alerts'])
        l.tick(self.s,111,[lot(6)])
        l.tick(self.s,112,[lot(6)])
        self.assertEqual(len(self.s['alerts']),1)

    def test_limit(self):
        w=l.wallet()
        l.book(w,1,[dict(sku=str(i),ask=18200,edge=2000) for i in range(10)])
        self.assertEqual((w['cash'],w['entries']),(0,5))

    def test_learning(self):
        l.tick(self.s,106,[lot(6)])
        for i in range(1,61):
            l.tick(self.s,106+i*60,[lot(7,60)])
        self.assertEqual(self.s['learn']['low-cheap'],[1,1])

    def test_delayed(self):
        self.s['shops'].clear()
        l.play(self.s,[(110,'main',dict(lots=[lot(6)],shops={'AAA':200})),(111,'minute',dict(lots=[lot(7)]))])
        self.assertEqual(self.s['priced'],0)
        l.play(self.s,[(120,'main',dict(lots=[lot(8)]))])
        self.assertEqual(self.s['priced'],1)

    def test_sold_guard(self):
        rows=[dict(source='eBay',currency='GBP',cents=10508,buyerFee=358),
              dict(source='Ricardo',currency='CHF',cents=1500),
              dict(source='Mercari JP',yen=3700)]
        limits=l.sale_limits(dict(research={'AAA':rows}))
        self.assertEqual(limits,{'AAA':10508})
        self.s.update(limits=limits,limitTime=106)
        l.tick(self.s,107,[lot(7,80)])
        self.assertFalse(self.s['accounts']['Experimental']['open'])
        l.tick(self.s,108,[lot(8,50)])
        self.assertEqual(self.s['accounts']['Experimental']['open'][0]['target'],10508)

    def test_japan(self):
        import tracker
        r=dict(sku='DZ4309',url='https://jp.mercari.com/en/item/m59596209618',yen=3700,checked='2026-12-31')
        items=list(tracker.mercari(dict(mercari=[r,r,dict(r,url='https://example.com')]),l.datetime(2026,12,31).date()))
        self.assertEqual(len(items),1)
        self.assertNotIn('cents',items[0])

    def test_late_sample_keeps_earlier_evidence(self):
        for key in ('bids','limits'):
            l.remember(self.s,key,106,{'AAA':10500})
            l.remember(self.s,key,115,{'AAA':22000})
            self.assertEqual(l.available(self.s,key,110),{'AAA':10500})
            self.assertEqual(l.available(self.s,key,115),{'AAA':10500})
            self.assertEqual(l.available(self.s,key,116),{'AAA':22000})
            self.assertFalse(l.available(self.s,key,106))
            self.assertFalse(l.available(self.s,key,116+l.DAY))
        l.tick(self.s,110,[lot(9,100)])
        self.assertFalse(self.s['accounts']['Autonomous']['open'])

    def test_one_bid_can_only_lower(self):
        cap=l.sale_limits({'evidence':{'AAA':[{'eur':101}]}})
        self.assertEqual(cap['AAA'],10100)
        l.remember(self.s,'limits',106,cap)
        l.tick(self.s,107,[lot(10,100)])
        self.assertFalse(any(w['entries'] for w in self.s['accounts'].values()))
        self.assertFalse(self.s['alerts'])

    def test_decision_counts(self):
        l.tick(self.s,106,[lot(6),dict(sku='BBB',auction='z',price=75)])
        a,b,c=self.s['accounts'].values()
        self.assertEqual(a['scan']['outcomes'],{'Need 3 bids':1,'No benchmark':1})
        self.assertEqual(b['scan']['outcomes']['Bought'],1)
        l.tick(self.s,107,[lot(7)])
        self.assertEqual(c['scan']['outcomes'],{'Already held':1})
        for w in (a,b,c):
            self.assertEqual(sum(w['scan']['outcomes'].values()),w['scan']['models'])

    def test_no_cash(self):
        w=l.wallet()
        counts={}
        l.book(w,10,[dict(ask=18200,sku=str(n),edge=2000) for n in range(6)],counts)
        self.assertEqual(counts,{'Bought':5,'Insufficient cash':1})
