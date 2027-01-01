"""Minute-bar paper comparison. No orders. Amounts in EUR cents."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
from statistics import median
import json

DAY=86400
NAMES=('Conservative','Experimental','Autonomous')
def wallet():
    return dict(cash=100000,open=[],closed=[],entries=0,signals=0,marks=0)

def new(t):
    return dict(start=t,last=0,frames=0,minutes=0,lots=0,priced=0,gaps=0,
                accounts={name:wallet() for name in NAMES},learn={},pending={},
                history={},alerts=[],shops={},bids={},bidTime=0,seen={})

def margin(price,ask):
    return (price*86+50)//100-1800-ask

def book(w,t,offers,reasons=None):
    if reasons is None:
        reasons={}
    held={x['sku'] for x in w['open']}
    for row in sorted(offers,key=lambda x:(-x['edge']/(1800+x['ask']),x['sku'])):
        if row['sku'] in held or row['ask']+1800>w['cash']:
            key='Already held' if row['sku'] in held else 'Insufficient cash'
            reasons[key]=reasons.get(key,0)+1
            continue
        reasons['Bought']=reasons.get('Bought',0)+1
        w['entries']+=1
        w['cash']-=row['ask']+1800
        w['open'].append(dict(row,t=t))
        held.add(row['sku'])
    assert w['cash']+sum(x['ask']+1800 for x in w['open'])==100000+w['marks']

def sale_limits(market):
    # A single weak result may lower a simulation target, never create a signal.
    limits={}
    for sku,rows in market.get('evidence',{}).items():
        bids=[round(r['eur']*100) for r in rows if r.get('eur',0)>0]
        if bids:
            limits[sku]=int(median(bids))
    for sku,rows in market.get('research',{}).items():
        for source in ('eBay','Tempus Europa','Catawiki Sold','Catawiki'):
            prices=[r['cents'] for r in rows if r.get('source')==source and
                    type(r.get('cents'))==int and r['cents']>0 and
                    r.get('currency','EUR') in ('USD','EUR','GBP') and
                    (source!='eBay' or r.get('buyerFee') is not None)]
            if prices:
                cap=int(median(prices))
                limits[sku]=min(limits.get(sku,cap),cap)
    return limits

def mark(w,t,shops,bids,limits=None):
    # Simulated liquidation after 24h only with a newer independent shop observation.
    remaining=[]
    for p in w['open']:
        sku=p['sku']
        at,price=shops.get(sku,(0,0))
        if at<p['t']+DAY or not price or t-at>DAY or (p['verified'] and not bids.get(sku)):
            remaining.append(p)
            continue
        value=min(price*75//100,bids.get(sku,price))*90//100
        value=min(value,(limits or {}).get(sku,value))
        net=margin(value,p['ask'])
        w['cash']+=p['ask']+1800+net
        w['marks']+=net
        w['closed']=(w['closed']+[dict(p,review=t,mark=value,net=net)])[-30:]
    w['open']=remaining

def remember(s,key,stamp,values):
    # Keep one earlier version for delayed minute samples. Older frames are
    # already rejected by the monotonic cursor.
    clock={'bids':'bidTime','limits':'limitTime'}[key]
    if stamp<=s.get(clock,0):
        return
    s['previous_'+key]=[s.get(clock,0),s.get(key,{})]
    s[key]=values
    s[clock]=stamp

def available(s,key,t):
    clock={'bids':'bidTime','limits':'limitTime'}[key]
    stamp,values=s.get(clock,0),s.get(key,{})
    if stamp>=t:
        stamp,values=s.get('previous_'+key,[0,{}])
    return values if 0<t-stamp<=DAY else {}

def tick(s,t,rows):
    if t<=s['last']:
        return
    gap=s['last'] and t-s['last']>150
    if gap:
        s['gaps']+=1
        s['pending'].clear()
    s['frames']+=1
    s['last']=t
    current={}
    for r in rows:
        k=r['sku']
        if r['price']<=0 or (r.get('endMs') and r['endMs']<=t*1000):
            continue
        if k not in current or r['price']<current[k]['price']:
            current[k]=r
    s['lots']+=len(current)
    for k,p in list(s['pending'].items()):
        if t>=p['t']+3600:
            if p['checks']>=2:
                counts=s['learn'].setdefault(p['group'],[0,0])
                counts[0]+=int(p['best']*100<=p['ask']*95)
                counts[1]+=1
            del s['pending'][k]
        elif k in current and current[k]['auction']!=p['id']:
            p['checks']+=1
            p['best']=min(p['best'],round(current[k]['price']*100))
    bids=available(s,'bids',t)
    limits=available(s,'limits',t)
    for w in s['accounts'].values():
        mark(w,t,s['shops'],bids,limits)
    offers={n:[] for n in NAMES}
    reasons={n:{} for n in NAMES}
    def skip(label,names=NAMES):
        for n in names:
            reasons[n][label]=reasons[n].get(label,0)+1
    for k,r in current.items():
        uid=r['auction']
        ask=round(r['price']*100)
        past=s['history'].setdefault(k,{})
        lows=[v for u,v in past.items() if u!=uid]
        past[uid]=min(ask,past.get(uid,ask))
        if len(past)>24:
            del past[next(iter(past))]
        at,shop=s['shops'].get(k,(0,0))
        if t-at>7*DAY or at>=t:
            shop=0
        bid=bids.get(k)
        if not (shop or bid):
            skip('No benchmark')
            continue
        s['priced']+=1
        if len(lows)<5 or ask+1800>20000:
            skip('Above €182' if ask+1800>20000 else 'Need 5 prior lots')
            continue
        mid=median(lows)
        rank=sum(x<=ask for x in lows)/len(lows)
        group=('low' if rank<=.25 else 'mid' if rank<=.5 else 'high')+('-cheap' if ask<=10000 else '-dear')
        wins,n=s['learn'].get(group,[0,0])
        cheaper=(wins+2)/(n+4)
        s['pending'].setdefault(k,dict(t=t,id=uid,ask=ask,best=ask,checks=0,group=group))
        for name in NAMES:
            if name=='Conservative':
                if not bid or not shop or ask>mid:
                    skip('Need 3 bids' if not bid else 'No shop price' if not shop else 'Above median',[name])
                    continue
                target=min(shop*80//100,bid)*90//100
                required=max(1500,(ask+1809)//10)
            elif name=='Experimental':
                if rank>.5:
                    skip('Above lower half',[name])
                    continue
                target=min(shop*75//100,bid or shop) if shop else bid
                required=1000
            else:
                if rank>.5 or cheaper>.60:
                    skip('Above lower half' if rank>.5 else 'Likely cheaper later',[name])
                    continue
                target=min(shop*70//100,bid or shop) if shop else bid
                required=round(600+2200*cheaper)
            target=min(target,limits.get(k,target))
            edge=margin(target,ask)
            if edge<required:
                skip('Margin too low',[name])
                continue
            rec=dict(id=uid,sku=k,ask=ask,target=target,edge=edge,verified=bool(bid),capped=k in limits,
                     cheaper=round(cheaper,3),examples=n,required=required)
            offers[name].append(rec)
            s['accounts'][name]['signals']+=1
            if name=='Conservative' and uid not in s['seen']:
                s['alerts']=(s['alerts']+[dict(rec,t=t)])[-10:]
                s['seen'][uid]=t
    for name,w in s['accounts'].items():
        book(w,t,offers[name],reasons[name])
        w['scan']=dict(time=t,models=len(current),outcomes=reasons[name])
    s['seen']={u:v for u,v in s['seen'].items() if t-v<DAY}

def play(s,frames):
    pending=s.pop('delayed',None)
    for t,source,r in sorted(frames,key=lambda x:(x[0],x[1])):
        if t<=s['last']:
            continue
        # Shop fetches occur after scan start. Release only at the next main scan.
        if source=='evidence':
            if r.get('bid'):
                s['bids'][r['sku']]=r['bid']
            else:
                s['bids'].pop(r['sku'],None)
            s['bidTime']=t
            continue
        if source=='main' and pending:
            for k,v in pending.items():
                if v:
                    s['shops'][k]=[t-1,round(v*100)]
                else:
                    s['shops'].pop(k,None)
        tick(s,t,r["lots"])
        if source=='main':
            pending={k:None for k in r.get('attempted',[])}
            pending.update(r.get('shops',{}))
        else:
            s['minutes']+=1
    s['delayed']=pending

def summary(s):
    out={k:s[k] for k in ('start','last','frames','minutes','lots','priced','gaps','accounts','learn','alerts')}
    out['examples']=sum(x[1] for x in s['learn'].values())
    return out

def frames(folder,now,after,historical=False):
    out=[]
    for day in (now.date()-timedelta(days=1),now.date()):
        journal=folder/'paper'/(day.isoformat()+'.jsonl')
        if historical and journal.exists():
            with journal.open() as f:
                for line in f:
                    r=json.loads(line)
                    if r.get('event')=='decision' and after<r['t']<=now.timestamp():
                        out.append((r['t'],'evidence',r))
        for prefix,kind in [('google-','minute'),('','main')]:
            path=folder/(prefix+day.isoformat()+'.jsonl')
            if not path.exists():
                continue
            with path.open() as f:
                for line in f:
                    r=json.loads(line)
                    t=int(datetime.fromisoformat(r['time']).timestamp())
                    if after<t<=int(now.timestamp()):
                        out.append((t,kind,r))
    return out

def write(path,d):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(d,separators=(',',':'),allow_nan=False))
    tmp.replace(path)

def price_report(folder,live,replay):
    def read(name):
        p=folder/name
        return json.loads(p.read_text()) if p.exists() else {}
    m=read('marketplace.json')
    b=read('behavior.json')
    keys={x['sku'] for block in (live,replay) for w in block['accounts'].values() for x in w['open']}
    prices={}
    for k in keys:
        stats=b.get('models',{}).get(k,{})
        prices[k]=dict(name=' · '.join(v for v in m.get('catalog',{}).get(k,[])[:2] if v),
                       low=stats.get('low'),typical=stats.get('median'),count=stats.get('n',0),
                       bids=[x['eur'] for x in m.get('evidence',{}).get(k,[])],
                       sales=m.get('research',{}).get(k,[]))
    return dict(models=prices,observed=b.get('time'),checked=m.get('last'))

def publish(folder,now):
    path=folder/'league_state.json'
    t=int(now.timestamp())
    data=json.loads(path.read_text()) if path.exists() else {}
    if not data:
        events=frames(folder,now,t-DAY,True)
        if not any(x[1]!='evidence' for x in events):
            return
        replay=new(min(x[0] for x in events))
        play(replay,events)
        write(folder/'league_replay.json',summary(replay))
        data=new(t)
        for k in ('history','learn','shops','delayed'):
            data[k]=replay[k]
    else:
        events=frames(folder,now,max(data['start'],data['last']))
        if not events:
            return
        play(data,events)
    # Never backdate the present bid sample into the historical test.
    report=folder/'paper.json'
    if report.exists():
        p=json.loads(report.read_text())
        if p['last']<=t and t-p['last']<DAY:
            remember(data,'bids',p['last'],{k:round(median(x['eur'] for x in rows)*100)
                          for k,rows in p['evidence'].items() if len(rows)>=3})
    market=folder/'marketplace.json'
    if market.exists():
        m=json.loads(market.read_text())
        if 0<=t-m['last']<DAY:
            if m['last']>data.get('marketVersion',0):
                remember(data,'limits',t,sale_limits(m))
                data['marketVersion']=m['last']
    tracking=json.loads((folder/'tracker.json').read_text())
    known=list(tracking['sales'].values())
    delays=[(datetime.fromisoformat(x['checked']).date()-datetime.fromtimestamp(x['first'],timezone.utc).date()).days
            for x in known if x.get('first')]
    cohorts={}
    for n in (7,30,90):
        mature=[x for x in known if x.get('first') and t-x['first']>=n*DAY]
        found=sum((datetime.fromisoformat(x['checked']).date()-datetime.fromtimestamp(x['first'],timezone.utc).date()).days<n for x in mature)
        total=len(mature)+sum(t-x['first']>=n*DAY for group in ('watching','unresolved') for x in tracking.get(group,{}).values())
        cohorts[str(n)]=dict(found=found,total=total)
    liquidity=dict(open=len(tracking['watching']),missing=len(tracking.get('unresolved',{})),closed=len(known),
                   days=median(delays) if len(delays)>=5 else None,
                   cohorts=cohorts)
    write(path,data)
    replay=json.loads((folder/'league_replay.json').read_text())
    write(folder/'league.json',dict(live=summary(data),replay=replay,prices=price_report(folder,data,replay),
                                   liquidity=liquidity,updated=t))

if __name__=='__main__':
    import backup
    import sys
    if '--main' not in sys.argv:
        backup.update()
    publish(Path('history'),datetime.now(timezone.utc))
