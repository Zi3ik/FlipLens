"""One exact-reference record per watch. Observed asks never enter sold samples."""
from datetime import datetime, timedelta
from statistics import median
import json
import re

def build(folder,now,market,links):
    b=json.loads((folder/'behavior.json').read_text())
    retail=json.loads((folder/'retail.json').read_text())['offers']
    refs=set(market['catalog'])|set(b['models'])|set(market['research'])|set(market['evidence'])
    fallback={}
    tag=b.get('archive','')
    missing=refs-set(b['models'])
    if missing and re.fullmatch(r'\d{4}-\d{2}-\d{2}',tag):
        for i in {sum(map(ord,k))%16 for k in missing}:
            path=folder/'charts'/f'{tag}-{i}.json'
            if path.exists():
                fallback.update(json.loads(path.read_text()))
    out={}
    for k in sorted(refs):
        v=b['models'].get(k,{})
        row={}
        if v.get('n') and v.get('low') and v.get('median'):
            row.update(n=v['n'],low=round(100*v['low']),mid=round(100*v['median']),hours=24)
        else:
            series=b.get('extra',{}).get(k,[])+fallback.get(k,[])
            lows=[price for age,price in series if price and price>0]
            if lows:
                row.update(n=len(lows),low=min(lows),mid=round(median(lows)),hours=720)
        if k in retail:
            offer=retail[k]
            if timedelta()<=now-datetime.fromisoformat(offer['time'])<=timedelta(days=7) and offer['eur']>0:
                row.update(shop=round(offer['eur']*100),asof=offer['time'])
                if links.get(k,'').startswith('https://'):
                    row['url']=links[k]
        out[k]=row
    return dict(time=b['time'],models=out)

def publish(folder,now,links):
    path=folder/'marketplace.json'
    market=json.loads(path.read_text())
    market['book']=build(folder,now,market,links)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(market,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
    tmp.replace(path)
