"""Public watch quotes for research. Python 3.11+, standard library only."""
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


def retail_due(now, snapshots):
    last = next((h for h in reversed(snapshots)
                 if h.get("retail_checked", bool(h.get("shops")))), None)
    return not last or now - datetime.fromisoformat(last["time"]) >= timedelta(hours=4)


def delta(last, rows):
    old = {r["auction"]: r for r in last}
    current = {r["auction"]: r for r in rows}
    return (len(current.keys() - old.keys()),
            {k: round(current[k]["price"] - old[k]["price"], 2)
             for k in current.keys() & old.keys()},
            [v for k, v in old.items() if k not in current])


def collect():
    now = datetime.now(timezone.utc)
    records, previous, count = [], {}, 0
    last = None
    for entry in history(now):
        count += 1
        if entry.get("retail_checked") or entry["shops"]:
            records.append({k: v for k, v in entry.items() if k != "lots"})
        if entry["lots"]:
            last = entry
        for lot in entry["lots"]:
            previous.setdefault(lot["sku"], {})[lot["auction"]] = lot["price"]
    check_retail = retail_due(now, records)
    sources = json.loads(Path("sources.json").read_text())
    rows, shops, errors, closed = [], {}, [], {}
    try:
        rows = list(items(get(CATALOG), closed))
        if not rows:
            errors.append("No identifiable EUR lots. Check currency or page layout.")
    except Exception as exc:
        errors.append("Auction source unavailable: " + type(exc).__name__)
    retailers = json.loads(Path("retailers.json").read_text())
    links = {sku: SHOP + path for sku, path in sources.items()}
    quotes = {}
    for sku, u in (retailers.items() if check_retail else ()):
        if not re.fullmatch(r"https://www[.](valmano|christ)[.]at/product/[0-9]+/[a-z0-9-]+/index.html", u):
            continue
        time.sleep(2)
        try:
            page = get(u)
            for raw in re.findall(r'<script[^>]+type="application/ld[+]json"[^>]*>(.*?)</script>', page, re.S):
                product = json.loads(raw)
                if not isinstance(product, dict) or not re.search(r"(?<![A-Z0-9])" + re.escape(sku) + r"(?![A-Z0-9])", product.get("name", "").upper()):
                    continue
                offer = product.get("offers", {})
                if offer.get("priceCurrency") != "EUR" or not offer.get("availability", "").endswith("/InStock"):
                    continue
                value = float(offer["price"])
                if 0 < value < 100000:
                    quotes[sku] = value
                    links[sku] = u
        except Exception as exc:
            errors.append("Retail source: " + type(exc).__name__)
    shops.update(quotes)
    base = json.loads(Path("reference.json").read_text())
    cached = {}
    for h in [base] + records:
        if now - timedelta(days=7) <= datetime.fromisoformat(h["time"]) <= now:
            for sku, v in h["shops"].items():
                if sku not in shops:
                    cached[sku] = (v, h["time"][:16] + " UTC", h.get("links", {}).get(sku, SHOP + sources.get(sku, "")))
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

    md = ["# FlipLens · EUR market report", "", stamp + " · Last gap: " + gap_text, "",
          f"{len(rows)} auction quotes · {matched} retail matches · {count+1} snapshots over 30 days", "",
          f"**{added} new** · {len(changes)} seen again · {sum(v < 0 for v in changes.values())} lower · {len(missing)} missing · {len(closed)} explicit closes",
          "", "Sampled asking prices. Disappearance does not confirm a sale or a closing price.", ""]
    if gap is not None and gap > 420:
        md.extend(["> Sampling gap exceeded seven minutes. Short auctions may be absent.", ""])
    md.extend("> " + e for e in sorted(set(errors)))
    md.extend(["", "## Auction snapshot", "",
               "| Reference | Ask € | Change € | List € | Previous median € | Shop € | Scenario € |",
               "|---|---:|---:|---:|---:|---:|---:|"])
    def fmt(x):
        return "—" if x is None else f"{x:.2f}"
    for r in sorted(rows, key=rank):
        sku, uid = r["sku"], r["auction"]
        prev = [v for k, v in previous.get(sku, {}).items() if k != uid]
        prior = median(prev) if len(prev) >= 3 else None
        ref = f"[{sku}](https://sweetspot.auction/de/auctions/{uid})"
        diff = f"{changes[uid]:+.2f}" if uid in changes else "new"
        shop = fmt(candidates.get(sku)) + ("†" if sku in cached else "")
        md.append(f"| {ref} | {r['price']:.2f} | {diff} | {r['rrp']:.2f} | {fmt(prior)} | {shop} | {fmt(scenario(r))} |")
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
        u = links.get(sku) or retailers.get(sku)
        display = fmt(shops.get(sku))
        if sku in cached:
            value, date, u = cached[sku]
            display = fmt(value) + " (cached " + date + ")"
        md.append(f"| [{sku}]({u}) | {display} | {fmt(median(past) if past else None)} |")
    md.extend(["", "† marks a cached quote up to 7 days old. These are individual offers, not market minima.", "", "Scenario assumes 80% of retail, 14% selling fees and €18 total costs. Before tax, SVS and time.",
               "Auction medians use the last observed ask of at least three other auctions for that SKU."])
    snapshot = {"time": now.isoformat(), "lots": rows, "shops": shops,
                "closed": closed, "retail_checked": check_retail, "links": {k: links[k] for k in shops}}
    archive(snapshot)
    recent = json.loads(DATA.read_text()) if DATA.exists() else []
    recent = [r for r in recent[-11:] if now - datetime.fromisoformat(r["time"]) < timedelta(days=30)]
    DATA.write_text(json.dumps(recent + [snapshot], separators=(",", ":")) + "\n")
    Path("MARKET.md").write_text("\n".join(md) + "\n")
    print(md[4], *errors)


if __name__ == "__main__":
    collect()
