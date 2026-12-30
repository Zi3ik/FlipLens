const bufferURL='https://script.google.com/macros/s/AKfycbxim8O59kiJCg6c3s4iGpaL0cDb9NclWLE2RTZ3WZX7VBJk6xUf-zU_w74I2D9xdohVXA/exec'
export async function readBuffer() {
  const response=await fetch(bufferURL,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(25000)})
  if(!response.ok) throw Error()
  const {samples}=await response.json()
  const decoded=await Promise.allSettled(samples.slice(-15).map(async ([stamp,raw])=>{
    const stream=new Blob([Uint8Array.from(atob(raw),c=>c.charCodeAt(0))]).stream().pipeThrough(new DecompressionStream('gzip'))
    const rows=await new Response(stream).json()
    if(!Number.isSafeInteger(stamp)||stamp>Date.now()+5000||stamp<Date.now()-86400000||!Array.isArray(rows)||!rows.length||rows.length>300||
      rows.some(([id,sku,ask,rrp,end])=>!/^[a-f0-9-]{36}$/.test(id)||!/^[A-Z0-9._/-]{3,48}$/.test(sku)||!Number.isSafeInteger(ask)||!Number.isSafeInteger(rrp)||ask<=0||ask>rrp||rrp>=1e8||(end!==undefined&&(!Number.isSafeInteger(end)||Math.abs(end-stamp)>=86400000)))||
      new Set(rows.map(r=>r[0])).size!==rows.length)throw Error('Invalid snapshot')
    return {time:new Date(stamp).toISOString(),lots:rows.map(([auction,sku,p,r,endMs])=>({auction,sku,price:p/100,rrp:r/100,endMs}))}
  }))
  return decoded.filter(r=>r.status==='fulfilled').map(r=>r.value).sort((a,b)=>a.time.localeCompare(b.time))
}
export function rank(saved,scans,archive,clock,checks={}){
  const ids=new Set(saved.map(s=>s.auction)), byId=new Map()
  for(const [id,result] of Object.entries(checks)){
    if(result.state==='ended'&&result.last&&clock-result.endedAt<900000)byId.set(id,result.last)
  }
  for(const s of saved) byId.set(s.auction,{...s})
  const latest=scans.at(-1)?.time
  const full=scans.filter(h=>h.active).at(-1)
  const ended=new Set(archive.flatMap(h=>Object.keys(h.closed||{})))
  for(const h of scans){
    for(const l of h.lots){
      const old=byId.get(l.auction)
      if(!old||Date.parse(h.time)>=Date.parse(old.time||0))byId.set(l.auction,{...l,time:h.time})
    }
  }
  const last=archive.at(-1)
  for(const l of last.lots){
    const old=byId.get(l.auction)
    if(!old||Date.parse(last.time)>Date.parse(old.time||0))byId.set(l.auction,{...old,...l,time:last.time})
  }
  return [...byId.values()].map(l=>{
    const pinned=ids.has(l.auction)
    const check=checks[l.auction]
    const direct=full?.active.get(l.auction)
    const listed=direct?.sku===l.sku&&clock-Date.parse(full.time)<30000
    const checked=check?.state==='active'&&clock-check.stamp<25000
    const endMs=(listed&&direct.endMs)||(checked&&check.endMs)||l.endMs
    if(check?.state==='ended')ended.add(l.auction)
    const ttl=Math.ceil((endMs-clock)/1000)
    const seen=clock-Date.parse(l.time)
    const expired=ttl<=0||ended.has(l.auction)
    const tracked=!expired&&ttl>0&&(listed||checked||((l.time===latest||l.time===last.time&&(!latest||Date.parse(last.time)>Date.parse(latest)))&&seen>=-5000&&seen<=90000))
    const status=ended.has(l.auction)?'Ended':expired?'Time up':tracked?'Tracked':'Unconfirmed'
    const order=tracked?(pinned?0:1):expired?2:3
    return {...l,endMs,pinned,order,status,tracked,ttl,endedAt:check?.endedAt,verified:checked||listed}
  }).sort((a,b)=>a.order-b.order||(a.tracked?a.endMs-b.endMs:Date.parse(b.time)-Date.parse(a.time)))
}
export const countdown=l=>l.tracked?Math.floor(l.ttl/60)+':'+String(l.ttl%60).padStart(2,'0'):''

function parseWatches_(page) {
  const refs = new Map(), seen = new Set(), rows = [];
  const products = /id:"([a-f0-9-]{36})",priceAlgorithm:"decayTimeLinear",state:"active",duration:(\d+),startAt:"([^"]+)",endedAt:null,.{1,430}?sku:"([a-zA-Z0-9._/-]{3,48})"/g;
  const cards = /<a [^>]*href="[^"]*\/auctions\/([a-f0-9-]{36})"[^>]*>([\s\S]*?)<\/a>/g;
  let m;
  while ((m = products.exec(page))) {
    const end = Date.parse(m[3]) + Number(m[2])*1000;
    if (Number.isFinite(end)) refs.set(m[1], [m[4].toUpperCase(), end, Number(m[2])]);
  }
  while ((m = cards.exec(page))) {
    const id = m[1];
    if (!refs.has(id) || seen.has(id)) continue;
    const label = m[2].replace(/<[^>]+>/g, ' ').replace(/&nbsp;|&#160;/g, ' ')
      .replace(/&euro;|&#8364;/g, '€').replace(/\s+/g,' ');
    if (/beendet|beginnt|ended|starts/i.test(label)) continue;
    const euros = (label.match(/[0-9][0-9.]*,\d\d\s*€/g) || []).map(x => Number(x.replace(/\D/g,'')));
    if (euros.length !== 2 || !(euros[0] > 0 && euros[0] <= euros[1] && euros[1] < 100000000)) continue;
    seen.add(id);
    rows.push([id, refs.get(id)[0], euros[0], euros[1], refs.get(id)[1],refs.get(id)[2]]);
  }
  return rows;
}

export function catalogue(html,now){
  const stamp=Number(html.match(/dehydratedAt:(\d{13})/)?.[1])
  if(!stamp||now-stamp>22000||stamp>now+1500)throw Error('Old catalogue')
  const models=metadata(html)
  const lots=parseWatches_(html).map(([auction,sku,p,r,endMs,duration])=>{
    const linear=duration>0&&Math.abs((endMs-stamp)-p/r*duration*1000)<350
    return {...models.get(sku),auction,sku,price:p/100,rrp:r/100,endMs,duration:linear?duration:null}
  })
  if(!lots.length)throw Error('No matching cards')
  const active=new Map()
  for(const record of auctionStates(html)){
    if(record.state==='active'&&record.endMs>stamp)active.set(record.auction,record)
  }
  return {time:new Date(stamp).toISOString(),lots,active}
}
export function estimate(l,clock){
  if(!l.tracked||!l.duration||clock-Date.parse(l.time)>22000||l.endMs<=clock)return null
  const cents=Math.round(l.rrp*(l.endMs-clock)/(10*l.duration))
  return cents>0?Math.min(l.price,cents/100):null
}
export function evidence(data,clock){
  const map=new Map(),used=new Set()
  if(!data?.lots)return map
  for(const [sku,entries] of Object.entries(data.lots)){
    const prices=[]
    let condition=0,kit=0
    for(const e of entries){
      const age=clock-Date.parse(e.checked??data.checked)
      if(!(age>=0&&age<30*86400000))continue
      const id=e.url.match(/^https:\/\/www\.catawiki\.com\/(?:en|de|it|fr|nl|es|ja)\/l\/(\d+)(?:-[a-z0-9-]+)?$/)?.[1]
      if(!id||used.has(id)||!Number.isFinite(e.eur)||e.eur<=0)continue
      used.add(id);prices.push(e.eur)
      if(e.condition)condition++
      if(e.kit)kit++
    }
    const n=prices.length
    if(n<3)continue
    prices.sort((a,b)=>a-b)
    const median=(prices[Math.floor(n/2)]+prices[Math.floor((n-1)/2)])/2
    map.set(sku,{n,median,condition,kit,low:prices[0],high:prices[n-1],limit:Math.round(median*86-1800)/100})
  }
  return map
}

function metadata(html){
  const brands=new Map([...html.matchAll(/id:"([a-f0-9-]{36})",slug:"[^"]+",name:"([^"]{1,100})"/g)].map(m=>[m[1],m[2]]))
  const out=new Map()
  for(const part of html.split('brandId:"').slice(1)){
    const m=part.match(/^([a-f0-9-]{36})",sku:"([a-zA-Z0-9._/-]{3,48})",name:("(?:[^"\\]|\\.){1,240}")/)
    if(!m||!brands.has(m[1]))continue
    try{
      const photos=[...part.slice(0,8500).matchAll(/url:"(https:\/\/cdn\.sweetspot\.auction\/p\/[\w./%-]+\.webp)"/g)].map(x=>x[1])
      out.set(m[2].toUpperCase(),{brand:brands.get(m[1]),name:JSON.parse(m[3]),photos:[...new Set(photos)].slice(0,8)})
    }catch{}
  }
  return out
}

function* auctionStates(html){
  const pattern=/id:"([a-f0-9-]{36})",priceAlgorithm:"[^"]+",state:"(active|ended)",duration:(\d+),startAt:"([^"]+)",endedAt:(null|"[^"]+"),.{1,430}?sku:"([a-zA-Z0-9._/-]{3,48})"/g
  for(const [,auction,state,seconds,start,end,ref] of html.matchAll(pattern)){
    const endMs=Date.parse(start)+Number(seconds)*1000
    const endedAt=end==='null'?null:Date.parse(end.slice(1,-1))
    if(!Number.isFinite(endMs)||(state==='active'?endedAt!==null:!Number.isFinite(endedAt)))continue
    yield {auction,state,endMs,endedAt,sku:ref.toUpperCase()}
  }
}
export function readStatus(html,lot,clock){
  for(const r of auctionStates(html)){
    if(r.auction!==lot.auction||r.sku!==lot.sku)continue
    const stamp=Number(html.match(/dehydratedAt:(\d{13})/)?.[1])
    if(r.state==='ended'&&r.endedAt<=clock+5000)return r
    if(r.state==='active'&&r.endMs>clock&&stamp<=clock+5000&&clock-stamp<25000)return {...r,stamp}
  }
  return null
}

export function validOffers(snapshot,retail,clock){
  const valid=Object.create(null)
  const add=(sku,eur,time)=>{
    const age=clock-Date.parse(time)
    if(age>=-5000&&age<=604800000&&Number.isFinite(eur)&&eur>0&&(!valid[sku]||Date.parse(time)>=Date.parse(valid[sku].time)))valid[sku]={eur,time}
  }
  for(const [sku,entry] of Object.entries(retail?.offers||{})){
    if(Date.parse(snapshot.time)>Date.parse(retail.time)&&snapshot.attempted?.includes(sku))continue
    if(entry)add(sku,entry.eur,entry.time)
  }
  if(!retail||Date.parse(snapshot.time)>=Date.parse(retail.time)){
    for(const [sku,eur] of Object.entries(snapshot.shops))add(sku,eur,snapshot.time)
  }
  return valid
}
