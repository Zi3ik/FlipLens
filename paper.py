"""Paper-only experiment. All money in cents. No order placement or credentials."""
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import median
import json
import behavior
import adaptive
import funnel

HOUR = 3600
DAY = HOUR * 24
START = 100000
LIMIT = 20000
COST = 1800


def wallet(state,t):
    # Pre-budget experiments keep their own history and never fund this ledger.
    return state.setdefault("wallet",dict(start=t,initial=START,cash=START,limit=LIMIT,
                                          spent=0,proceeds=0,buys=0,exits=0,pnl=0))


def allocate(state,picks,t):
    account=wallet(state,t)
    for r in picks:
        r["stress"] = profit(r["ask"],r["sale"]*90//100)
        r["reserve"] = r["ask"]+COST
    for r in sorted(picks,key=lambda v:-v["stress"]/v["reserve"]):
        if r["action"]!="Paper buy":
            continue
        r["signal"]="Paper buy"
        # Limits apply after model selection, including in Adaptive mode.
        if r["bid"] is None:
            reason="Research only · need 3 distinct final bids"
        elif r["stress"] < max(1500,(r["reserve"]+9)//10):
            reason="Insufficient profit after a 10% price drop"
        elif r["reserve"]>account["limit"]:
            reason="Above the €200 position limit"
        elif r["reserve"]>account["cash"]:
            reason="Not enough free cash"
        else:
            r["funded"]=True
            state["positions"].append(r.copy())
            account["cash"]-=r["reserve"]
            account["spent"]+=r["reserve"]
            account["buys"]+=1
            state["buys"]+=1
            continue
        r.update(action="Blocked",reason=reason)
    locked=sum(p["reserve"] for p in state["positions"] if p.get("funded"))
    if account["cash"]<0 or account["cash"]+locked!=account["initial"]+account["pnl"]:
        raise ValueError("Paper wallet did not reconcile")
    account["locked"]=locked



def initial(t):
    return dict(start=t, last=0, pending=[], positions=[], settled=[], decisions=0,
                buys=0, skipped=0, scored=0, cheaper=0, squared=0, baseline=0,
                marks=0, pnl=0, unpriced=0, buckets={})


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False)+"\n")
    tmp.replace(path)


def value(retail, bid):
    # Keep one common benchmark across browsers. No list-price substitution.
    return min((retail*80+50)//100, bid) if bid else (retail*80+50)//100


def profit(ask, sale):
    return (sale*86+50)//100-1800-ask


def resolve(state, t, rows, fresh, bids, archive=False, scanned=None):
    prices = defaultdict(list)
    for row in rows:
        prices[row["sku"]].append((row["auction"],round(row["price"]*100)))
    events, pending = [], []
    for trial in state["pending"]:
        age = (scanned if scanned is not None else t)-trial["t"]
        if rows and 0 < age <= HOUR:
            trial["checks"] |= 1 << ((age-1)//300)
            alternatives = [p for u,p in prices[trial["sku"]] if u!=trial["id"] and p>0]
            if alternatives:
                trial.setdefault("next",min(alternatives))
            for uid,price in prices[trial["sku"]]:
                if uid != trial["id"] and 0 < price < trial["best"]:
                    trial["best"] = price
        if age < HOUR:
            pending.append(trial)
            continue
        if trial["checks"].bit_count() < 8:
            state["skipped"] += 1
            outcome = None
        else:
            outcome = int(trial["best"]*100 <= trial["ask"]*95)
            cell = state["buckets"].setdefault(trial["group"],[0,0])
            cell[0] += outcome
            cell[1] += 1
            state["scored"] += 1
            state["cheaper"] += outcome
            state["squared"] += (trial["prob"]-outcome)**2
            state["baseline"] += (trial["base"]-outcome)**2
        gain = adaptive.learn(state["adaptive"],trial,outcome,archive)
        events.append(dict(event="review",advantage=gain,nextAsk=trial.get("next"),t=t,id=trial["id"],cheaper=outcome,
                           checks=trial["checks"].bit_count(),best=trial["best"]))
    state["pending"] = pending
    positions = []
    for trade in state["positions"]:
        age = t-trade["t"]
        sku = trade["sku"]
        if trade.get("funded"):
            # Never release funds on disappearance, expired evidence or a stale quote.
            if age<DAY or not fresh.get(sku) or not bids.get(sku):
                positions.append(trade)
                continue
            account=state["wallet"]
            retail=round(fresh[sku]*100)
            mark=value(retail,bids[sku])*90//100
            net=profit(trade["ask"],mark)
            trade.update(mark=mark,reviewed=t,reviewRetail=retail,reviewBid=bids[sku],net=net)
            account["cash"]+=net+trade["reserve"]
            account["proceeds"]+=net+trade["reserve"]
            account["pnl"]+=net
            account["exits"]+=1
            state["settled"].insert(0,trade)
            events.append(dict(event="paper_exit",**trade))
            continue
        if age < DAY or (age <= 7*DAY and not fresh.get(sku)):
            positions.append(trade)
            continue
        if age > 7*DAY:
            trade.update(mark=None,reviewed=t)
            state["unpriced"] += 1
        else:
            retail = round(fresh[sku]*100)
            mark = value(retail,bids.get(sku))
            trade.update(mark=mark,reviewed=t,reviewRetail=retail,net=profit(trade["ask"],mark))
            state["marks"] += 1
            state["pnl"] += trade["net"]
        state["settled"].insert(0,trade)
        events.append(dict(event="reprice",**trade))
    state["settled"] = state["settled"][:60]
    state["positions"] = positions
    return events


def step(state, t, rows, retail, fresh, bids, past, archive=False, scanned=None):
    # Score frozen probabilities first. Multiple lots of one model in the same
    # scan share one decision, using the lowest currently visible ask.
    if t <= state["last"]:
        return [], []
    a = state.setdefault("adaptive",adaptive.new())
    events = resolve(state,t,rows,fresh,bids,archive,scanned)
    if not archive:
        adaptive.update(a,t)
    state["last"] = t
    watching = {x["sku"] for x in state["pending"]}
    held = {x["sku"] for x in state["positions"] if x.get("funded")}
    picks, seen = [], set()
    for row in sorted(rows,key=lambda r:r["price"]):
        sku, uid = row["sku"], row["auction"]
        if sku in seen or sku not in retail or row["price"] <= 0:
            continue
        seen.add(sku)
        ask = round(row["price"]*100)
        sale = value(retail[sku],bids.get(sku))
        net = profit(ask,sale)
        lows = past.get(sku,[])
        mid = round(median(lows)) if lows else None
        record = dict(t=t,id=uid,sku=sku,ask=ask,sale=sale,estimate=net,
                      retail=retail[sku],bid=bids.get(sku),typical=mid,n=len(lows))
        if len(lows)<5:
            record.update(action="Skip",reason="Fewer than 5 prior lows")
        else:
            pct = sum(p<=ask for p in lows)/len(lows)
            group = ("low" if pct<=.25 else "middle" if pct<=.5 else "high")
            group += "-frequent" if len(lows)>=20 else "-rare"
            hits, n = state["buckets"].get(group,[0,0])
            base = (state["cheaper"]+1)/(state["scored"]+2)
            prob = (hits+4*base)/(n+4)
            record.update(group=group,prob=round(prob,5),base=round(base,5),samples=n)
            if sku in held:
                action, reason = "Hold", "Already in virtual inventory"
            elif net < max(1500,ask*.10):
                action, reason = "Skip", "Profit buffer too small"
            elif ask > mid:
                action, reason = "Wait", "Above typical auction low"
            elif n>=10 and prob>=.55:
                action, reason = "Wait", "A cheaper lot looks likely"
            elif n<10 and pct>.25:
                action, reason = "Wait", "Learning · outside lowest quarter"
            else:
                action, reason = "Paper buy", "Below price ceiling and clears costs"
            x = adaptive.features(t,row,record,lows)
            old = (net>=max(1500,ask*.10) and ask<=mid
                   and (prob<.55 if n>=10 else pct<=.25))
            adaptive.suggest(a,x,record,old)
            if sku not in watching:
                trial = dict(t=t,id=uid,sku=sku,ask=ask,group=group,
                             prob=record["prob"],base=record["base"],checks=0,best=ask,x=x,net=net)
                for k in ("buy","old","forecast","version"):
                    if k in record:
                        trial[k]=record[k]
                state["pending"].append(trial)
                record["trial"] = True
            if record.get("mode")=="Adaptive" and sku not in held:
                action = "Paper buy" if record["buy"] else "Wait"
                reason = "Learned rule favors entry" if record["buy"] else "Learned rule favors waiting"
            record.update(action=action,reason=reason)

        state["decisions"] += 1
        picks.append(record)

    if not archive:
        allocate(state,picks,t)
        events.extend(dict(event="decision",**r) for r in picks)
    return sorted(picks,key=lambda r:(r["action"]!="Paper buy",-r["estimate"])),events


def publish(folder, now, rows, candidates, fresh, medians, closed, scanned=None, evidence=None, research=None):
    root = folder/"paper"
    root.mkdir(exist_ok=True)
    file = root/"state.json"
    t = int(now.timestamp())
    state = json.loads(file.read_text()) if file.exists() else initial(t)
    if t <= state["last"]:
        return
    if "adaptive" not in state:
        state["adaptive"] = adaptive.bootstrap(folder,state["start"],initial,step)
    active = [r for r in rows if (r.get("endMs") or 0)>t*1000 and r["auction"] not in closed]
    current = {r["auction"] for r in rows}
    past = defaultdict(list)
    for uid,l in behavior.read_lots(folder,now).items():
        if uid not in current and (l["end"]<=t if l["end"] else t-l["last"]>=1800):
            past[l["sku"]].append(l["low"])
    def cents(values):
        return {k:round(v*100) for k,v in values.items() if v>0}
    picks, events = step(state,t,active,cents(candidates),fresh,cents(medians),past,scanned=int((scanned or now).timestamp()))
    stats = funnel.update(state,root,events,picks,active,candidates,medians,folder)
    report = {k:v for k,v in state.items() if k not in ("pending","positions","adaptive")}
    evidence=evidence or {}
    report["accountStats"]=stats
    report["evidence"]=evidence
    report["research"]=research or {}
    report["coverage"]={"bids":sum(map(len,evidence.values())),"models":len(evidence),
                        "usable":sum(len(v)>=3 for v in evidence.values()),
                        "matched":sum(r["bid"] is not None for r in picks)}
    report.update(learning=adaptive.summary(state["adaptive"]),pending=len(state["pending"]),positions=state["positions"][::-1],
                  active=len(active),picks=picks,models=len({x["sku"] for x in active}))
    journal = root/(now.date().isoformat()+".jsonl")
    with journal.open("a") as out:
        for event in events:
            print(json.dumps(event,separators=(",",":")),file=out)
    for path in root.glob("????-??-??.jsonl"):
        if path.stem < (now-timedelta(days=60)).date().isoformat():
            path.unlink()
    write(file,state)
    write(folder/"paper.json",report)
