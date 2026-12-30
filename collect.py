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


def items(page):
    # Join public product references and visible prices by auction ID.
    refs = dict(re.findall(r'id:"([a-f0-9-]{36})",priceAlgorithm:.{1,430}?sku:"([^"]+)"', page))
    seen = set()
    for uid, body in re.findall(r'<a [^>]*href="[^"]*/auctions/([a-f0-9-]{36})"[^>]*>(.*?)</a>', page, re.S):
        sku = refs.get(uid, "")
        if uid in seen or not re.fullmatch(r"[A-Za-z0-9._/-]{3,48}", sku):
            continue
        text = plain(body)
        values = prices(text)
        if len(values) != 2 or not 0 < values[0] <= values[1] or re.search("beendet|beginnt|ended|starts", text, re.I):
            continue
        seen.add(uid)
        yield {"sku": sku.upper(), "price": values[0], "rrp": values[1], "auction": uid}


def shop_price(page, sku):
    title = re.search("<title[^>]*>(.*?)</title>", page, re.S | re.I)
    if not title:
        return None
    text = plain(title[1])
    if not re.search(r"(?<![A-Z0-9])" + re.escape(sku) + r"(?![A-Z0-9])", text, re.I):
        return None
    values = prices(text)
    return values[0] if len(values) == 1 and values[0] > 0 else None


def collect():
    now = datetime.now(timezone.utc)
    records = json.loads(DATA.read_text()) if DATA.exists() else []
    records = [r for r in records if datetime.fromisoformat(r["time"]) > now - timedelta(days=30)]
    sources = json.loads(Path("sources.json").read_text())
    rows, shops, errors = [], {}, []
    try:
        rows = list(items(get(CATALOG)))
        if not rows:
            errors.append("No identifiable EUR lots. Check currency or page layout.")
    except Exception as exc:
        errors.append("Auction source unavailable: " + type(exc).__name__)
    retailers = json.loads(Path("retailers.json").read_text())
    links = {sku: SHOP + path for sku, path in sources.items()}
    quotes = {}
    for sku, u in retailers.items():
        if not re.fullmatch(r"https://www[.](valmano|christ)[.]at/product/[0-9]+/[a-z0-9-]+/index.html", u):
            continue
        time.sleep(2)
        try:
            page = get(u)
            for raw in re.findall(r'<script[^>]+type="application/ld[+]json"[^>]*>(.*?)</script>', page, re.S):
                product = json.loads(raw)
                if not isinstance(product, dict) or sku not in product.get("name", "").upper():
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
                    cached[sku] = (v, h["time"][:10], h.get("links", {}).get(sku, SHOP + sources.get(sku, "")))
    if not shops:
        errors.append("No matching retail quotes.")
    if not rows and not shops:
        raise RuntimeError("; ".join(errors))
    stamp = now.astimezone(ZoneInfo("Europe/Vienna")).strftime("%Y-%m-%d %H:%M %Z")
    md = ["# FlipLens · EUR market report", "", stamp, "",
          f"{len(rows)} auction quotes · {len(shops)} retail quotes · {len(records)+1} snapshots over 30 days", "",
          "Sampled asking prices. No verified transactions. — means unknown.", ""]
    md.extend("> " + e for e in sorted(set(errors)))
    md.extend(["", "## Auction snapshot", "",
               "| Reference | Ask € | List € | Previous median € | Shop € | Scenario € |",
               "|---|---:|---:|---:|---:|---:|"])
    def fmt(x):
        return "—" if x is None else f"{x:.2f}"
    for r in sorted(rows, key=lambda x: (x["sku"] not in shops, x["price"])):
        sku = r["sku"]
        prev = {v["auction"]: v["price"] for h in records for v in h["lots"]
                if v["sku"] == sku and v["auction"] != r["auction"]}
        prior = median(prev.values()) if len(prev) >= 3 else None
        shop = shops.get(sku) or cached.get(sku, (None,))[0]
        net = 0.8 * shop * 0.86 - 18 - r["price"] if shop else None
        ref = f"[{sku}](https://sweetspot.auction/de/auctions/{r['auction']})"
        md.append("| " + ref + " | " + " | ".join(map(fmt, [r["price"], r["rrp"], prior])) + " | " + fmt(shop) + ("*" if sku in cached else "") + " | " + fmt(net) + " |")
    md.extend(["", "## Retail watchlist", "", "| Model | Quote € | Previous median € |", "|---|---:|---:|"])
    for sku in sorted(set(sources) | set(retailers)):
        past = [h["shops"][sku] for h in records if sku in h["shops"]]
        u = links.get(sku) or retailers.get(sku)
        display = fmt(shops.get(sku))
        if sku in cached:
            value, date, u = cached[sku]
            display = fmt(value) + " (cached " + date + ")"
        md.append(f"| [{sku}]({u}) | {display} | {fmt(median(past) if past else None)} |")
    md.extend(["", "An asterisk marks a cached quote up to 7 days old. These are individual offers, not market minima.", "", "Scenario assumes 80% of retail, 14% selling fees and €18 total costs. Before tax, SVS and time.",
               "Auction medians use the last observed ask of at least three other auctions for that SKU."])
    records.append({"time": now.isoformat(), "lots": rows, "shops": shops, "links": {k: links[k] for k in shops}})
    DATA.write_text(json.dumps(records, indent=1) + "\n")
    Path("MARKET.md").write_text("\n".join(md) + "\n")
    print(md[4], *errors)


if __name__ == "__main__":
    collect()
