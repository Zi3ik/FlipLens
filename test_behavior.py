import json
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import behavior

now = datetime(2026,12,31,0,10,tzinfo=timezone.utc)
uid="00000000-0000-0000-0000-000000000001"
page=f'id:"{uid}",priceAlgorithm:"linear",state:"ended",duration:450,startAt:"2026-12-31T00:02:00Z",endedAt:"2026-12-31T00:05:30Z",participants:0,sku:"WATCH"'

class Patterns(unittest.TestCase):
    def test_merge_and_filter(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for minutes,price,prefix in [(30,110,""),(28,85,"google-"),(1441,10,"google-"),(5,93,"")]:
                t=now-timedelta(minutes=minutes)
                row=dict(time=t.isoformat(),lots=[dict(sku="WATCH",price=price,auction=uid)])
                with (root/f"{prefix}{t.date()}.jsonl").open("a") as out:
                    print(json.dumps(row),file=out)
            lots=behavior.read_lots(root,now)
            self.assertEqual(len(lots),1)
            self.assertEqual(lots[uid]["low"],8500)
            self.assertEqual(behavior.summarize(lots,{},now)["WATCH"]["n"],0)
            rec=behavior.close_record(page,uid,"WATCH",now)
            result=behavior.summarize(lots,{uid:rec},now)["WATCH"]
            self.assertEqual((result["median"],result["count"],result["seconds"]),(85,1,210))

    def test_disappearance_is_not_a_close(self):
        for text in ["404",page.replace("ended","active"),page.replace("WATCH","OTHER"),page.replace(uid,"a"*36)]:
            self.assertIsNone(behavior.close_record(text,uid,"WATCH",now))

    def test_history_and_limits(self):
        epoch=int(now.timestamp())
        lots={str(i):dict(sku="A",first=epoch-4000+i*60,last=epoch-3000,low=p,end=0) for i,p in enumerate([5000,7100,20100])}
        data=behavior.summarize(lots,{},now)["A"]
        self.assertEqual((data["mean"],data["median"],data["gap"]),(107.33,71,60))
        self.assertNotIn("durations",data)
        lots[uid]=dict(sku="WATCH",end=epoch-60)
        with TemporaryDirectory() as tmp:
            saved,n=behavior.sample(Path(tmp),now,lots,lambda _:page)
            self.assertEqual((n,len(saved)),(1,1))
            self.assertEqual(behavior.sample(Path(tmp),now,lots,lambda _:page)[1],0)

    def test_chart_series_keeps_pending_out_of_prices(self):
        epoch = int(now.timestamp())
        lots = {"a":dict(sku="X",first=epoch-50,last=epoch,low=1100,end=epoch+90),
                "b":dict(sku="X",first=epoch-3600,last=epoch-3540,low=997,end=epoch-3300)}
        stats = behavior.summarize(lots,{},now)["X"]
        self.assertEqual(stats["series"],[[3600,997],[50,None]])
        self.assertEqual((stats["n"],stats["count"],stats["mean"]),(1,2,9.97))

    def test_simultaneous_lots_with_mixed_status(self):
        epoch = int(now.timestamp())
        lots = {k:dict(sku="X",first=epoch-50,last=epoch-30,low=999,end=end)
                for k,end in [("a",epoch+90),("b",epoch-10)]}
        stats = behavior.summarize(lots,{},now)["X"]
        self.assertEqual(stats["series"],[[50,None],[50,999]])
        self.assertEqual(stats["mean"],9.99)

    def test_periods_merge_sources_and_split_days(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            for hours,key in [(1,"a"),(24.1,"a"),(24.12,"b"),(77,"c"),(200,"d"),(769,"e")]:
                t=now-timedelta(hours=hours)
                for prefix in ("","google-"):
                    row=dict(time=t.isoformat(),lots=[dict(sku="X",price=42,auction=key)])
                    with (root/f"{prefix}{t.date()}.jsonl").open("a") as out:
                        print(json.dumps(row),file=out)
            day=behavior.read_lots(root,now)
            self.assertEqual(list(day),["a"])
            data=behavior.periods(root,now,{},day)
            self.assertEqual(data["replace"],["X"])
            self.assertEqual(data["extra"]["X"],[[86832,4200],[86760,4200]])
            archive=root/"charts"/(data["archive"]+"-8.json")
            self.assertEqual(json.loads(archive.read_text())["X"],[[719400,4200],[276600,4200]])
            self.assertEqual(data,behavior.periods(root,now,{},day))
