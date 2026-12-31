import json,unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import results

class Coverage(unittest.TestCase):
    def test_only_affordable_unique_ids(self):
        lots={i:(182 if i<9 else 182.01,None,"WATCH1") for i in range(50)}
        lots[50]=(110,None,"WATCH2")
        lots[51]=(210,None,"WATCH3")
        lots[52]=(155,None,"WATCH4")
        vol=results.budget_volume(lots)
        self.assertEqual(vol,{"WATCH1":9,"WATCH2":1,"WATCH4":1})
        with TemporaryDirectory() as d:
            folder=Path(d)
            now=datetime(2026,12,31)
            results.discovery(folder,now,lots,folder/"missing")
            weekly=json.loads((folder/"SEARCH.json").read_text())
            self.assertEqual(weekly[0]["affordable"],9)
            self.assertNotIn("WATCH3",[x["sku"] for x in weekly])
            results.resale_queue(folder,now,{"WATCH1":182,"WATCH2":110,"WATCH3":210,"WATCH4":155},
                                  {},{"WATCH2":[{},{}],"WATCH4":[{},{},{}]}, {},vol)
            daily=json.loads((folder/"RESALE.json").read_text())
            self.assertEqual([r["sku"] for r in daily["models"]],["WATCH2","WATCH1"])
            self.assertEqual(daily["targetLots"],10)
