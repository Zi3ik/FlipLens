"""Public product indexes. Index discovery is never an offer or a sale."""
import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus

INDEX = Path("history/catalogues.json")
MAPS = {
    "christ.at": "sitemap.xml",
    "valmano.at": "sitemap.xml",
    "timeshop24.at": "sitemap/sitemap_at.xml",
    "uhrenlounge.de": "sitemap.xml",
}
PATHS = {
    "uhrcenter.de": r"produkt/([a-z0-9-]+)/",
    "christ.at": r"product/[0-9]+/([a-z0-9-]+)/index\.html",
    "valmano.at": r"product/[0-9]+/([a-z0-9-]+)/index\.html",
    "timeshop24.at": r"([a-z0-9-]+)\.html",
    "uhrenlounge.de": r"detail/([a-z0-9-]+)-[0-9]+",
}
SKIP = re.compile(r"(?:^|-)(?:ersatzband|uhrenarmband|ersatzarmband|armband|kette|ring|strap|schmuck|box|etui|ohrringe|anhaenger|schliesse)(?:-|$)")


def origin(host):
    return "https://www." + host + "/"


def slug(host, url):
    if host not in PATHS or not url.startswith(origin(host)):
        return None
    m = re.fullmatch(PATHS[host], url[len(origin(host)):])
    if not m or SKIP.search(m[1]):
        return None
    return m[1]


def model_key(text):
    return text.upper().replace(".", "-")


def matches(host, url, sku):
    name = slug(host, url)
    key = model_key(sku)
    if not name or not re.fullmatch(r"[A-Z0-9-]{5,48}", key) or not re.search("[0-9]", key):
        return False
    if key.isdigit():
        # Reject unbranded numeric collisions with internal stock codes.
        brands = {"0":"ice-watch", "5":"swarovski", "15":"boss", "14":"coach", "25":"tommy-hilfiger"}
        brand = next((v for k,v in brands.items() if key.startswith(k)), None)
        if not brand or brand not in name:
            return False
    return name.endswith("-" + key.lower())


def candidates(host, xml, models):
    by_key = {model_key(k):k for k in models}
    found = {}
    for url in re.findall(r"<loc>\s*([^<>]+?)\s*</loc>", xml):
        name = slug(host,url)
        if not name:
            continue
        parts = name.upper().split("-")
        for i in range(1,len(parts)):
            sku = by_key.get("-".join(parts[i:]))
            if sku and matches(host,url,sku):
                found.setdefault(sku,url)
                break
    return found


def read_map(host, get):
    base = origin(host)
    xml = get(base + MAPS[host])
    if host in ("christ.at","valmano.at"):
        targets = [u for u in re.findall(r"<loc>([^<>]+)</loc>",xml)
                   if re.fullmatch(re.escape(base) + r"sitemaps/Product-de-EUR-[0-9]+\.xml",u)]
        if len(targets) != 1:
            raise ValueError("Unexpected product index")
        time.sleep(2)
        xml = get(targets[0])
    if "</urlset>" not in xml or xml.count("<loc>") < 100:
        raise ValueError("Incomplete sitemap")
    return xml


def refresh(now, models, seeds, get, errors):
    state = json.loads(INDEX.read_text()) if INDEX.exists() else {}
    if seeds or state:
        for host in MAPS:
            entry = state.get(host, {})
            if entry.get("next") and datetime.fromisoformat(entry["next"]) > now:
                continue
            try:
                found = candidates(host, read_map(host,get), models)
                if not found and entry.get("urls"):
                    raise ValueError("Empty index")
                entry = {"time":now.isoformat(), "urls":found,
                         "next":(now+timedelta(hours=12)).isoformat()}
            except (OSError,ValueError) as exc:
                errors.append(f"{host} catalogue unavailable ({type(exc).__name__})")
                entry["next"] = (now+timedelta(hours=2)).isoformat()
            state[host] = entry
        INDEX.parent.mkdir(exist_ok=True)
        INDEX.write_text(json.dumps(state,indent=2,sort_keys=True)+"\n")
    options = {}
    for host in MAPS:
        for sku,url in state.get(host,{}).get("urls",{}).items():
            if sku in models and matches(host,url,sku):
                options.setdefault(sku,[]).append(url)
    for sku,url in seeds.items():
        if any(matches(h,url,sku) for h in PATHS):
            group = options.setdefault(sku,[])
            if url not in group:
                group.append(url)
    return options


def lookup(models, quotes, options, now, links):
    # User-initiated comparisons only. No eBay or Geizhals requests from the bot.
    lines = ["# Model coverage", "", f"{now:%d %b %Y %H:%M UTC} · [Price review](REVIEW.md)", "",
             "One row per reference observed in the last 24 hours. Links open searches. "
             "Verify model, condition, accessories and accepted price. Search results are never used as verified sales.", "",
             "| Reference | Lots | Shop € | Product links | eBay DE | Geizhals AT |",
             "|---|---:|---:|---:|---|---|"]
    for sku in sorted(models,key=lambda k:(k in quotes,-models[k],k)):
        search = quote_plus(sku)
        ebay = "https://www.ebay.de/sch/i.html?_nkw=%22"+search+"%22&LH_Complete=1&LH_Sold=1"
        geiz = "https://geizhals.at/?fs="+search
        price = f"[{quotes[sku]:.2f}]({links[sku]})" if sku in quotes and sku in links else "—"
        lines.append(f"| {sku} | {models[sku]} | {price} | {len(options.get(sku,[]))} | [Sold]({ebay}) | [Offers]({geiz}) |")
    (INDEX.parent/"LOOKUP.md").write_text("\n".join(lines)+"\n")
    n = sum(k in quotes for k in models)
    matched = sum(v for k,v in models.items() if k in quotes)
    return (f"[Model coverage and search links](history/LOOKUP.md) · {n}/{len(models)} models priced · "
            f"{sum(k in options for k in models)} with product links · "
            f"{matched/max(1,sum(models.values())):.1%} of lots with a retail reference · No verified resale prices")
