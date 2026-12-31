"""Observed auction lows and sampled Sweetspot closures. No inferred sales."""
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median, mean

ENDED = re.compile(r'id:"([a-f0-9-]{36})",priceAlgorithm:"[^"]+",state:"ended",duration:(\d+),startAt:"([^"]+)",endedAt:"([^"]+)",.{1,430}?sku:"([a-zA-Z0-9._/-]{3,48})"')


def close_record(page, uid, sku, now):
    for key, planned, start, end, ref in ENDED.findall(page):
        if uid != key or sku != ref.upper():
            continue
        a, b = [datetime.fromisoformat(x.replace("Z","+00:00")) for x in (start,end)]
        if a.tzinfo and b.tzinfo and a < b <= now and (b-a).total_seconds() <= int(planned)+5:
            return dict(sku=sku, ended=int(b.timestamp()), seconds=round((b-a).total_seconds(),2))
    return None


def read_lots(folder, now, cutoff=None):
    lots = {}
    cutoff = cutoff or now-timedelta(hours=24)
    for offset in range((now.date()-cutoff.date()).days+1):
        day = cutoff.date()+timedelta(days=offset)
        for prefix in ("","google-"):
            path = folder / f"{prefix}{day}.jsonl"
            if not path.exists():
                continue
            with path.open() as stream:
                for line in stream:
                    row = json.loads(line)
                    stamp = datetime.fromisoformat(row["time"])
                    if not cutoff <= stamp <= now:
                        continue
                    t = int(stamp.timestamp())
                    for x in row["lots"]:
                        uid, sku = x["auction"], x["sku"]
                        cents = round(x["price"]*100)
                        if cents <= 0:
                            continue
                        lot = lots.setdefault(uid, dict(sku=sku,low=cents,first=t,last=t,end=0))
                        if lot["sku"] != sku:
                            lot["invalid"] = True
                        lot["low"] = min(lot["low"],cents)
                        lot["first"] = min(lot["first"],t)
                        lot["last"] = max(lot["last"],t)
                        lot["end"] = max(lot["end"],(x.get("endMs") or 0)//1000)
    return {k:v for k,v in lots.items() if not v.get("invalid")}


def sample(folder, now, lots, fetch):
    path = folder/"closures.json"
    epoch = int(now.timestamp())
    saved = json.loads(path.read_text()) if path.exists() else {}
    saved = {k:v for k,v in saved.items() if epoch-30*86400 < v["ended"] <= epoch}
    # Sample without using price. Prioritize recurring references with few verified endings.
    coverage = defaultdict(int)
    for r in saved.values():
        coverage[r["sku"]] += 1
    groups = defaultdict(list)
    for uid,l in lots.items():
        if uid not in saved and re.fullmatch(r"[a-f0-9-]{36}",uid) and 0 <= epoch-l["end"] < 600:
            groups[l["sku"]].append(uid)
    from collections import Counter
    counts = Counter(l["sku"] for l in lots.values())
    order = sorted(groups,key=lambda sku:((1+coverage[sku])/counts[sku],sku))
    attempts=0
    for sku in order[:4]:
        uid = max(groups[sku],key=lambda k:lots[k]["end"])
        attempts+=1
        try:
            page = fetch("https://sweetspot.auction/de/auctions/"+uid)
            outcome = close_record(page,uid,sku,now)
            if outcome:
                saved[uid]=outcome
        except (ValueError,OSError,TimeoutError) as exc:
            if getattr(exc,"code",None) in (403,429) or isinstance(exc,TimeoutError):
                break
    path.write_text(json.dumps(saved,sort_keys=True,separators=(",",":"))+"\n")
    return saved,attempts


def summarize(lots, saved, now):
    groups, duration = defaultdict(list),defaultdict(list)
    epoch=int(now.timestamp())
    for item in saved.values():
        duration[item["sku"]].append(item["seconds"])
    for uid,l in lots.items():
        ready = uid in saved or (l["end"] <= epoch if l["end"] else epoch-l["last"] >= 1800)
        groups[l["sku"]].append((l["first"],l["low"] if ready else None,l["last"]>l["first"]))
    models={}
    for sku,rows in sorted(groups.items()):
        rows.sort(key=lambda row: row[0])
        lows = [v for _,v,_ in rows if v is not None]
        times = sorted(duration[sku])
        stats = dict(count=len(rows),n=len(lows),repeat=sum(r[2] for r in rows),
                     closes=len(times),seconds=round(median(times)) if times else None)
        # [seconds before report at first sighting, observed low in cents or pending].
        stats["series"] = [[epoch-start,price] for start,price,_ in rows]
        if len(rows)>=3:
            stats["gap"]=round(median(b[0]-a[0] for a,b in zip(rows,rows[1:])))
        if lows:
            stats.update(mean=round(mean(lows)/100,2),median=median(lows)/100,
                         low=min(lows)/100,high=max(lows)/100)
        if len(times)>=30:
            stats["durations"]=times
        models[sku]=stats
    return models



def periods(folder, now, saved, lots):
    # Rebuild closed days once per UTC day. The last two UTC dates can
    # still receive late Google readings and are recomputed every scan.
    midnight = now.replace(hour=0,minute=0,second=0,microsecond=0)
    boundary = midnight-timedelta(days=1)
    recent = read_lots(folder, now, boundary)

    root = folder/"charts"
    root.mkdir(exist_ok=True)
    tag = midnight.date().isoformat()
    paths = [root/f"{tag}-{i}.json" for i in range(16)]
    bridge = root/f"{tag}-bridge.json"
    if not bridge.exists() or not all(p.is_file() for p in paths):
        old = read_lots(folder,boundary-timedelta(microseconds=1),midnight-timedelta(days=30))
        # A lot spanning midnight belongs to the newer batch only.
        overlaps = {uid:old.pop(uid) for uid in recent if uid in old}
        bridge.write_text(json.dumps(overlaps,sort_keys=True))
        shards = [{} for _ in paths]
        for sku,s in summarize(old,saved,midnight).items():
            shards[sum(map(ord,sku))%16][sku] = s["series"]
        for path,shard in zip(paths,shards):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(shard,separators=(",",":"))+"\n")
            tmp.replace(path)
    for path in root.glob("????-??-??-*.json"):
        if path.name[:10] < boundary.date().isoformat():
            path.unlink()
    for uid,prior in json.loads(bridge.read_text()).items():
        if uid in recent and recent[uid]["sku"] == prior["sku"]:
            recent[uid]["first"] = prior["first"]
            recent[uid]["low"] = min(prior["low"], recent[uid]["low"])
    # Substitute a full series only for models with a lot crossing the 24h cutoff.
    replace = {v["sku"] for u,v in recent.items() if u in lots and v != lots[u]}
    extra = summarize({u:v for u,v in recent.items() if u not in lots or v["sku"] in replace},saved,now)
    result = {"extra":{sku:s["series"] for sku,s in extra.items()}, "replace":sorted(replace)}
    if any(p.stat().st_size>3 for p in paths):
        result["archive"] = tag
    return result

def publish(folder,now,fetch):
    lots = read_lots(folder,now)
    saved,attempts = sample(folder,now,lots,fetch)
    models = summarize(lots,saved,now)
    data = {"time":now.isoformat(),"models":models}
    try:
        data.update(periods(folder,now,saved,lots))
    except (ValueError,TypeError,KeyError,OSError) as exc:
        print("Longer chart windows unavailable",type(exc).__name__)
    (folder/"behavior.json").write_text(json.dumps(data,separators=(",",":"))+"\n")
    lines = ["# Sweetspot auction patterns", "",f"Updated {now:%Y-%m-%d %H:%M UTC}. Last 24 hours · {len(lots)} unique auctions · {len(models)} references.",
             "", "Each auction contributes its lowest observed ask once, after its scheduled end, confirmed close or 30 minutes without a sighting when no schedule exists. Short auctions and lower prices between scans can be missed. These are not sale prices.",
             "", "Gap measures time between first sightings. Duration uses only sampled start and end timestamps confirmed by Sweetspot over 30 days. The sample favors frequent references and may not represent every auction.",
             "",f"{len(saved)} verified endings in the sample · {attempts} checks this run.","",
             "| Reference | Seen | Lows | Mean € | Median € | Min € | Max € | Median gap (min) | Verified ends | Median length (s) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for sku,s in sorted(models.items(),key=lambda x:-x[1]["count"]):
        prices=" | ".join(f"{s[k]:.2f}" if k in s else "—" for k in ("mean","median","low","high"))
        gap=f"{s['gap']/60:.1f}" if "gap" in s else "—"
        length=s["seconds"] if s["closes"]>=3 else "—"
        lines.append(f"| {sku} | {s['count']} | {s['n']} | {prices} | {gap} | {s['closes']} | {length} |")
    (folder/"BEHAVIOR.md").write_text("\n".join(lines)+"\n")
    return f"[Auction patterns](history/BEHAVIOR.md) · {sum(s['n']>=5 for s in models.values())} references with 5+ lows · {len(saved)} verified endings in the 30-day sample"
