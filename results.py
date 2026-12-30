"""Small curated sample of exact-reference auction outcomes, separate from retail."""
from datetime import date
import json
from pathlib import Path
import re
from statistics import median


def load(now, path=Path("comparables.json")):
    if not path.exists():
        return {}, {}, ""
    data = json.loads(path.read_text())
    age = (now.date() - date.fromisoformat(data["checked"])).days
    used, listings, typical = set(), {}, {}
    for sku, entries in data["lots"].items():
        for item in entries:
            match = re.fullmatch(r"https://www\.catawiki\.com/en/l/(\d+)(?:-[a-z0-9-]+)?",item["url"])
            if not match or match[1] in used or not 0 < item["eur"] < 100000:
                raise ValueError("Invalid or repeated Catawiki lot")
            used.add(match[1])
            listings.setdefault(sku,[]).append((item["eur"],item["url"]))
        if len(entries)>=3 and 0 <= age < 30:
            typical[sku] = median(x[0] for x in listings[sku])
    return listings, typical, data["checked"]


def publish(history, now, best, quotes, surplus):
    listings, typical, checked = load(now)
    count = sum(map(len,listings.values()))
    lines = ["# Auction results · Catawiki", "",
             f"{count} reported final bids · {len(listings)} exact references · Sources checked {checked}", "",
             "The linked lots were marked sold. Dates of sale, condition, box, papers and delivery were not standardized. "
             "The check date is when this sample was reviewed. It is not a sale date. "
             "Bids exclude buyer fees and do not establish settlement or seller payout.", "",
             "Medians require at least three different lots and disappear 30 days after review. "
             "The comparison updates against the lowest Sweetspot ask seen over the past day. "
             "The historical bid sample is curated and does not refresh automatically.", "",
             "Net scenario = median bid × 0.86 − €18 − lowest ask, before tax, SVS and labour. "
             "These are the project assumptions, not a quoted Catawiki fee.", "",
             "| Reference | Bids | Median € | Shop € | Lowest ask € | Net scenario € |",
             "|---|---:|---:|---:|---:|---:|"]
    def fmt(x):
        return "—" if x is None else f"{x:.2f}"
    actual = {}
    for price,stamp,sku in best.values():
        actual[sku] = min(price,actual.get(sku,price))
    for sku,entries in sorted(listings.items()):
        price,mid = actual.get(sku),typical.get(sku)
        net = surplus(mid,price,100)/100 if mid and price else None
        lines.append(f"| {sku} | {len(entries)} | {fmt(mid)} | {fmt(quotes.get(sku))} | {fmt(price)} | {fmt(net)} |")
    lines += ["","## Individual final bids",""]
    for sku,entries in sorted(listings.items()):
        lines.append("- **"+sku+"** · "+" · ".join(f"[€{value:g}]({url})" for value,url in sorted(entries)))
    (history/"RESULTS.md").write_text("\n".join(lines)+"\n")
    checked_lots = [(price,typical[sku]) for price,stamp,sku in best.values() if sku in typical]
    positive = sum(surplus(mid,price,100)>0 for price,mid in checked_lots)
    return typical, (f"[Catawiki results](RESULTS.md) · {count} historical final bids · {len(typical)} models with 3+ usable results · "
                     f"{positive} positive scenarios among {len(checked_lots)} comparable auctions")
