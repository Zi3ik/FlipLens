"""Small curated sample of exact-reference auction outcomes, separate from retail."""
from datetime import date
import economics
import json
from bid_search import LINK, reference
from pathlib import Path
import re
from statistics import median


def load(now, path=Path("comparables.json"), evidence=None):
    if not path.exists():
        return {}, {}, ""
    data = json.loads(path.read_text())

    used, listings, typical = set(), {}, {}
    for sku, entries in data["lots"].items():
        fresh = []
        for item in entries:
            age = (now.date() - date.fromisoformat(item.get("checked",data["checked"]))).days
            match = LINK.fullmatch(item["url"])
            if not match or match[1] in used or not 0 < item["eur"] < 100000:
                raise ValueError("Invalid or repeated Catawiki lot")
            used.add(match[1])
            listings.setdefault(sku,[]).append((item["eur"],item["url"]))
            if 0 <= age < 30:
                fresh.append(item["eur"])
                if evidence is not None:
                    evidence.setdefault(sku,[]).append(dict(eur=item["eur"],url=item["url"],
                        checked=item.get("checked",data["checked"])))
        if len(fresh)>=3:
            typical[sku] = median(fresh)
    return listings, typical, data["checked"]


def publish(history, now, best, quotes, surplus):
    evidence = {}
    listings, typical, checked = load(now,evidence=evidence)
    discovery(history,now,best)
    path = Path("comparables.json")
    metadata = {e["url"]:e for rows in json.loads(path.read_text())["lots"].values() for e in rows} if path.exists() else {}
    count = sum(map(len,listings.values()))
    lines = ["# Auction results · Catawiki", "",
             f"{count} reported final bids · {len(listings)} exact references · Last review {checked} UTC", "",
             "The linked lots were marked sold. Dates of sale, condition, box, papers and delivery were not standardized. "
             "The check date is when this sample was reviewed. It is not a sale date. "
             "Bids exclude buyer fees and do not establish settlement or seller payout.", "",
             "Counts include archived bids. Medians use only distinct lots reviewed in the last 30 days, at least three per reference. "
             "The comparison updates against the lowest Sweetspot ask seen over the past day. "
             "Per-lot review dates are in [comparables.json](../comparables.json).", "",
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
    lines += [""] + economics.publish(history,now,best,typical,surplus)
    lines += [""] + resale_queue(history,now,actual,quotes,evidence,research(now),budget_volume(best))
    lines += ["","## Individual final bids","",
              "Condition and accessories are seller descriptions where available. Missing details are unknown. Shipping is excluded. Separate lots can share a seller.",""]
    def describe(value,url):
        e = metadata.get(url,{})
        notes = ", ".join(e[k] for k in ("condition","kit") if e.get(k))
        return f"[€{value:g}]({url})" + (f" ({notes})" if notes else "")
    for sku,entries in sorted(listings.items()):
        lines.append("- **"+sku+"** · "+" · ".join(describe(value,url) for value,url in sorted(entries)))
    (history/"RESULTS.md").write_text("\n".join(lines)+"\n")
    checked_lots = [(price,typical[sku]) for price,stamp,sku in best.values() if sku in typical]
    positive = sum(surplus(mid,price,100)>0 for price,mid in checked_lots)
    return typical, (f"[Catawiki results](RESULTS.md) · {count} historical final bids · {len(typical)} models with 3+ usable results · "
                     f"{positive} positive scenarios among {len(checked_lots)} comparable auctions")


def budget_volume(best):
    from collections import Counter
    return Counter(sku for ask,_,sku in best.values() if 0 < ask <= 182)


def discovery(history, now, best, path=Path("comparables.json")):
    """Prioritize near-threshold references and rotate the long tail each week."""
    from collections import Counter
    from hashlib import sha256
    volume = Counter(sku for _, _, sku in best.values()
                     if re.fullmatch(r"[A-Z0-9._/-]{5,48}", sku) and re.search(r"\d", sku))
    affordable = budget_volume(best)
    if not volume:
        (history/"SEARCH.json").write_text("[]\n")
        return
    recent = Counter()
    if path.exists():
        db = json.loads(path.read_text())
        for sku, rows in db["lots"].items():
            for row in rows:
                age = (now.date()-date.fromisoformat(row.get("checked",db["checked"]))).days
                if 0 <= age < 23:
                    recent[sku] += 1
    week = now.strftime("%G-W%V")
    pool = [s for s in volume if recent[s]<3 and affordable[s]]
    top = sorted(pool,key=lambda s:(-recent[s],-affordable[s],s))[:10]
    others = sorted(set(pool)-set(top),key=lambda s:sha256((week+s).encode()).hexdigest())
    # Direct part of the existing weekly search to unverified portfolio ideas.
    demand=Counter()
    report=history/"paper.json"
    if report.exists():
        try:
            d=json.loads(report.read_text())
            for r in d["positions"]+d["settled"]+d["picks"]:
                if r["sku"] in pool and r["estimate"]>0:
                    demand[r["sku"]]+=r["estimate"]
        except (ValueError,TypeError,KeyError,OSError):
            demand.clear()
    def rotation(s):
        return sha256((week+s).encode()).hexdigest()
    focus=sorted(set(demand)-set(top),key=lambda s:(-recent[s],-demand[s],rotation(s)))[:8]
    rest=[s for s in others if s not in focus]
    models = top+focus+rest[:22-len(top)-len(focus)]+sorted((s for s in volume if recent[s]>=3 and affordable[s]),key=lambda s:-affordable[s])[:3]
    languages = ["en","de","fr","it","es","nl"]
    page = languages[int(now.strftime("%V"))%len(languages)]
    rows = [{"sku":s,"reference":reference(s),"auctions":volume[s],"affordable":affordable[s],"bids_valid_next_week":recent[s],"paper_priority":s in demand,
             "query":f'site:catawiki.com/en/l/ "{reference(s)}"',
             "alternative":f'site:catawiki.com/{page if page!="en" else "de"}/l/ "{reference(s)}"'} for s in models]
    (history/"SEARCH.json").write_text(json.dumps(rows,indent=2)+"\n")


def research(now, path=Path("comparables.json")):
    """Supplementary prices never count as verified bids for portfolio eligibility."""
    from decimal import Decimal, ROUND_HALF_UP
    from math import isfinite
    if not path.exists():
        return {}
    db=json.loads(path.read_text())
    seen={("lot",m[1]) for items in db["lots"].values() for entry in items
          if (m:=LINK.fullmatch(entry["url"]))}
    out={}
    for item in db.get("research",[]):
        try:
            sku=item["sku"]
            if not re.fullmatch(r"[A-Z0-9._/-]{5,48}",sku):
                continue
            sold=date.fromisoformat(item["date"])
            checked=date.fromisoformat(item["checked"])
            if not sold<=checked<=now.date() or (now.date()-sold).days>365:
                continue
            if item["source"]=="eBay":
                m=re.fullmatch(r"https://www\.ebay\.(?:de|com|co\.uk|it|fr|es)/itm/(\d{10,14})",item["url"])
                kind="ebay"
                if item.get("offer") or item.get("ambiguous") or item.get("archive"):
                    continue
            elif item["source"]=="Tempus Europa":
                m=LINK.fullmatch(item["url"])
                kind="lot"
                if not re.fullmatch(r"https://tempuseuropa\.com/en/used/[a-z0-9-]+(?:/[a-z0-9-]+)?",item["archive"]):
                    continue
                if item["currency"]!="EUR":
                    continue
            else:
                continue
            if not m or (kind,m[1]) in seen:
                continue
            amount=item["amount"]
            fee=item.get("buyerFee",0)
            if type(amount)!=int or not 0<amount<10000000:
                continue
            if fee is not None and (type(fee)!=int or not 0<=fee<amount):
                continue
            if item["currency"]=="EUR":
                rate=1
            elif item["currency"] in ("USD","GBP"):
                rate=item["fx"]
                fxday=date.fromisoformat(item["fxDate"])
                if not 0<rate<10 or not isfinite(rate) or not 0<=(sold-fxday).days<=7:
                    continue
            else:
                continue
            cents=int((Decimal(amount-(fee or 0))/Decimal(str(rate))).quantize(Decimal(1),rounding=ROUND_HALF_UP))
            if not 0<cents<10000000:
                continue
            seen.add((kind,m[1]))
            out.setdefault(sku,[]).append(dict(item,cents=cents))
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
    for rows in out.values():
        rows.sort(key=lambda r:r["date"], reverse=True)
    return out



def resale_queue(history, now, actual, quotes, evidence, extra, volume=None):
    """Daily rotation independent of the weekly Catawiki queue. Prices in euros."""
    from hashlib import sha256
    from decimal import Decimal, ROUND_CEILING
    day = now.date().isoformat()
    def rotation(s):
        return sha256((day+s).encode()).hexdigest()
    def breakeven(price):
        return float(((Decimal(str(price))+18)/Decimal("0.86")).quantize(
            Decimal("0.01"), rounding=ROUND_CEILING))
    eligible = [s for s,p in actual.items() if 0 < p <= 182 and
                re.fullmatch(r"[A-Z0-9._/-]{5,48}",s) and re.search(r"\d",s)]
    def missing(s):
        return len(evidence.get(s, [])) < 3
    def gap(s):
        return quotes.get(s,0)/breakeven(actual[s])
    if volume is None:
        volume = dict.fromkeys(eligible,1)
    pool={s for s in eligible if missing(s) and volume.get(s,0)>0}
    selected={}
    def take(candidates,n,reason):
        for s in [x for x in candidates if x not in selected][:n]:
            selected[s]=reason
    take(sorted((s for s in pool if evidence.get(s)),
                key=lambda s:(-len(evidence[s]),-volume[s],rotation(s))),3,"Near 3 bids")
    # Keep two retail leads and reserve slots for references without shop quotes.
    take(sorted((s for s in pool if gap(s)>1),key=lambda s:(-gap(s),rotation(s))),2,"Retail gap")
    take(sorted(pool,key=lambda s:(-volume[s],rotation(s))),4,"High volume")
    take(sorted(pool,key=rotation),12-len(selected),"Daily rotation")
    queue = [dict(sku=s,reference=reference(s),ask=actual[s],shop=quotes.get(s),
                  break_even=breakeven(actual[s]),bids=len(evidence.get(s,[])),
                  supplementary=len(extra.get(s,[])),affordable=volume[s],reason=reason)
             for s,reason in selected.items()]
    payload=dict(day=day,models=queue,eligible=len(pool),targetLots=sum(volume[s] for s in selected))
    (history/"RESALE.json").write_text(json.dumps(payload,indent=2)+"\n")
    lines = ["## Supplementary sales by source", "",
             "Research only. No pooling with direct bids. Prices in EUR, before seller costs. "
             "An asterisk marks a buyer total with an unknown fee. An ≈ sign marks an inferred year. "
             "Break-even uses (lowest daily ask + €18) / 0.86, rounded up. "
             "A sold label does not prove payment.", "",
             "| SKU | Shop | Ask | Break-even | Source | Sale date | EUR | Condition |",
             "|---|---:|---:|---:|---|---|---:|---|"]
    for s,rows in sorted(extra.items()):
        for r in rows:
            price = actual.get(s)
            amounts = [quotes.get(s),price,breakeven(price) if price else None]
            values = " | ".join("—" if v is None else f"{v:.2f}" for v in amounts)
            condition = re.sub(r"[^a-zA-Z0-9 /().,-]", "", str(r.get("condition","")))[:80]
            mark = " (∗)" if r.get("buyerFee",0) is None else ""
            inferred = "≈ " if r.get("dateInferred") else ""
            lines.append(f"| {s} | {values} | [{r['source']}]({r['url']}) | "
                         f"{inferred}{r['date']} | {r['cents']/100:.2f}{mark} | {condition} |")
    return lines
