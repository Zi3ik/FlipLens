"""Audit 24h minima by auction ID. All money in this output is integer EUR cents."""
from collections import Counter
import json
import re


def audit(best, medians, surplus):
    counts=Counter(dict.fromkeys(("observed","matched","gross","afterFee","positive",
                                  "budget","budgetMatched","budgetPositive"),0))
    models={}
    for uid,(ask,stamp,sku) in best.items():
        cents=round(ask*100)
        affordable=cents+1800<=20000
        counts["observed"]+=1
        counts["budget"]+=int(affordable)
        if sku not in medians:
            continue
        mid=medians[sku]
        net=surplus(mid,ask,100)
        counts["matched"]+=1
        counts["gross"]+=int(round(mid*100)>cents)
        counts["afterFee"]+=int(net+1800>0)
        counts["positive"]+=int(net>0)
        counts["budgetMatched"]+=int(affordable)
        counts["budgetPositive"]+=int(affordable and net>0)
        row=models.setdefault(sku,dict(lots=0,affordable=0,median=round(mid*100),
                                       ceiling=surplus(mid,0,100)))
        row["lots"]+=1
        row["affordable"]+=int(affordable)
        if "low" not in row or cents<row["low"]:
            row.update(low=cents,net=net,time=stamp.isoformat(),
                       auction=uid if re.fullmatch(r"[a-f0-9-]{36}",uid) else None)
    return dict(counts=counts,models=models)


def publish(history,now,best,medians,surplus):
    data=audit(best,medians,surplus)
    data["through"]=now.isoformat()
    (history/"economics.json").write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")
    n=data["counts"]
    return ["## Where the spread disappears", "",
            f"Of {n['matched']} matched auction IDs across {len(data['models'])} references, "
            f"{n['gross']} had a positive spread before costs, {n['afterFee']} after a 14% fee, "
            f"and {n['positive']} after another €18. Zero counts as break-even, not profit.", "",
            f"Of {n['budget']} asks at or below €182, {n['budgetMatched']} had a usable median and "
            f"{n['budgetPositive']} cleared costs. The €200 position cap includes €18 costs.", "",
            "[Per-reference figures in cents](economics.json)"]
