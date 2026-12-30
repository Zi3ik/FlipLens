import base64
from contextlib import chdir
from datetime import datetime, timezone
import gzip
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backup

NOW = datetime(2026,1,1,1,tzinfo=timezone.utc)
ID = "00000000-0000-0000-0000-000000000001"


def feed(sku="FS1234", price=1234):
    b = json.dumps([[ID,sku,price,3900]]).encode()
    return {"version":1,"samples":[[int(NOW.timestamp()*1000),base64.b64encode(gzip.compress(b)).decode()]]}


class BackupTests(unittest.TestCase):
    def test_isolated_archive_and_idempotence(self):
        rows = backup.decode(feed(),NOW)
        self.assertEqual(list(rows.values())[0]["lots"][0]["price"],12.34)
        with TemporaryDirectory() as d, chdir(d):
            self.assertEqual(backup.save(rows,NOW),1)
            self.assertEqual(backup.save(rows,NOW),0)
            self.assertFalse(list(backup.ARCHIVE.glob("????-??-??.jsonl")))

    def test_deadlines(self):
        stamp = int(NOW.timestamp()*1000)
        for end in [stamp+120000, "bad", stamp+90000000]:
            data = feed()
            raw = json.dumps([[ID, "ABC", 1200, 1300, end]]).encode()
            data["samples"][0][1] = base64.b64encode(gzip.compress(raw)).decode()
            if end == stamp+120000:
                self.assertEqual(next(iter(backup.decode(data, NOW).values()))["lots"][0]["endMs"], end)
            else:
                with self.assertRaises(ValueError):
                    backup.decode(data, NOW)

    def test_bad_rows(self):
        for bad in (feed("bad|sku"),feed(price=0),feed(price=4000)):
            with self.assertRaises(ValueError):
                backup.decode(bad,NOW)

    def test_no_external_url(self):
        with self.assertRaises(ValueError):
            backup.fetch("https://example.com/feed")
        with TemporaryDirectory() as d, chdir(d), patch('backup.fetch') as fetch:
            self.assertEqual(backup.update(),[])
            fetch.assert_not_called()

    def test_isolate_damaged_and_expired_samples(self):
        data=feed()
        stamp=data["samples"][0][0]
        data["samples"] += [[stamp-60000,"bad"],[0,"broken"],[stamp-120000,"eA=="]]
        valid,rejected=backup.import_valid(data,NOW)
        self.assertEqual((len(valid),rejected),(1,3))
        self.assertEqual(valid,backup.decode(feed(),NOW))
