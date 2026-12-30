"""Offline screening of public search results. Read JSONL with sku, url, text on stdin.
Outputs candidates only. Inspect original evidence before adding a result."""
import json
import re
import sys
from pathlib import Path


def screen(rows, db):
    seen = {e["url"].split("/l/")[1].split("-")[0] for entries in db["lots"].values() for e in entries}
    for row in rows:
        sku, url, text = (row[k] for k in ("sku", "url", "text"))
        link = re.fullmatch(r"https://www\.catawiki\.com/en/l/(\d+)(?:-[a-z0-9-]+)?",url)
        if not link or link[1] in seen or not re.fullmatch(r"[A-Z0-9._/-]{5,48}",sku):
            continue
        m = re.search(r"No\.\s*(\d+)\s+Sold\s+Image: ([^\n]+)\s+Final bid\s+€\s*([1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*)\s*(?:\n|$)",text)
        if not m or m[1]!=link[1] or not re.search(r"(?<![A-Z0-9./_-])"+re.escape(sku)+r"(?![A-Z0-9./_-])",m[2].upper()):
            continue
        price = int(m[3].replace(",",""))
        if price<100000:
            seen.add(link[1])
            yield dict(sku=sku,url=url,eur=price)


if __name__=="__main__":
    db = json.loads(Path("comparables.json").read_text())
    for item in screen(map(json.loads,sys.stdin),db):
        print(json.dumps(item))
