import json
from datetime import datetime,timezone
from pathlib import Path
import tempfile,unittest
import pricebook,collect

class Book(unittest.TestCase):
    def test_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            h=Path(d)
            now=datetime(2027,1,1,tzinfo=timezone.utc)
            m=dict(catalog={'A':[],'B':[],'C':[]},research={},evidence={})
            (h/'behavior.json').write_text(json.dumps(dict(time=now.isoformat(),models={'A':dict(n=5,low=11,median=17)},extra={'B':[[50,1099],[60,None]]})))
            (h/'retail.json').write_text(json.dumps(dict(offers={'A':dict(time='2026-01-01T00:00:00+00:00',eur=300),'B':dict(time=now.isoformat(),eur=30)})))
            b=pricebook.build(h,now,m,{})['models']
            self.assertEqual(b['A'],dict(n=5,low=1100,mid=1700,hours=24))
            self.assertEqual(b['B']['shop'],3000)
            self.assertEqual(b['B']['mid'],1099)
            self.assertFalse(b['C'])
            self.assertFalse(m['evidence'] or m['research'])

    def test_exact_mpn(self):
        def price(title,mpn,sku='FS6108'):
            product={'@type':'Product','name':title,'mpn':mpn,'offers':dict(priceCurrency='EUR',availability='https://schema.org/InStock',price=100)}
            return collect.retail_price('<script type="application/ld+json">'+json.dumps(product)+'</script>',sku)
        self.assertEqual(price('Everett Watch','FS6108'),100)
        self.assertIsNone(price('Watch strap','FS6108'))
        self.assertIsNone(price('Everett FS6108A','FS6108'))
        self.assertIsNone(price('Everett','FS6108A'))
        self.assertIsNone(price('Any watch','1514118','1514118'))
        self.assertEqual(price('Certina C034.654.36.057.00','','C034-654-36-057-00'),100)
