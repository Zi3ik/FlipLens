"""Offline screening. Input JSONL {sku,url,text}. Review each candidate before import."""
import json
import re
import sys
from pathlib import Path

LINK = re.compile(r"https://www\.catawiki\.com/(?:en|de|it|fr|nl|es|ja)/l/(\d+)(?:-[a-z0-9-]+)?")
LABELS = {"Sold":"Final bid", "Verkauft":"Höchstgebot", "Vendu":"Offre finale",
          "Venduto":"Offerta finale","Verkocht":"Eindbod","Vendido":"Puja final"}


def reference(sku):
    # Only these two families use the same five numeric groups with different separators.
    if re.fullmatch(r"[CM]0\d{2}-\d{3}-\d{2}-\d{3}-\d{2}",sku):
        return sku.replace("-",".")
    return sku


def screen(rows, db):
    seen = {e["url"].split("/l/")[1].split("-")[0] for entries in db["lots"].values() for e in entries}
    for row in rows:
        sku, url, text = (row[k] for k in ("sku", "url", "text"))
        link = LINK.fullmatch(url)
        if not link or link[1] in seen or not re.fullmatch(r"[A-Z0-9._/-]{5,48}",sku):
            continue
        m = re.search(r"(?:No\.|Nr\.|N\.?º|N\.)\s*(\d+)\s+(\w+)\s+Image: ([^\n]+)\s+([^\n]+?)\s+€\s*([0-9.,]+)[ \t]*(?:\n|$)",text)
        if not m or m[1]!=link[1] or LABELS.get(m[2])!=m[4]:
            continue
        if not any(re.search(r"(?<![A-Z0-9./_-])"+re.escape(code)+r"(?![A-Z0-9./_-])",m[3].upper()) for code in (sku,reference(sku))):
            continue
        sep = "," if m[2]=="Sold" else "."
        if not re.fullmatch(r"[1-9]\d{0,4}|[1-9]\d?"+re.escape(sep)+r"\d{3}",m[5]):
            continue
        price = int(m[5].replace(sep,""))
        seen.add(link[1])
        yield dict(sku=sku,url=url,eur=price)


if __name__=="__main__":
    db = json.loads(Path("comparables.json").read_text())
    for item in screen(map(json.loads,sys.stdin),db):
        print(json.dumps(item))



def sold_cards(rows,db):
    """Short Sold pages are supplementary observations only, never final bids."""
    seen={m[1] for items in [*db["lots"].values(),db.get("research",[]),db.get("cards",[])]
          for r in items if (m:=LINK.fullmatch(r["url"]))}
    for r in rows:
        sku,url,text=r["sku"],r["url"],r["text"]
        link=LINK.fullmatch(url)
        if not link or link[1] in seen or not re.fullmatch(r"[A-Z0-9.-]{5,48}",sku):
            continue
        if not url.startswith("https://www.catawiki.com/en/l/") or not re.search(
            r"-"+re.escape(sku.lower().replace(".","-"))+r"(?:-|$)",url):
            continue
        cards=re.findall(r"(?m)^Sold\s+#[ \t]+([^\n]+)\s+€\s*([1-9]\d{0,4})[ \t]*$",text)
        if len(cards)!=1 or text.count('€')!=1:
            continue
        title,eur=cards[0]
        if not re.search(r"(?<![A-Z0-9._/-])"+re.escape(sku)+r"(?![A-Z0-9._/-])",title.upper()):
            continue
        if re.search(r"\b(current bid|starting bid|final bid|not sold|reserve not met|parts|bundle|strap only|damaged|broken|replica|watch band)\b",text,re.I):
            continue
        seen.add(link[1])
        yield dict(sku=sku,url=url,eur=int(eur))
