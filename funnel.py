"""Counts exclude reviews and legacy positions. No changes to trading decisions."""
from collections import Counter
import json


def update(state, journal, events, picks, active, retail, medians, folder):
    start=state["wallet"]["start"]
    totals=state.get("accountStats")
    if totals is None or totals["start"]!=start:
        totals=dict(start=start,decisions=0,withBids=0,inBudget=0,both=0,signals=0,reasons={})
        for path in sorted(journal.glob("????-??-??.jsonl")):
            with path.open() as stream:
                for line in stream:
                    if line.strip():
                        add(totals,json.loads(line))
        state["accountStats"]=totals
    for event in events:
        add(totals,event)
    stats=dict(totals)
    models={r["sku"] for r in active}
    stats["unpriced"]=len(models-set(retail))
    stats["bidOnly"]=len((models-set(retail)) & set(medians))
    stats["current"]=dict(Counter(r["reason"] for r in picks if not r.get("funded")))
    path=folder/"economics.json"
    if path.exists():
        stats["day"]=json.loads(path.read_text())["counts"]
    return stats


def add(stats,event):
    if event.get("event")!="decision" or event["t"]<stats["start"]:
        return
    stats["decisions"]+=1
    bid=event.get("bid") is not None
    affordable=event["ask"]+1800<=20000
    stats["withBids"]+=int(bid)
    stats["inBudget"]+=int(affordable)
    stats["both"]+=int(bid and affordable)
    stats["signals"]+=int(event.get("signal")=="Paper buy")
    if not event.get("funded"):
        reasons=stats["reasons"]
        key=event.get("reason","Other")
        reasons[key]=reasons.get(key,0)+1
