import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from results import resale_queue


class ResaleQueue(unittest.TestCase):
    def test_limit_rotation_and_fee(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            asks = {f"ABC{i:03}": 182 for i in range(90)}
            asks.update(FOO123=130, BAR123=182.01)
            def run(day):
                resale_queue(root, datetime(2026,12,day,tzinfo=timezone.utc),
                             asks, {"FOO123":600,"BAR123":900}, {}, {})
                return json.loads((root/"RESALE.json").read_text())["models"]
            batch = run(30)
            self.assertEqual(batch[0]["sku"],"FOO123")
            self.assertEqual(batch[0]["break_even"],172.10)
            self.assertEqual(len(set(r["sku"] for r in batch)),12)
            self.assertNotIn("BAR123",[r["sku"] for r in batch])
            self.assertEqual(batch,run(30))
            self.assertNotEqual(batch,run(31))
