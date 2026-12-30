"""Reprice the last day of observed asks against current reference offers."""
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
import json
import results


def low_quotes(now, quotes, records):
    lows = quotes.copy()
    for r in records:
        if now - timedelta(days=7) <= datetime.fromisoformat(r["time"]) <= now:
            for sku, amount in r["shops"].items():
                if sku in lows:
                    lows[sku] = min(lows[sku], amount)
    return lows


def surplus(shop, price, pct):
    # Work in cents and round hypothetical net sale proceeds half up.
    return (round(shop * 100) * pct * 86 + 5000) // 10000 - 1800 - round(price * 100)


def totals(history, now, quotes, all_lots=None):
    best, origins = {}, {}
    for folder in ("", "google-"):
        for day in (now.date() - timedelta(days=1), now.date()):
            f = history / f"{folder}{day}.jsonl"
            if not f.exists():
                continue
            with f.open() as stream:
                for line in stream:
                    snapshot = json.loads(line)
                    stamp = datetime.fromisoformat(snapshot["time"])
                    if not now - timedelta(hours=24) <= stamp <= now:
                        continue
                    for lot in snapshot["lots"]:
                        uid = lot["auction"]
                        origins.setdefault(uid, set()).add("Google" if folder else "GitHub")
                        if uid not in best or lot["price"] < best[uid][0]:
                            best[uid] = (lot["price"], stamp, lot["sku"])
    if all_lots is not None:
        all_lots.update(best)
    rows = []
    for uid, (price, stamp, sku) in best.items():
        if sku not in quotes:
            continue
        shop = quotes[sku]
        margins = [surplus(shop, price, pct) for pct in (70,80,90)]
        rows.append((margins, uid, sku, stamp, price, shop, " + ".join(sorted(origins[uid]))))
    return len(best), sum(v == {"Google"} for v in origins.values()), sorted(rows, reverse=True)


def publish(now, quotes, history=Path("history"), records=()):
    lows = low_quotes(now, quotes, records)
    all_lots = {}
    count, extra, rows = totals(history, now, quotes, all_lots)
    mids, outcome = results.publish(history,now,all_lots,quotes,surplus)
    lines = ["# FlipLens · 24-hour price review", "",
             f"Through {now:%d %b %Y %H:%M UTC} · [Current report](../MARKET.md)", "",
             f"**{count} unique auctions** · {extra} seen only by Google · {len(rows)} with a retail reference", "",
             outcome, "",
             "Each auction is counted once at its lowest observed ask. Prices may have changed before checkout. "
             "These are hypothetical results using the latest available shop quotes, including cached offers up to seven days old. "
             "The quote may postdate the auction. There is no evidence here of a purchase or resale.", "",
             "The scenarios deduct a 14% selling fee and €18 total costs. They exclude taxes, SVS, labour and unsold inventory.", ""]
    if rows:
        lines += ["| Resale price as % of shop | Positive scenarios | Median surplus € | Best surplus € |",
                  "|---|---:|---:|---:|"]
        for i, pct in enumerate((70,80,90)):
            values = [r[0][i] for r in rows]
            lines.append(f"| {pct}% | {sum(v>0 for v in values)} of {len(rows)} | {median(values)/100:.2f} | {max(values)/100:.2f} |")
        stressed = [surplus(lows[r[2]], r[4], 80) for r in rows]
        lines += ["", "## Lower-price check", "",
                  f"**{sum(v>0 for v in stressed)} of {len(rows)}** remain positive at 80% of the lowest retail quote observed in the last seven days. "
                  f"Median surplus **€{median(stressed)/100:.2f}**.", "",
                  "This sensitivity check includes older offers and the dated [German reference snapshot](../reference.json) while in range. "
                  "Those prices may no longer be available. A single observed price gives no independent confirmation."]
        lines += ["", "## Top 50 by estimated surplus at 80% of retail", "",
                  "| Model | Lowest ask € | Latest shop € | Retail scenario € | Low quote € | At low € | Bid median € | Bid scenario € | Seen UTC | Source |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for m, uid, sku, stamp, price, shop, source in sorted(rows,key=lambda x:-x[0][1])[:50]:
            bid = f"{mids[sku]:.2f} | {surplus(mids[sku],price,100)/100:.2f}" if sku in mids else "— | —"
            lines.append(f"| [{sku}](https://sweetspot.auction/de/auctions/{uid}) | {price:.2f} | {shop:.2f} | {m[1]/100:.2f} | {lows[sku]:.2f} | {surplus(lows[sku],price,80)/100:.2f} | {bid} | {stamp:%d %b %H:%M} | {source} |")
    else:
        lines.append("No matched offers in this window.")
    history.joinpath("REVIEW.md").write_text("\n".join(lines)+"\n")
    return f"[24-hour review](history/REVIEW.md) · {count} unique auctions · {extra} seen only by Google · {sum(r[0][1]>0 for r in rows)} positive scenarios among {len(rows)} matches at 80% of retail" + "\n\n" + outcome.replace("(RESULTS.md)", "(history/RESULTS.md)")
