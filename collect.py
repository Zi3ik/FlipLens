"""Public watch quotes for research. Python 3.11+, standard library only."""
import os
import math
import backup
import behavior
import tracker
import model_search
import paper
import replay
import results
import catalogues
import pricebook
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import html
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

CATALOG = "https://sweetspot.auction/de/categories/watches"
SHOP = "https://www.idealo.de/preisvergleich/OffersOfProduct/"
DATA = Path("observations.json")


def get(url, limit=5_000_000):
    request = Request(url, headers={"User-Agent": "FlipLens/1.0 (+https://github.com/Zi3ik/FlipLens)",
                                    "Accept-Language": "de-AT,de;q=0.9"})
    with urlopen(request, timeout=15) as res:
        if not res.url.startswith("https://" + url.split("/")[2] + "/"):
            raise ValueError("Unexpected redirect")
        if res.status != 200:
            raise ValueError(f"Unexpected response {res.status}")
        body = res.read(limit+1)
        if len(body)>limit:
            raise ValueError("Oversized response")
        return body.decode("utf-8", "replace")


def plain(s):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", s)).split())


def prices(text):
    return [int(s.replace(".", "").replace(",", "")) / 100
            for s in re.findall(r"([0-9][0-9.]*,\d\d)\s*€", text)]


def items(page, closed=None):
    # Join public product references and visible prices by auction ID.
    refs = dict(re.findall(r'id:"([a-f0-9-]{36})",priceAlgorithm:.{1,430}?sku:"([^"]+)"', page))
    deadlines = {}
    for key, seconds, start in re.findall(r'id:"([a-f0-9-]{36})",priceAlgorithm:"[^"]+",state:"active",duration:(\d+),startAt:"([^"]+)",endedAt:null',page):
        try:
            deadlines[key] = int((datetime.fromisoformat(start.replace("Z","+00:00")).timestamp()+int(seconds))*1000)
        except (ValueError, OverflowError):
            continue
    seen = set()
    for uid, body in re.findall(r'<a [^>]*href="[^"]*/auctions/([a-f0-9-]{36})"[^>]*>(.*?)</a>', page, re.S):
        sku = refs.get(uid, "")
        if uid in seen or not re.fullmatch(r"[A-Za-z0-9._/-]{3,48}", sku):
            continue
        text = plain(body)
        if closed is not None and re.search("beendet bei|ended at", text, re.I):
            # Accept a closure only if all explicit labels point to the same amount.
            endings = re.findall(r"(?:beendet bei|ended at)\s*([0-9][0-9.]*,\d\d\s*€)", text, re.I)
            values = set(prices(" ".join(endings)))
            if len(values) == 1 and min(values) > 0:
                closed[uid] = {"sku": sku.upper(), "price": values.pop()}
            continue
        values = prices(text)
        if len(values) != 2 or not 0 < values[0] <= values[1] or re.search("beendet|beginnt|ended|starts", text, re.I):
            continue
        seen.add(uid)
        yield {"sku": sku.upper(), "price": values[0], "rrp": values[1], "auction": uid, **({"endMs":deadlines[uid]} if uid in deadlines else {})}


HISTORY = Path("history")


def archive(snapshot):
    HISTORY.mkdir(exist_ok=True)
    file = HISTORY / (snapshot["time"][:10] + ".jsonl")
    with file.open("a", encoding="utf-8") as out:
        print(json.dumps(snapshot, separators=(",", ":"), allow_nan=False), file=out)


def history(now):
    cutoff = now - timedelta(days=30)
    files = sorted(HISTORY.glob("????-??-??.jsonl"))
    if not files and DATA.exists():
        for entry in json.loads(DATA.read_text()):
            if datetime.fromisoformat(entry["time"]) > cutoff:
                archive(entry)
        files = sorted(HISTORY.glob("????-??-??.jsonl"))
    for file in files:
        if file.stem < cutoff.date().isoformat():
            if file.stem < (now-timedelta(days=60)).date().isoformat():
                file.unlink()
            continue
        with file.open(encoding="utf-8") as lines:
            for line in lines:
                row = json.loads(line)
                if datetime.fromisoformat(row["time"]) > cutoff:
                    yield row


def delta(last, rows):
    old = {r["auction"]: r for r in last}
    current = {r["auction"]: r for r in rows}
    return (len(current.keys() - old.keys()),
            {k: round(current[k]["price"] - old[k]["price"], 2)
             for k in current.keys() & old.keys()},
            [v for k, v in old.items() if k not in current])


BRANDS = {
    "fossil": r"(?:FS|ES|ME|CE)\d{4}",
    "diesel": r"DZ\d{4}",
    "michael-kors": r"MK\d{4}",
    "armani": r"(?:AX|AR)\d{4,5}",
    "citizen": r"[A-Z]{2}\d{4}-[A-Z0-9]{3}",
}
PER_STORE = 5
UTC = timezone.utc


def source_error(exc):
    return str(getattr(exc, "code", None) or type(exc).__name__)


def retrieve(url, attempts=2):
    """Retry temporary connection and gateway errors. Never retry denied requests."""
    for attempt in range(attempts):
        try:
            return get(url)
        except OSError as exc:
            if attempt + 1 == attempts or getattr(exc, "code", None) not in (None, 408, 500, 502, 503, 504):
                raise
            time.sleep(3 * (attempt + 1))



def watch_models(page):
    brands = dict(re.findall(r'id:"([a-f0-9-]{36})",slug:"[^"]+",name:"([^"]{1,100})"',page))
    found = {}
    for part in page.split('brandId:"')[1:]:
        match = re.match(r'([a-f0-9-]{36})",sku:"([a-zA-Z0-9._/-]{3,48})",name:("(?:[^"\\]|\\.){1,240}")',part)
        if not match or match[1] not in brands or 'category:"Uhren"' not in part[:5000]:
            continue
        try:
            name = json.loads(match[3])
        except ValueError:
            continue
        photos = re.findall(r'url:"(https://cdn\.sweetspot\.auction/p/[\w./%-]+\.webp)"',part[:8500])
        found[match[2].upper()] = dict(brand=brands[match[1]],name=name,photos=list(dict.fromkeys(photos))[:8])
    return found


def save_models(page, observed, folder):
    path = folder / 'models.json'
    known = json.loads(path.read_text()) if path.exists() else {}
    lookup = folder / 'LOOKUP.md'
    if lookup.exists():
        observed.update(re.findall(r'^\| ([A-Z0-9._/-]{3,48}) \| \d+ \|',lookup.read_text(),re.M))
    models = watch_models(page)
    for sku in set(known) | observed:
        if sku in models or sku not in known:
            known[sku] = models.get(sku)
    folder.mkdir(exist_ok=True)
    path.write_text(json.dumps(known,sort_keys=True,ensure_ascii=False,indent=1)+'\n')

def auction_quotes(errors, watched):
    closed, active, tags = {}, {}, {}
    try:
        page = retrieve(CATALOG, 3)
        active = {r["auction"]: r for r in items(page, closed)}
    except (OSError, ValueError) as exc:
        raise RuntimeError("Cannot sample catalogue: " + source_error(exc)) from exc
    if not active:
        raise RuntimeError("Catalogue contains no valid EUR watches. Previous data preserved.")
    tags["catalogue"] = len(active)
    # First-page cards are most useful for discovery. Brand pages supplement
    # coverage only when their visible card has a known watch reference.
    for brand, pattern in BRANDS.items():
        if not any(re.fullmatch(pattern, sku) for sku in watched):
            continue
        time.sleep(2)
        try:
            added = 0
            extra_closed = {}
            sub = retrieve("https://sweetspot.auction/de/brands/" + brand, 1)
            for row in items(sub, extra_closed):
                if not re.fullmatch(pattern, row["sku"]):
                    continue
                uid = row["auction"]
                if uid in closed or uid in active:
                    continue
                active[uid] = row
                added += 1
            for uid, v in extra_closed.items():
                if re.fullmatch(pattern, v["sku"]):
                    closed[uid] = v
                    active.pop(uid, None)
            tags[brand] = added
        except (OSError, ValueError) as exc:
            errors.append(brand + " feed unavailable: " + source_error(exc))
            if getattr(exc, "code", None) in (403, 429):
                break
    try:
        save_models(page,{l["sku"] for l in active.values()},HISTORY)
    except (OSError,ValueError,TypeError):
        errors.append("Watch metadata unavailable")
    return list(active.values()), closed, tags


def micro_price(page, sku):
    """Single-product schema.org microdata used by Uhrenlounge."""
    if len(re.findall(r'itemtype="https?://schema.org/Product"',page)) != 1:
        return None
    attrs = {}
    for tag in re.findall(r'<(?:span|link|meta) [^>]+>', page, re.I):
        fields = dict(re.findall(r'(itemprop|content|href)="([^"]+)"', tag))
        key = fields.get("itemprop")
        if key in {"mpn","price","priceCurrency","availability","itemCondition"}:
            if key in attrs:
                return None
            attrs[key] = fields.get("content",fields.get("href",""))
    if (catalogues.model_key(attrs.get("mpn","")) != catalogues.model_key(sku)
            or attrs.get("priceCurrency") != "EUR"
            or not attrs.get("availability","").endswith("/InStock")
            or not attrs.get("itemCondition","").endswith("/NewCondition")):
        return None
    try:
        price = float(attrs["price"])
        return price if 0 < price < 100000 else None
    except (ValueError, KeyError):
        return None


def retail_price(page, sku):
    values = []
    for raw in re.findall(r"""<script[^>]+type=['"]application/ld[+]json['"][^>]*>(.*?)</script>""", page, re.S | re.I):
        try:
            root = json.loads(raw)
        except ValueError:
            continue
        nodes = root if isinstance(root, list) else [root]
        if isinstance(root, dict) and isinstance(root.get("@graph"), list):
            nodes = nodes + root["@graph"]
        for product in nodes:
            if not isinstance(product, dict) or product.get("@type") != "Product":
                continue
            name = str(product.get("name", "")).upper()
            # Accept a matching manufacturer's reference when the title omits it.
            key=catalogues.model_key(sku)
            title_match=re.search(r"(?<![A-Z0-9])"+re.escape(key)+r"(?![A-Z0-9]|[-/][A-Z0-9])",catalogues.model_key(name))
            mpn=catalogues.model_key(str(product.get('mpn') or '').strip())
            if not title_match and (key.isdigit() or mpn!=key):
                continue
            if not title_match and re.search(r"(?<![A-Z0-9])(?:[A-Z]{1,5}[-.]?)?\d{4,}[A-Z0-9./-]*",name):
                continue
            if re.search(r"ERSATZBAND|ERSATZARMBAND|WATCH STRAP|PROTECTOR|BRACELET ONLY|WATCH BAND|REPLACEMENT BAND", name):
                continue
            offers = product.get("offers", {})
            for offer in offers if isinstance(offers, list) else [offers]:
                if not isinstance(offer, dict) or offer.get("priceCurrency") != "EUR":
                    continue
                if not str(offer.get("availability")).endswith("/InStock"):
                    continue
                if not str(offer.get("itemCondition", "/NewCondition")).endswith("/NewCondition"):
                    continue
                try:
                    value = float(offer.get("price"))
                except (TypeError, ValueError):
                    continue
                if 0 < value < 100000:
                    values.append(value)
    return min(values) if values else micro_price(page, sku)


def plan_checks(now, records, options, rows, counts):
    """Limit each store independently and rotate after unavailable products."""
    latest, host_pause = {}, set()
    for rec in records:
        when = datetime.fromisoformat(rec["time"])
        if now-when < timedelta(hours=2):
            host_pause.update(rec.get("paused", []))
        for sku in rec.get("attempted",rec["shops"].keys()):
            latest[sku] = (when, rec.get("checked_urls",rec.get("links",{})).get(sku),
                           sku in rec["shops"])
    live = {r["sku"] for r in rows}
    jobs = {host:[] for host in catalogues.PATHS}
    priority = sorted(options, key=lambda k:(k not in live, k not in counts, k in latest,
                                             -counts.get(k,0), k))
    for sku in priority:
        urls = options[sku]
        if sku in latest:
            when, lastlink, success = latest[sku]
            if now - when < timedelta(hours=4 if success else 1):
                continue
            if lastlink in urls:
                start = (urls.index(lastlink) + int(not success)) % len(urls)
                urls = urls[start:] + urls[:start]
        for url in urls:
            host = url.split("/")[2].removeprefix("www.")
            if host in host_pause or host not in jobs or len(jobs[host]) >= PER_STORE:
                continue
            if catalogues.matches(host,url,sku):
                jobs[host].append((sku,url))
                break

    return jobs


def market(now, records, options, rows, errors, counts):
    jobs = plan_checks(now, records, options, rows, counts)

    def read_store(pair):
        host, tasks = pair
        results, blocked = [], False
        for sku,url in tasks:
            time.sleep(3)
            try:
                page = retrieve(url,1)
                if len(page) < 1000:
                    raise ValueError("Incomplete page")
                value = retail_price(page,sku)
                results.append((sku,url,value))
            except (OSError,ValueError) as exc:
                if getattr(exc,"code",None) in (404,410):
                    results.append((sku,url,None))
                    continue
                blocked = True
                break
        return host, results, blocked

    quotes, links, checked, paused = {}, {}, {}, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for host,results,blocked in pool.map(read_store,jobs.items()):
            if blocked:
                paused.append(host)
                errors.append(host + " temporarily unavailable. Pausing checks for two hours.")
            for sku,url,value in results:
                checked[sku] = url
                if value is not None:
                    quotes[sku],links[sku] = value,url
    return quotes,links,checked,paused


def run_meta():
    trigger = os.environ.get("GITHUB_EVENT_NAME", "local")
    if trigger not in {"schedule", "workflow_dispatch", "push", "local"}:
        trigger = "other"
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    return {"event": trigger, "run": run_id if run_id.isdigit() else "",
            "sample": int(os.getenv("FLIP_SAMPLE", "1"))}


def collect():
    now = datetime.now(timezone.utc)
    records, previous, count = [], {}, 0
    last, samples = None, []
    unique = {}
    meta = run_meta()
    for entry in history(now):
        count += 1
        if entry["lots"]:
            samples.append((datetime.fromisoformat(entry["time"]), entry.get("event"), entry.get("run")))
        if now-timedelta(hours=24) <= datetime.fromisoformat(entry["time"]) <= now:
            unique.update({r["auction"]:r["sku"] for r in entry["lots"]})
        if entry.get("retail_checked") or entry["shops"] or entry.get("paused"):
            records.append({k: v for k, v in entry.items() if k != "lots"})
        if entry["lots"]:
            last = entry
        for lot in entry["lots"]:
            previous.setdefault(lot["sku"], {})[lot["auction"]] = lot["price"]
    sources = json.loads(Path("sources.json").read_text())
    retailers = json.loads(Path("retailers.json").read_text())
    errors = []
    rows, closed, tags = auction_quotes(errors, retailers)
    unique.update({r["auction"]:r["sku"] for r in rows})
    google_info = backup.update()
    for day in (now.date()-timedelta(days=1),now.date()):
        file = HISTORY / f"google-{day}.jsonl"
        if file.exists():
            with file.open() as stream:
                for line in stream:
                    rec = json.loads(line)
                    if now-timedelta(hours=24) <= datetime.fromisoformat(rec["time"]) <= now:
                        unique.update({r["auction"]:r["sku"] for r in rec["lots"]})
    counts = Counter(unique.values())
    if Path("initial-offers.json").exists():
        records += [r for r in json.loads(Path("initial-offers.json").read_text())
                    if now-timedelta(days=30) < datetime.fromisoformat(r["time"]) <= now]
        records.sort(key=lambda h:h["time"])
    models = set(previous) | set(counts) | set(retailers)
    options = catalogues.refresh(now,models,retailers,lambda url:get(url,20_000_000),errors)
    retailers = {k:v[0] for k,v in options.items()}
    shops, links, checked, paused = market(now,records,options,rows,errors,counts)
    attempted = list(checked)
    check_retail = bool(attempted)
    base = json.loads(Path("reference.json").read_text())
    cached = {}
    observed = {}
    for h in sorted([base] + records,key=lambda r:datetime.fromisoformat(r["time"])):
        for sku in h.get("attempted", []):
            cached.pop(sku, None)
        if now - timedelta(days=7) <= datetime.fromisoformat(h["time"]) <= now:
            for sku, v in h["shops"].items():
                if sku not in shops:
                    observed[sku] = h["time"]
                    cached[sku] = (v, h["time"][:16] + " UTC", h.get("links", {}).get(sku, SHOP + sources.get(sku, "")))
    for sku in attempted:
        cached.pop(sku, None)
    if check_retail and not shops:
        errors.append("No matching retail quotes.")
    if not rows:
        raise RuntimeError("No valid catalogue. Previous report preserved. " + "; ".join(errors))
    stamp = now.astimezone(ZoneInfo("Europe/Vienna")).strftime("%Y-%m-%d %H:%M:%S %Z")
    added, changes, missing = delta(last["lots"] if last else [], rows)
    missing = [v for v in missing if v["auction"] not in closed]
    gap = (now - datetime.fromisoformat(last["time"])).total_seconds() if last else None
    gap_text = f"{int(gap//60)}m {int(gap%60)}s" if gap is not None else "first sample"
    candidates = {k: v[0] for k, v in cached.items()}
    candidates.update(shops)
    matched = sum(r["sku"] in candidates for r in rows)
    evidence = {}
    _, bid_medians, _ = results.load(now,evidence=evidence)
    def scenario(row):
        retail = candidates.get(row["sku"])
        return 0.8 * retail * 0.86 - 18 - row["price"] if retail else None

    def rank(row):
        mid = bid_medians.get(row["sku"])
        result = replay.surplus(mid,row["price"],100)/100 if mid else scenario(row)
        return (result is None, -(result or 0), row["price"])

    samples.append((now, meta["event"], meta["run"]))
    today = [x for x in samples if now - timedelta(hours=24) <= x[0] <= now]
    gaps = [(b[0]-a[0]).total_seconds() for a,b in zip(today, today[1:])]
    dispatch_count = len({run for _, event, run in today if event == "workflow_dispatch" and run})
    scheduled = [x for x in today if x[1] == "schedule"]
    run_count = len({x[2] for x in scheduled if x[2]})
    md = ["# FlipLens · EUR market report", "", stamp + " · GitHub scan interval: " + gap_text, "",
          f"{len(rows)} auction quotes · {matched} retail matches · {count+1} snapshots over 30 days", "",
          f"**{added} new** · {len(changes)} seen again · {sum(v < 0 for v in changes.values())} lower · {len(missing)} missing · {len(closed)} explicit closes",
          "", "Sampled asking prices. Disappearance does not confirm a sale or a closing price.", ""]
    trigger = meta["event"] if meta["sample"] == 1 else "follow-up from " + meta["event"]
    link = f"https://github.com/Zi3ik/FlipLens/actions/runs/{meta['run']}"
    if meta["run"]:
        trigger = f"[{trigger}]({link})"
    md += ["## GitHub scan history", "",
           f"Latest trigger: {trigger} · Sample {meta['sample']} · Target interval: 5 min", "",
           f"Past 24h: **{len(today)} samples** · **{dispatch_count} dispatch runs (timer or manual)** · **{run_count} scheduled runs (GitHub cron)** · {sum(v>420 for v in gaps)} gaps over 7 min", ""]
    if gaps:
        md.extend([f"Median interval {median(gaps)/60:.1f} min · Largest gap {max(gaps)/60:.1f} min", ""])
    md += [f"{tags['catalogue']} first-page quotes · {len(rows) - tags['catalogue']} net additions from brand pages · {len(shops)} new shop quotes from {len(attempted)} checks", ""]
    if gap is not None and gap > 420:
        md.extend(["> Sampling gap exceeded seven minutes. Short auctions may be absent.", ""])
    untagged = sum(x[1] is None for x in today)
    if untagged:
        md.extend([f"{untagged} older samples have no trigger metadata and are excluded from the scheduled run count.", ""])

    md.extend("> " + e for e in sorted(set(errors)))
    md.extend(["", "## Auction snapshot", "",
               "Break-even covers the ask, €18 costs and a 14% resale fee. Retail scenario assumes resale at 80% of the shop quote. Bid scenario uses the historical median final bid when available and takes precedence in sorting. Both exclude tax, SVS and labour.", "",
               "| Reference | Ask € | Change € | List € | Previous median € | Shop € | Break-even sale € | Retail scenario € | Bid scenario € |",
               "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    def fmt(x):
        return "—" if x is None else f"{x:.2f}"
    for r in sorted(rows, key=rank):
        break_even = math.ceil((round(r["price"] * 100) + 1800) * 100 / 86) / 100
        sku, uid = r["sku"], r["auction"]
        bid = replay.surplus(bid_medians[sku],r["price"],100)/100 if sku in bid_medians else None
        prev = [v for k, v in previous.get(sku, {}).items() if k != uid]
        prior = median(prev) if len(prev) >= 3 else None
        ref = f"[{sku}](https://sweetspot.auction/de/auctions/{uid})"
        diff = f"{changes[uid]:+.2f}" if uid in changes else "new"
        shop = fmt(candidates.get(sku)) + ("†" if sku in cached else "")
        md.append(f"| {ref} | {r['price']:.2f} | {diff} | {r['rrp']:.2f} | {fmt(prior)} | {shop} | {fmt(break_even)} | {fmt(scenario(r))} | {fmt(bid)} |")
    if closed:
        md.extend(["", "## Closing amounts shown by the catalogue", "",
                   "A displayed close is not proof of purchase.", "",
                   "| Reference | Close € |", "|---|---:|"])
        for uid, v in closed.items():
            md.append(f"| [{v['sku']}](https://sweetspot.auction/de/auctions/{uid}) | {v['price']:.2f} |")
    if missing:
        md.extend(["", "## Missing since previous sample", "",
                   "Last seen at " + last["time"][:19] + " UTC. Final price unknown.", "",
                   "| Reference | Last observed ask € |", "|---|---:|"])
        for r in sorted(missing, key=lambda x: x["price"]):
            md.append(f"| [{r['sku']}](https://sweetspot.auction/de/auctions/{r['auction']}) | {r['price']:.2f} |")
    md.extend(["", "## Retail watchlist", "", "| Model | Quote € | Previous median € |", "|---|---:|---:|"])
    for sku in sorted(set(sources) | set(retailers) | set(candidates)):
        past = [h["shops"][sku] for h in records if sku in h["shops"]]
        u = links.get(sku) or retailers.get(sku) or SHOP + sources.get(sku,"")
        display = fmt(shops.get(sku))
        if sku in cached:
            value, date, u = cached[sku]
            display = fmt(value) + " (cached " + date + ")"
        md.append(f"| [{sku}]({u}) | {display} | {fmt(median(past) if past else None)} |")
    md.extend(["", "† marks a cached quote up to 7 days old. These are individual offers, not market minima.", "", "Scenario assumes 80% of retail, 14% selling fees and €18 total costs. Before tax, SVS and time.",
               "Auction medians use the last observed ask of at least three other auctions for that SKU."])
    snapshot = {**meta, "attempted": attempted, "checked_urls":checked, "paused":paused, "feeds": tags, "time": now.isoformat(), "lots": rows, "shops": shops,
                "closed": closed, "retail_checked": check_retail, "links": {k: links[k] for k in shops}}
    archive(snapshot)
    # Keep cached shop quotes separate so the archive only counts fresh observations.
    offers = {sku:{"eur":v,"time":now.isoformat() if sku in shops else observed[sku]}
              for sku,v in candidates.items()}
    (HISTORY/"retail.json").write_text(json.dumps({"time":now.isoformat(),"offers":offers},
                                                 sort_keys=True,allow_nan=False)+"\n")
    md[5:5] = ["", replay.publish(now, candidates, records=[base] + records),
               "", catalogues.lookup(counts, candidates, options, now,
                                 {**{k:v[2] for k,v in cached.items()}, **links})]
    md[10:10] = google_info
    try:
        # Archive outcomes and direct bids have different evidence levels.
        tracker.run(HISTORY,now,get)
        catalog=model_search.enrich(HISTORY)
        tracked,waiting=tracker.export(HISTORY,now,catalog)
        md[5:5] = ["",f"[Tracked auctions](history/tracker.json) · {tracked} with an outcome · {waiting} awaiting results. Includes archive reports."]
        queue=json.loads((HISTORY/"RESALE.json").read_text())
        md[5:5] = ["", "[Resale search queue](history/RESALE.json) · "
                   f"{len(queue['models'])} references covering {queue['targetLots']} auction IDs "
                   "with observed asks up to €182 in the last 24h. Search targets only."]
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print("Resale tracker unavailable",type(exc).__name__)
    try:
        md[5:5] = ["",behavior.publish(HISTORY,now,get)]
    except (ValueError,TypeError,KeyError,OSError) as exc:
        print("Auction analysis skipped",type(exc).__name__)
        md[5:5] = ["","Auction pattern update unavailable."]
    try:
        pricebook.publish(HISTORY,now,{**{k:v[2] for k,v in cached.items()},**links})
    except (ValueError,TypeError,KeyError,OSError) as exc:
        print("Price book unavailable",type(exc).__name__)
    try:
        paper.publish(HISTORY, datetime.now(timezone.utc), rows, candidates, shops, bid_medians, closed, scanned=now,evidence=evidence,
                      research=results.research(now))
        summary=json.loads((HISTORY/"paper.json").read_text())
        stats=summary.get("accountStats")
        if stats:
            md[5:5]=["",f"Paper account · {stats['decisions']} decisions since funding · {stats['both']} within budget with 3+ bids · {summary['wallet']['buys']} simulated entries"]
    except (ValueError,TypeError,KeyError,OSError,ArithmeticError) as exc:
        print("Paper simulation skipped",type(exc).__name__)
        md[5:5] = ["","Paper simulation unavailable."]
    # One bounded follow-up after a missed slot or the first reading. Never self-dispatch.
    if meta["event"] != "workflow_dispatch" and meta["sample"] == 1 and (gap is None or gap > 420):
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as out:
                print(f"follow_at={int(now.timestamp())+300}", file=out)
    recent = json.loads(DATA.read_text()) if DATA.exists() else []
    recent = [r for r in recent[-11:] if now - datetime.fromisoformat(r["time"]) < timedelta(days=30)]
    DATA.write_text(json.dumps(recent + [snapshot], separators=(",", ":")) + "\n")
    Path("MARKET.md").write_text("\n".join(md) + "\n")
    print(md[4], *errors)


if __name__ == "__main__":
    collect()

