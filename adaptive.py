"""Small, auditable CART models. No orders, network, code generation or external ML service."""
from statistics import median
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from zoneinfo import ZoneInfo
import json

NAMES = ["Ask / median %", "Price rank %", "Prior lows", "Spread %", "Est. ROI %",
         "Ask EUR", "Vienna hour", "Seconds left", "Ask / retail %"]
HOUR = 3600


def features(t, row, r, lows):
    ask,mid = r["ask"],r["typical"]
    return [round(100*ask/mid,2),round(100*sum(v<=ask for v in lows)/len(lows),2),
            len(lows),round(100*median(abs(v-mid) for v in lows)/mid,2),
            round(100*r["estimate"]/ask,2),ask/100,
            datetime.fromtimestamp(t,ZoneInfo("Europe/Vienna")).hour,
            max(0,int((row.get("endMs") or 0)/1000)-t),round(100*ask/r["retail"],2)]


def fit(rows, depth, minimum):
    # Each row holds decision time, features and a subsequently observed target.
    size = len(rows)
    total = sum(r[2] for r in rows)
    node = {"n":size,"value":round(total/size,6)}
    if not depth or size<minimum*2:
        return node
    best, rule = 1e-10, None
    for j in range(len(NAMES)):
        seq = sorted(rows,key=lambda a:a[1][j])
        left = 0
        for i in range(1,size-minimum+1):
            left += seq[i-1][2]
            a,b = seq[i-1][1][j],seq[i][1][j]
            if i<minimum or a==b:
                continue
            gain = left*left/i+(total-left)**2/(size-i)-total*total/size
            if gain > best:
                best,rule = gain,(j,(a+b)/2,seq,i)
    if rule:
        j,cut,seq,i = rule
        node.update(j=j,cut=round(cut,4),yes=fit(seq[:i],depth-1,minimum),
                    no=fit(seq[i:],depth-1,minimum))
    return node


def predict(tree,x):
    path = []
    while "j" in tree:
        j = tree["j"]
        yes = x[j]<=tree["cut"]
        path.append(f"{NAMES[j]} {'≤' if yes else '>'} {tree['cut']:g}")
        tree = tree["yes" if yes else "no"]
    return tree["value"],path,tree["n"]


def train(data, policy):
    minimum = 8 if policy else 20
    if len(data)<minimum*4:
        return None
    start = data[int(.75*len(data))][0]
    # Purge the hour before validation so no training outcome crosses the split.
    early = [r for r in data if r[0]+HOUR<start]
    late = [r for r in data if r[0]>=start]
    if len(early)<minimum*2:
        return None
    def loss(depth):
        tree = fit(early,depth,minimum)
        error = 0
        for _,x,y in late:
            prediction = predict(tree,x)[0]
            error += max(0,y)-(y if prediction>0 else 0) if policy else (prediction-y)**2
        return error/len(late)
    # A constant recommendation is also allowed when splits fail to generalize.
    losses = [loss(k) for k in range(4)]
    depth = min(range(4),key=losses.__getitem__)
    return dict(tree=fit(data,depth,minimum),depth=depth,validation=len(late),
                losses=[round(n,6) for n in losses],trained=len(data))


def new():
    return dict(rows=[],gains=[],tests=[],forecasts=[],warm=0,warmTrades=0,
                version=0,mode="Shadow",lastFit=0,switches=[])


def evaluate(a,t):
    # Live paired comparisons only. Archive examples are training material only.
    tests = a["tests"][-150:]
    changes = [r for r in tests if r[1]!=r[2]]
    hours = len({r[0]//HOUR for r in changes})
    delta = sum(r[1]-r[2] for r in tests)
    recent = sum(r[1]-r[2] for r in changes[-10:])
    ok = len(tests)>=30 and len(changes)>=10 and hours>=3 and delta>0 and recent>0
    mode = "Adaptive" if ok and a.get("policy") else "Shadow"
    if mode!=a["mode"]:
        a["switches"] = (a["switches"]+[[t,mode]])[-12:]
    a["mode"] = mode
    a["comparison"] = dict(n=len(tests),different=len(changes),hours=hours,
                           edge=round(delta/len(tests),4) if tests else None)


def update(a,t,force=False):
    a["rows"]=a["rows"][-3000:]
    a["gains"]=a["gains"][-900:]
    a["tests"]=a["tests"][-150:]
    a["forecasts"]=a["forecasts"][-500:]
    if force or (t-a["lastFit"]>=HOUR and a.get("dirty")):
        a.update(model=train(a["rows"],False),policy=train(a["gains"],True),
                 version=a["version"]+1,lastFit=t,dirty=False)
    evaluate(a,t)


def learn(a,trial,outcome,archive=False):
    if "x" not in trial or outcome is None:
        return
    x,t=trial["x"],trial["t"]
    a["rows"].append([t,x,outcome])
    a["dirty"]=True
    if not archive and "forecast" in trial:
        a["forecasts"].append([(trial["forecast"]-outcome)**2,(trial["prob"]-outcome)**2])
    if trial["net"]<=0:
        return
    # Compare buying now against the first later scan with a different lot.
    # Hold the resale assumption fixed. Waiting may also mean no purchase.
    net=trial["net"]
    deferred=max(0,net+trial["ask"]-trial["next"]) if "next" in trial else 0
    gain=round(100*(net-deferred)/trial["ask"],4)
    a["gains"].append([t,x,gain])
    if not archive and "buy" in trial:
        a["tests"].append([t,gain if trial["buy"] else 0,gain if trial["old"] else 0])
    return gain


def suggest(a,x,r,old):
    r["version"]=a["version"]
    if a.get("model"):
        p,path,n=predict(a["model"]["tree"],x)
        r.update(forecast=p,forecastPath=path,forecastN=n)
    if r["estimate"]>0 and a.get("policy"):
        gain,path,n=predict(a["policy"]["tree"],x)
        r.update(buy=gain>0,old=old,advantage=gain,rule=path,leaf=n,mode=a["mode"])


def summary(a):
    s={k:a[k] for k in ("version","lastFit","mode","comparison","switches","warm","warmTrades")}
    s.update(examples=len(a["rows"]),opportunities=len(a["gains"]),features=NAMES)
    for k in ("model","policy"):
        if a.get(k):
            s[k]=a[k]
    pairs=a["forecasts"]
    if pairs:
        s["paired"]=[len(pairs)]+[round(sum(r[i] for r in pairs)/len(pairs),5) for i in range(2)]
    return s


def bootstrap(folder,start,initial,step):
    # Isolated replay ending strictly before the first live run. Never import
    # simulated positions, pending outcomes or replay performance into live stats.
    end=datetime.fromtimestamp(start,timezone.utc)
    records=[]
    for days in range(3):
        for prefix in ("","google-"):
            path=folder/f"{prefix}{(end-timedelta(days=days)).date()}.jsonl"
            if not path.exists():
                continue
            with path.open() as stream:
                for line in stream:
                    row=json.loads(line)
                    t=int(datetime.fromisoformat(row["time"]).timestamp())
                    if start-36*HOUR<=t<start:
                        records.append((t,row))
    tmp=initial(0)
    a=tmp["adaptive"]=new()
    cache,low={},{}
    for t,row in sorted(records,key=lambda e:e[0]):
        if "shops" in row:
            for k in row.get("attempted",[]):
                cache.pop(k,None)
            cache.update({k:round(p*100) for k,p in row["shops"].items() if p>0})
            active=[r for r in row["lots"] if (r.get("endMs") or 0)>t*1000
                    and r["auction"] not in row.get("closed",{})]
            keys={r["sku"] for r in active}
            ids={r["auction"] for r in row["lots"]}
            past=defaultdict(list)
            for uid,(sku,v,last,deadline) in low.items():
                if sku in keys and last>=t-86400 and uid not in ids and (deadline<=t if deadline else t-last>=1800):
                    past[sku].append(v)
            step(tmp,t,active,cache,row["shops"],{},past,archive=True)
        for lot in row["lots"]:
            uid=lot["auction"]
            v=round(lot["price"]*100)
            if v>0:
                low[uid]=(lot["sku"],min(v,low[uid][1]) if uid in low else v,t,(lot.get("endMs") or 0)//1000)
    a.update(warm=len(a["rows"]),warmTrades=len(a["gains"]))
    update(a,start,True)
    return a
