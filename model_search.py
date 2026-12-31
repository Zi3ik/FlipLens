"""Generate discovery queries only. Never assign a price by alias or collection."""
import json
import re
from collections import defaultdict

# Extra English search terms for the first affordable reference batch.
TERMS = {
    "FS6032":"Blue Dive 42mm black dial steel",
    "FS6030":"Blue Dive 42mm green dial gold tone",
    "FS6012":"Carraway 30mm brown leather",
    "RA-AA0C01B39B":"Commuter 41.9mm black dial automatic",
    "RA-AC0F04S30B":"Symphony III white dial automatic",
    "1514117":"Candor automatic 41mm",
    "MK4986":"Lexington green dial 26mm",
    "BRO-BLU-S45":"Chrono S2 blue brown",
    "BRO-ROS-S43":"Chrono S2 rose gold black dial",
    "97B225":"Hudson automatic 39mm",
    "DW00100632":"Classic Mesh Onyx Black",
    "024761":"ICE Power Sunset Violet Night Pink",
}


def clean(value):
    value=re.sub(r"(?<=\d),(?=\d)", ".", str(value or ""))
    return " ".join(re.sub(r"[^\w .+/-]", " ", str(value or "")).split())[:110]


def aliases(sku):
    compact=re.sub(r"[-./]", "",sku)
    out=[compact,re.sub(r"[-./]", " ",sku)]
    if re.fullmatch(r"[A-Z]{2,3}\d{4,9}",sku):
        out.append(re.sub(r"(?<=\D)(?=\d)", " ",sku))
    if re.fullmatch(r"[CM]0\d{2}[-.]\d{3}[-.]\d{2}[-.]\d{3}[-.]\d{2}",sku):
        out.extend([sku.replace("-","."),sku.replace(".","-")])
    return list(dict.fromkeys(x for x in out if x!=sku))


def enrich(folder):
    source=folder/"models.json"
    if not source.exists():
        return {}
    models=json.loads(source.read_text())
    index={}
    owners=defaultdict(set)
    for sku,item in models.items():
        if not re.fullmatch(r"[A-Z0-9._/-]{3,48}",sku):
            continue
        owners[re.sub(r"[-./]","",sku)].add(sku)
        if isinstance(item,dict):
            index[sku]=[clean(item.get("brand")),clean(item.get("name")),TERMS.get(sku,"")]
    for name in ("RESALE","SEARCH"):
        path=folder/(name+".json")
        if not path.exists():
            continue
        data=json.loads(path.read_text())
        for row in data["models"] if name=="RESALE" else data:
            sku=row["sku"]
            brand,title,terms=index.get(sku,["","",""])
            variants=aliases(sku) if len(owners[re.sub(r"[-./]","",sku)])<=1 else []
            row.update(brand=brand,model=title,search_variants=variants,
                       collection_query=f'"{brand}" {terms or title}' if brand and (terms or title) else "")
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n")
    return index
