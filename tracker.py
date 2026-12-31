"""Reconcile live observations with independent, exact-ID sale evidence."""
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.robotparser import RobotFileParser
from html import unescape
import json
import re
from bid_search import LINK, reference

BASE="https://www.catawiki.com"


def final(page,uid,sku):
    # Only the main, numbered lot with an explicit unambiguous English result.
    title=re.search(r"<title[^>]*>(.*?)</title>",page,re.I|re.S)
    code=rf"(?<![A-Z0-9._/-])(?:{re.escape(sku)}|{re.escape(reference(sku))})(?![A-Z0-9._/-])"
    if not title or not re.search(code,unescape(title[1]).upper()):
        return None
    page=re.sub(r"<(script|style|noscript)\b[^>]*>.*?</\1>"," ",page,flags=re.I|re.S)
    text=" ".join(unescape(re.sub("<[^>]+>"," ",page)).split())
    if not re.search(rf"\bNo\.\s*{uid}\s+Sold\b",text) or re.search(
            r"\b(current bid|not sold|reserve price not met|for parts|replica|damaged|broken|bundle)\b",text,re.I):
        return None
    if re.findall(r"\bNo\.\s*(\d{7,10})\b",text)!=[uid]:
        return None
    prices=re.findall(r"\bFinal bid\s*€\s*([\d.,]+)",text)
    if len(set(prices))!=1 or not re.fullmatch(r"[1-9]\d{0,4}|[1-9]\d?,\d{3}",prices[0]):
        return None
    return int(prices[0].replace(",",""))*100


def reconcile(state,db,now):
    import results
    stamp=int(now.timestamp())
    watching=state["watching"]
    pending=state.setdefault("unresolved",{})
    done=state["sales"]
    for uid,r in db.get("tracked",{}).items():
        if not re.fullmatch(r"\d{7,10}",uid) or uid in done or uid in watching or uid in pending:
            continue
        if not re.fullmatch(r"[A-Z0-9./-]{5,48}",r.get("sku","")):
            continue
        if type(r.get("first")) is int and 0<r["first"]<=stamp:
            watching[uid]=dict(sku=r["sku"],first=r["first"],last=r["first"],source="public search")
    records=[(sku,r,r["eur"]*100) for sku,rows in db["lots"].items() for r in rows]
    for sku,r,amount in records:
        if m:=LINK.fullmatch(r["url"]):
            resolve(state,m[1],sku,amount,r.get("checked",db["checked"]),"Catawiki")
    for uid,r in list(watching.items()):
        if stamp-r["first"]>14*86400:
            pending[uid]=watching.pop(uid)


def resolve(state,uid,sku,amount,checked,source):
    for group in ("watching","unresolved"):
        prior=state.get(group,{}).get(uid)
        if prior and prior["sku"]==sku and date.fromisoformat(checked)>=datetime.fromtimestamp(prior["first"],timezone.utc).date():
            state["sales"][uid]=dict(**prior,amount=amount,checked=checked,result=source)
            del state[group][uid]
            return


def run(folder,now,fetch):
    import results
    path=folder/"tracker.json"
    state=json.loads(path.read_text()) if path.exists() else json.loads(Path("tracker_seed.json").read_text())
    db=json.loads(Path("comparables.json").read_text())
    reconcile(state,db,now)
    for sku,rows in results.research(now).items():
        for r in rows:
            if m:=LINK.fullmatch(r["url"]):
                prior=state["watching"].get(m[1]) or state["unresolved"].get(m[1])
                if prior and r["date"]>=datetime.fromtimestamp(prior["first"],timezone.utc).date().isoformat():
                    resolve(state,m[1],sku,r["amount"],r["checked"],r["source"])
                    if m[1] in state["sales"]:
                        state["sales"][m[1]].update(archive=r["archive"],date=r["date"])
    stamp=int(now.timestamp())
    due=sorted((r.get("attempt",0),uid) for uid,r in state["watching"].items()
               if stamp-r.get("attempt",0)>=21600)
    if due and not state.get("blocked") and stamp>=state.get("retry",0):
        _,uid=due[0]
        row=state["watching"][uid]
        url=BASE+"/en/l/"+uid
        row["attempt"]=stamp
        status="no explicit result"
        try:
            if stamp-state.get("policyAt",0)>86400 or uid not in state.get("permitted",{}):
                try:
                    policy=fetch(BASE+"/robots.txt")
                except OSError as e:
                    if getattr(e,"code",0)!=404:
                        raise
                    policy=""
                if "<html" in policy.lower() or len(policy)>300000:
                    raise ValueError("Invalid policy")
                rules=RobotFileParser()
                rules.parse(policy.splitlines())
                state.update(policyAt=stamp,permitted={key:rules.can_fetch("FlipLens",BASE+"/en/l/"+key)
                                                       for key in state["watching"]})
            if not state["permitted"][uid]:
                status="policy"
                state["retry"]=stamp+86400
            else:
                value=final(fetch(url),uid,row["sku"])
                if value:
                    resolve(state,uid,row["sku"],value,now.date().isoformat(),"Catawiki")
                    status="final bid"
        except (OSError,ValueError,TimeoutError) as e:
            status=str(getattr(e,"code",type(e).__name__))
            if status in ("401","403"):
                state["blocked"]=True
            state["retry"]=stamp+(86400 if status=="429" else 3600)
        state.setdefault("checks",{})["Catawiki"]=dict(at=stamp,status=status)
    path.write_text(json.dumps(state,sort_keys=True,indent=2)+"\n")
def swiss(db, today):
    seen=set()
    for r in db.get("ricardo",[]):
        try:
            link=re.fullmatch(r"https://www\.ricardo\.ch/de/a/[a-z0-9%.-]+-(\d{10})/",r["url"])
            checked=date.fromisoformat(r["checked"])
            if not link or link[1] in seen or checked>today or r["currency"]!="CHF":
                continue
            if r.get("date") and date.fromisoformat(r["date"])>checked:
                continue
            if not re.fullmatch(r"[A-Z0-9./-]{5,48}",r["sku"]):
                continue
            if type(r["amount"])!=int or not 0<r["amount"]<10000000:
                continue
            seen.add(link[1])
            yield dict(r,source="Ricardo",cents=r["amount"])
        except (ValueError,TypeError,KeyError):
            continue


def mercari(db,today):
    seen=set()
    for r in db.get('mercari',[]):
        try:
            url=r['url']
            if url in seen or not re.fullmatch(r'https://jp[.]mercari[.]com/en/item/m[0-9]{10,12}',url):
                continue
            if type(r['yen'])!=int or not 0<r['yen']<100000000 or date.fromisoformat(r['checked'])>today:
                continue
            if not re.fullmatch(r'[A-Z0-9./-]{5,48}',r['sku']):
                continue
            seen.add(url)
            yield dict(r,source='Mercari JP',currency='JPY')
        except (TypeError,KeyError,ValueError):
            continue


def export(folder,now,catalog=None):
    import results
    db=json.loads(Path("comparables.json").read_text())
    state=json.loads((folder/"tracker.json").read_text())
    evidence={}
    results.load(now,evidence=evidence)
    extras=results.research(now)
    meta={x["url"]:x for rows in db["lots"].values() for x in rows}
    seen={m[1] for url in meta if (m:=results.LINK.fullmatch(url))}
    for rows in extras.values():
        for r in rows:
            if m:=results.LINK.fullmatch(r["url"]):
                seen.add(m[1])
    for sku,rows in evidence.items():
        for r in rows:
            for field in ("condition","kit"):
                if field in meta[r["url"]]:
                    r[field]=meta[r["url"]][field]
    for r in mercari(db,now.date()):
        extras.setdefault(r['sku'],[]).append(r)
    for r in swiss(db,now.date()):
        extras.setdefault(r["sku"],[]).append(r)
    for uid,r in state["sales"].items():
        if uid not in seen and re.fullmatch(r"\d{7,10}",uid) and r["result"]=="Catawiki":
            extras.setdefault(r["sku"],[]).append(dict(r,source="Catawiki",
                url="https://www.catawiki.com/en/l/"+uid,tracked=True,
                cents=r["amount"],condition="Observed final bid, research only"))
            seen.add(uid)
    for r in db.get("cards",[]):
        m=LINK.fullmatch(r["url"])
        if m and m[1] not in seen and type(r["eur"])==int and 0<r["eur"]<100000 and re.fullmatch(r"[A-Z0-9.-]{5,48}",r["sku"]):
            seen.add(m[1])
            extras.setdefault(r["sku"],[]).append(dict(r,source="Catawiki Sold",cents=r["eur"]*100,
                tracked=True,condition="Sold label only, no explicit final bid"))
    data=dict(catalog=catalog or {},evidence=evidence,research=extras,last=int(now.timestamp()),
              closed=state["sales"],watching=state["watching"],unresolved=len(state.get("unresolved",{})),
              checks=state.get("checks",{}),followed=sum(bool(r.get("first")) for r in state["sales"].values()))
    queue=folder/"RESALE.json"
    if queue.exists():
        data["queue"]=json.loads(queue.read_text())
    audit=folder/"economics.json"
    if audit.exists():
        data["audit"]=json.loads(audit.read_text())
    (folder/"marketplace.json").write_text(json.dumps(data,sort_keys=True,separators=(",",":"))+"\n")
    return data["followed"],len(data["watching"])
