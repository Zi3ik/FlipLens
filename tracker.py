"""Read one public Tempus Europa catalogue at a time. Never follow referral links."""
from datetime import date, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import unquote
from urllib.robotparser import RobotFileParser
import calendar
import json
import re

BASE = "https://tempuseuropa.com"
PAGES = ("emporio-armani", "maurice-lacroix/aikon", "orient", "citizen",
         "emporio-armani/sea-explorer-automatic", "maurice-lacroix",
         "emporio-armani/explorer", "emporio-armani/meccanico")
LINK = re.compile(r'https://www\.catawiki\.com/en/l/(\d{7,10})-([a-z0-9-]+)')
ROW = re.compile(r'<tr\b[^>]*>(.*?)</tr\s*>', re.I | re.S)
HREF = re.compile(r"""\bhref\s*=\s*["']([^"']+)["']""", re.I)


def plain(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def targets(raw):
    for href in HREF.findall(raw):
        href = unescape(href)
        redirect = re.fullmatch(r'(?:https://tempuseuropa\.com)?/ir/([a-z-]+)l(\d+)\?u=([^&]+)',href)
        if redirect:
            link = LINK.fullmatch(unquote(redirect[3]))
            if link and link[1] == redirect[2]:
                yield redirect[1], link[1], link[2]


def parse(page, known, today):
    # A model in a related link must not leak into another row.
    refs = {s.lower().replace(".", "-"):s for s in known if
            re.fullmatch(r"[A-Z0-9.-]{5,48}",s) and re.search(r"\d",s)}
    def match(slug):
        found = [s for key,s in refs.items() if "-"+key+"-" in "-"+slug+"-"]
        return found[0] if len(found)==1 else None
    opened, closed = {}, {}
    parts = re.split("latest sales",page,flags=re.I)
    for tag,uid,slug in targets(parts[0]):
        sku = match(slug)
        if tag=="en-usado-" and sku:
            opened[uid]=sku
    if len(parts)<2:
        return opened, closed
    for raw in ROW.findall(parts[-1]):
        links=set(targets(raw))
        if len(links)!=1:
            continue
        tag,uid,slug=links.pop()
        sku=match(slug)
        if not sku or tag!="precio-":
            continue
        cells=[plain(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td\s*>",raw,re.I|re.S)]
        dates=[m for c in cells if (m:=re.fullmatch(r"(\d{1,2}) ([A-Z][a-z]{2})",c))]
        amounts=[m for c in cells if (m:=re.fullmatch(r"€\s*([1-9]\d{0,4})",c))]
        codes=re.findall(r"\bRef\.\s*([A-Za-z0-9.-]+)", " ".join(cells),re.I)
        if len(dates)!=1 or len(amounts)!=1 or len(codes)!=1 or codes[0].upper().replace(".","-")!=sku.replace(".","-"):
            continue
        if not re.search(r"\bno reserve\b",plain(raw),re.I) or re.search(
            r"\b(?:damaged|broken|parts|replica|defect|bundle|repair|lot of|current bid)\b",plain(raw),re.I):
            continue
        try:
            month=list(calendar.month_abbr).index(dates[0][2])
            day=date(today.year,month,int(dates[0][1]))
            if day>today:
                day=day.replace(year=today.year-1)
        except ValueError:
            continue
        if (today-day).days<=31:
            closed[uid]=dict(sku=sku,date=day.isoformat(),amount=int(amounts[0][1])*100)
    return opened, closed


def apply(state, page, known, now, source):
    opened,closed=parse(page,known,now.date())
    stamp=int(now.timestamp())
    watching=state["watching"]
    sales=state["sales"]
    for uid,sku in opened.items():
        if uid not in sales and uid not in closed:
            watching.setdefault(uid,dict(sku=sku,first=stamp,source=source))["last"]=stamp
    for uid,row in closed.items():
        prior=watching.get(uid)
        if prior and (prior["sku"]!=row["sku"] or date.fromisoformat(row["date"]) <
                      now.date()-timedelta(days=(stamp-prior["first"])//86400+1)):
            continue
        sales.setdefault(uid,dict(**row,archive=source,checked=now.date().isoformat(),
                                   first=prior["first"] if prior else None))
        watching.pop(uid,None)
    for uid in list(watching):
        if stamp-watching[uid]["last"]>14*86400:
            state.setdefault("unresolved",{})[uid]=watching.pop(uid)
    for uid in sales:
        state.get("unresolved",{}).pop(uid,None)
    return len(opened),len(closed)


def run(folder,now,fetch):
    path=folder/"tracker.json"
    state=json.loads(path.read_text()) if path.exists() else json.loads(Path("tracker_seed.json").read_text())
    stamp=int(now.timestamp())
    if stamp<state.get("next",0):
        return
    index=state.get("cursor",0)%len(PAGES)
    source=PAGES[index]
    url=BASE+"/en/used/"+source
    known=set(re.findall(r"^\| ([A-Z0-9.-]{5,48}) \|",(folder/"LOOKUP.md").read_text(),re.M))
    known.update(json.loads(Path("comparables.json").read_text())["lots"])
    state["next"]=stamp+1500
    state["cursor"]=(index+1)%len(PAGES)
    status=dict(at=stamp)
    try:
        if stamp-state.get("robotsAt",0)>86400:
            try:
                policy=fetch(BASE+"/robots.txt")
            except OSError as e:
                if getattr(e,"code",0)!=404:
                    raise
                policy=""
            rules=RobotFileParser()
            rules.parse(policy.splitlines())
            state["allowed"]=[p for p in PAGES if rules.can_fetch("FlipLens",BASE+"/en/used/"+p)]
            state["robotsAt"]=stamp
        if source not in state["allowed"]:
            status["status"]="policy"
        else:
            page=fetch(url)
            live,closed=apply(state,page,known,now,source)
            status.update(status="ok" if live+closed else "no matches",live=live,closed=closed,
                          links=sum(1 for _ in targets(page)),rows=len(ROW.findall(page)))
    except (OSError,ValueError,TimeoutError) as e:
        status["status"]=str(getattr(e,"code",type(e).__name__))
        state["next"]=stamp+(86400 if status["status"] in ("403","429") else 3600)
    state.setdefault("checks",{})[source]=status
    path.write_text(json.dumps(state,sort_keys=True,indent=2)+"\n")
