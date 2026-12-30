from datetime import datetime, timedelta, timezone
from unittest import TestCase
from unittest.mock import patch
from contextlib import chdir
from tempfile import TemporaryDirectory
import catalogues as cat
import collect as c

C = "https://www.christ.at/product/123/fossil-watch-fs5512/index.html"
V = C.replace("christ","valmano")
NOW = datetime.now(timezone.utc)


class CatalogueTests(TestCase):
    def test_strict_host_and_model(self):
        for url in (C.replace(".at/",".at.evil/"), C+"?x=1", C.replace("watch","ersatzband"),
                    C.replace("5512","55121"), C.replace("5512","5512-s")):
            self.assertFalse(cat.matches("christ.at", url, "FS5512"))
        self.assertTrue(cat.matches("christ.at", C, "FS5512"))
        self.assertEqual(cat.candidates("christ.at",f"<loc>{C}</loc><loc>{V}</loc>",{"FS5512"}),{"FS5512":C})
        self.assertFalse(cat.matches("christ.at",C.replace("fs5512","025317"),"025317"))

    def test_microdata(self):
        page = """<div itemtype="http://schema.org/Product">
        <span itemprop="mpn" content="C031.210.11.116.00"></span>
        <span itemprop="price" content="176.42"></span>
        <meta content="EUR" itemprop="priceCurrency">
        <link itemprop="availability" href="http://schema.org/InStock">
        <link itemprop="itemCondition" href="http://schema.org/NewCondition"></div>"""
        key = "C031-210-11-116-00"
        self.assertEqual(c.retail_price(page,key),176.42)
        for word in ["SoldOut","PreOrder","OutOfStock"]:
            self.assertIsNone(c.retail_price(page.replace("InStock",word),key))
        self.assertIsNone(c.retail_price(page,key+"1"))
        self.assertIsNone(c.retail_price(page+page,key))

    def test_refresh_and_reuse(self):
        with TemporaryDirectory() as d, chdir(d), patch.object(cat,"MAPS",{"christ.at":"sitemap.xml"}), patch.object(cat,"read_map",return_value=f"<loc>{C}</loc>") as fetch:
            for n in (0, 5, 720):
                links = cat.refresh(NOW+timedelta(minutes=n),{"FS5512"},{"FS5512":V},None,[])
                self.assertEqual(links,{"FS5512":[C,V]})
            self.assertEqual(fetch.call_count,2)

    def test_rotate_and_pause(self):
        past = [{"time":(NOW-timedelta(minutes=65)).isoformat(),"shops":{},
                 "attempted":["FS5512"],"checked_urls":{"FS5512":C}}]
        plan = lambda: c.plan_checks(NOW,past,{"FS5512":[C,V]},[],{})
        self.assertEqual(plan()["valmano.at"],[("FS5512",V)])
        past[0]["paused"] = ["valmano.at","christ.at"]
        self.assertFalse(any(plan().values()))

    @patch("collect.time.sleep")
    def test_block_stops_host(self, sleep):
        with patch("collect.retrieve",return_value="challenge") as request:
            quotes,links,checked,paused=c.market(NOW,[],{"FS5512":[C],"FS5513":[C.replace("5512","5513")]},[],[],{})
            self.assertEqual((quotes,checked,paused),({}, {}, ["christ.at"]))
            request.assert_called_once()
