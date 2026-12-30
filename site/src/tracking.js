const bufferURL='https://script.google.com/macros/s/AKfycbxim8O59kiJCg6c3s4iGpaL0cDb9NclWLE2RTZ3WZX7VBJk6xUf-zU_w74I2D9xdohVXA/exec'
export async function readBuffer() {
  const response=await fetch(bufferURL,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(25000)})
  if(!response.ok) throw Error()
  const {samples}=await response.json()
  return Promise.all(samples.slice(-15).map(async ([stamp,raw])=>{
    const stream=new Blob([Uint8Array.from(atob(raw),c=>c.charCodeAt(0))]).stream().pipeThrough(new DecompressionStream('gzip'))
    const rows=await new Response(stream).json()
    return {time:new Date(stamp).toISOString(),lots:rows.map(([auction,sku,p,r,endMs])=>({auction,sku,price:p/100,rrp:r/100,endMs}))}
  }))
}
export function rank(saved,scans,archive,clock){
  const ids=new Set(saved.map(s=>s.auction)), byId=new Map()
  for(const s of saved) byId.set(s.auction,{...s})
  const latest=scans.at(-1)?.time
  const ended=new Set(archive.flatMap(h=>Object.keys(h.closed||{})))
  for(const h of scans){
    for(const l of h.lots){
      const old=byId.get(l.auction)
      if(!old||Date.parse(h.time)>=Date.parse(old.time||0))byId.set(l.auction,{...l,time:h.time})
    }
  }
  for(const l of archive.at(-1).lots)if(!byId.has(l.auction))byId.set(l.auction,{...l,time:archive.at(-1).time})
  return [...byId.values()].map(l=>{
    const pinned=ids.has(l.auction)
    const ttl=Math.ceil((l.endMs-clock)/1000)
    const seen=clock-Date.parse(l.time)
    const expired=ttl<=0||ended.has(l.auction)
    const tracked=!expired&&ttl>0&&l.time===latest&&seen>=-5000&&seen<=90000
    const status=ended.has(l.auction)?'Ended':expired?'Time up':tracked?'Tracked':'Unconfirmed'
    const order=tracked?(pinned?0:1):expired?2:3
    return {...l,pinned,order,status,tracked,ttl}
  }).sort((a,b)=>a.order-b.order||(a.tracked?a.endMs-b.endMs:Date.parse(b.time)-Date.parse(a.time)))
}
export const countdown=l=>l.tracked?Math.floor(l.ttl/60)+':'+String(l.ttl%60).padStart(2,'0'):''
