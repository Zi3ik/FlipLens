"""Public watch quotes for research. Python 3.11+, standard library only."""
import os
import math
import backup
import replay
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


def get(url):
    request = Request(url, headers={"User-Agent": "FlipLens/1.0 (+https://github.com/Zi3ik/FlipLens)",
                                    "Accept-Language": "de-AT,de;q=0.9"})
    with urlopen(request, timeout=15) as res:
        if not res.url.startswith("https://" + url.split("/")[2] + "/"):
            raise ValueError("Unexpected redirect")
        return res.read(5_000_000).decode("utf-8", "replace")


def plain(s):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", s)).split())


def prices(text):
    return [int(s.replace(".", "").replace(",", "")) / 100
            for s in re.findall(r"([0-9][0-9.]*,\d\d)\s*€", text)]


def items(page, closed=None):
    # Join public product references and visible prices by auction ID.
    refs = dict(re.findall(r'id:"([a-f0-9-]{36})",priceAlgorithm:.{1,430}?sku:"([^"]+)"', page))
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
        yield {"sku": sku.upper(), "price": values[0], "rrp": values[1], "auction": uid}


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
MAX_RETAIL = 10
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
    return list(active.values()), closed, tags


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
            if not re.search(r"(?<![A-Z0-9])" + re.escape(sku) + r"(?![A-Z0-9])", name):
                continue
            if re.search(r"ERSATZBAND|ERSATZARMBAND|WATCH STRAP|PROTECTOR", name):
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
    return min(values, default=None)


def shortlist(now, records, retailers, rows):
    """Refresh each verified listing independently. Bound work during cold start."""
    last_try, success = {}, {}
    for h in records:
        when = datetime.fromisoformat(h["time"])
        for sku in h.get("attempted", h["shops"].keys()):
            last_try[sku] = when
        for sku in h["shops"]:
            success[sku] = when
    live = {r["sku"] for r in rows}
    choices = []
    for sku in retailers:
        last = last_try.get(sku)
        if last:
            ttl = 240 if last == success.get(sku) else 60
            if now - last < timedelta(minutes=ttl):
                continue
        choices.append((sku not in live, last or datetime.min.replace(tzinfo=UTC), sku))
    return [x[2] for x in sorted(choices)[:MAX_RETAIL]]


def market(now, records, retailers, rows, errors):
    quotes, links, blocked = {}, {}, set()
    attempted = []
    for sku in shortlist(now, records, retailers, rows):
        url = retailers[sku]
        m = re.fullmatch(r"https://www[.](valmano|christ)[.]at/product/[0-9]+/[a-z0-9-]+/index.html", url)
        if not m or m[1] in blocked:
            continue
        time.sleep(2)
        attempted.append(sku)
        try:
            value = retail_price(retrieve(url, 1), sku)
            if value is not None:
                quotes[sku], links[sku] = value, url
        except (OSError, ValueError) as exc:
            errors.append(m[1] + " source: " + source_error(exc))
            if getattr(exc, "code", None) in (403, 429):
                blocked.add(m[1])
    return quotes, links, attempted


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
    meta = run_meta()
    for entry in history(now):
        count += 1
        if entry["lots"]:
            samples.append((datetime.fromisoformat(entry["time"]), entry.get("event"), entry.get("run")))
        if entry.get("retail_checked") or entry["shops"]:
            records.append({k: v for k, v in entry.items() if k != "lots"})
        if entry["lots"]:
            last = entry
        for lot in entry["lots"]:
            previous.setdefault(lot["sku"], {})[lot["auction"]] = lot["price"]
    sources = json.loads(Path("sources.json").read_text())
    retailers = json.loads(Path("retailers.json").read_text())
    errors = []
    rows, closed, tags = auction_quotes(errors, retailers)
    shops, links, attempted = market(now, records, retailers, rows, errors)
    check_retail = bool(attempted)
    base = json.loads(Path("reference.json").read_text())
    cached = {}
    for h in [base] + records:
        for sku in h.get("attempted", []):
            cached.pop(sku, None)
        if now - timedelta(days=7) <= datetime.fromisoformat(h["time"]) <= now:
            for sku, v in h["shops"].items():
                if sku not in shops:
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
    def scenario(row):
        retail = candidates.get(row["sku"])
        return 0.8 * retail * 0.86 - 18 - row["price"] if retail else None

    def rank(row):
        result = scenario(row)
        return (result is None, -(result or 0), row["price"])

    samples.append((now, meta["event"], meta["run"]))
    today = [x for x in samples if now - timedelta(hours=24) <= x[0] <= now]
    gaps = [(b[0]-a[0]).total_seconds() for a,b in zip(today, today[1:])]
    scheduled = [x for x in today if x[1] == "schedule"]
    run_count = len({x[2] for x in scheduled if x[2]})
    md = ["# FlipLens · EUR market report", "", stamp + " · Last gap: " + gap_text, "",
          f"{len(rows)} auction quotes · {matched} retail matches · {count+1} snapshots over 30 days", "",
          f"**{added} new** · {len(changes)} seen again · {sum(v < 0 for v in changes.values())} lower · {len(missing)} missing · {len(closed)} explicit closes",
          "", "Sampled asking prices. Disappearance does not confirm a sale or a closing price.", ""]
    trigger = meta["event"] if meta["sample"] == 1 else "follow-up from " + meta["event"]
    link = f"https://github.com/Zi3ik/FlipLens/actions/runs/{meta['run']}"
    if meta["run"]:
        trigger = f"[{trigger}]({link})"
    md += ["## Sampling health", "",
           f"Latest trigger: {trigger} · Sample {meta['sample']} · Target interval: 5 min", "",
           f"Past 24h: **{len(today)} samples** · **{run_count} scheduled runs with recorded trigger** · {sum(v>420 for v in gaps)} gaps over 7 min", ""]
    if gaps:
        md.extend([f"Median interval {median(gaps)/60:.1f} min · Largest gap {max(gaps)/60:.1f} min", ""])
    md += [f"{tags['catalogue']} first-page quotes · {len(rows) - tags['catalogue']} net additions from brand pages · {len(shops)} new shop quotes from {len(attempted)} checks", ""]
    if gap is not None and gap > 420:
        md.extend(["> Sampling gap exceeded seven minutes. Short auctions may be absent.", ""])
    untagged = sum(x[1] is None for x in today)
    if untagged:
        md.extend([f"{untagged} older samples have no trigger metadata and are excluded from the scheduled run count.", ""])
    md += backup.update()
    md.extend("> " + e for e in sorted(set(errors)))
    md.extend(["", "## Auction snapshot", "",
               "Break-even covers the ask, €18 costs and a 14% resale fee. Scenario assumes resale at 80% of the shop quote. Both exclude tax, SVS and labour.", "",
               "| Reference | Ask € | Change € | List € | Previous median € | Shop € | Break-even sale € | Scenario € |",
               "|---|---:|---:|---:|---:|---:|---:|---:|"])
    def fmt(x):
        return "—" if x is None else f"{x:.2f}"
    for r in sorted(rows, key=rank):
        break_even = math.ceil((round(r["price"] * 100) + 1800) * 100 / 86) / 100
        sku, uid = r["sku"], r["auction"]
        prev = [v for k, v in previous.get(sku, {}).items() if k != uid]
        prior = median(prev) if len(prev) >= 3 else None
        ref = f"[{sku}](https://sweetspot.auction/de/auctions/{uid})"
        diff = f"{changes[uid]:+.2f}" if uid in changes else "new"
        shop = fmt(candidates.get(sku)) + ("†" if sku in cached else "")
        md.append(f"| {ref} | {r['price']:.2f} | {diff} | {r['rrp']:.2f} | {fmt(prior)} | {shop} | {fmt(break_even)} | {fmt(scenario(r))} |")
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
    for sku in sorted(set(sources) | set(retailers)):
        past = [h["shops"][sku] for h in records if sku in h["shops"]]
        u = links.get(sku) or retailers.get(sku) or SHOP + sources[sku]
        display = fmt(shops.get(sku))
        if sku in cached:
            value, date, u = cached[sku]
            display = fmt(value) + " (cached " + date + ")"
        md.append(f"| [{sku}]({u}) | {display} | {fmt(median(past) if past else None)} |")
    md.extend(["", "† marks a cached quote up to 7 days old. These are individual offers, not market minima.", "", "Scenario assumes 80% of retail, 14% selling fees and €18 total costs. Before tax, SVS and time.",
               "Auction medians use the last observed ask of at least three other auctions for that SKU."])
    snapshot = {**meta, "attempted": attempted, "feeds": tags, "time": now.isoformat(), "lots": rows, "shops": shops,
                "closed": closed, "retail_checked": check_retail, "links": {k: links[k] for k in shops}}
    archive(snapshot)
    md[5:5] = ["", replay.publish(now, candidates, records=[base] + records)]
    # One bounded follow-up after a missed slot or the first reading. Never self-dispatch.
    if meta["sample"] == 1 and (gap is None or gap > 420):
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
