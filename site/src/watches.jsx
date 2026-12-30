import React,{useEffect,useRef,useState} from 'react'
import {Bell,BellRing,ChevronLeft,ChevronRight,Watch,X,Check} from 'lucide-react'

export const titleOf=l=>[l.brand,l.name].filter(Boolean).join(' · ')||l.sku
export const matches=(l,q)=>q.toLowerCase().trim().split(/\s+/).every(w=>(titleOf(l)+' '+l.sku).toLowerCase().includes(w))
function stored(key,fallback){
 try{return JSON.parse(localStorage.getItem('fl.'+key))??fallback}catch{return fallback}
}
function persist(key,value){
 try{localStorage.setItem('fl.'+key,JSON.stringify(value))}catch{}
}
export function useModels(scans,direct,history,connected){
 const [models,set]=useState({})
 useEffect(()=>{
   async function load(){
     try{
       const r=await fetch('https://raw.githubusercontent.com/Zi3ik/FlipLens/main/history/models.json',{cache:'no-store',credentials:'omit'})
       if(r.ok)set(await r.json())
     }catch{}
   }
   load();const timer=setInterval(load,300000);return()=>clearInterval(timer)
 },[])
 const [local,remember]=useState(()=>stored('models',{}))
 useEffect(()=>{
   if(!direct.length&&!scans.length&&!connected)return
   remember(prev=>{
     const next={...prev}
     for(const batch of [...(connected?history:[]),...scans,...direct]){
       for(const l of batch.lots){
         if(l.brand)next[l.sku]={brand:l.brand,name:l.name,photos:l.photos}
         else if(!Object.hasOwn(next,l.sku))next[l.sku]=null
       }
     }
     persist('models',next)
     return next
   })
 },[direct,scans,history,connected])
 return {...local,...Object.fromEntries(Object.entries(models).filter(([k,v])=>v||!local[k]))}
}

export function Gallery({lot}){
 const [i,set]=useState(0),start=useRef(null)
 const pics=(lot.photos||[]).filter(s=>/^https:\/\/cdn\.sweetspot\.auction\/p\/[\w./%-]+\.webp$/.test(s))
 const n=pics.length,move=d=>set(v=>(v+d+n)%n)
 const [bad,fail]=useState([])
 if(!n)return <Watch size={44} color="#ff6363"/>
 return <div className="gallery" onTouchStart={e=>start.current=e.touches[0].clientX} onTouchEnd={e=>{
   const dx=e.changedTouches[0].clientX-start.current
   if(Math.abs(dx)>40)move(dx>0?-1:1)
 }}>
  {bad.includes(i)?<span>Photo unavailable</span>:<img key={pics[i]} src={pics[i]+'?width=800'} alt={titleOf(lot)+' · '+(i+1)} referrerPolicy="no-referrer" onError={()=>fail(v=>[...v,i])}/>}
  {n>1&&<><button aria-label="Previous photo" onClick={()=>move(-1)}><ChevronLeft/></button><button aria-label="Next photo" onClick={()=>move(1)}><ChevronRight/></button><b>{i+1} / {n}</b></>}
 </div>
}

export function useAlerts(ranked){
 const [rules,set]=useState(()=>stored('rules',[]))
 const [open,show]=useState(false),[notice,notify]=useState(null)
 const seen=useRef(new Set(stored('seen',[])))
 const toggle=id=>set(prev=>{
   const next=prev.includes(id)?prev.filter(x=>x!==id):[...prev,id]
   persist('rules',next);return next
 })
 const hits=ranked.filter(l=>l.tracked&&(rules.includes('m:'+l.sku)||l.brand&&rules.includes('b:'+l.brand)))
 useEffect(()=>{
   if(document.hidden)return
   const fresh=hits.filter(l=>!seen.current.has(l.auction))
   if(!fresh.length)return
   for(const l of fresh)seen.current.add(l.auction)
   seen.current=new Set([...seen.current].slice(-1500));persist('seen',[...seen.current])
   notify({first:fresh[0],count:fresh.length})
 })
 useEffect(()=>{if(notice){const id=setTimeout(()=>notify(null),11000);return()=>clearTimeout(id)}},[notice])
 return {rules,toggle,open,show,hits,notice,notify}
}

export function Follow({id,alerts,children}){
 const yes=alerts.rules.includes(id)
 return <button className="follow" aria-pressed={yes} onClick={()=>alerts.toggle(id)}>{yes?<Check size={15}/>:<Bell size={15}/>}{children}</button>
}
export function Alerts({alerts:a,models,openLot}){
 const [limit,more]=useState(100)
 const dialog=useRef(),[tab,choose]=useState('Models'),[q,search]=useState('')
 useEffect(()=>{if(a.open)dialog.current.showModal();else dialog.current.close()},[a.open])
 const visit=l=>{a.show(false);a.notify(null);openLot(l)}
 const fire=a.notice&&a.hits.find(l=>l.auction===a.notice.first.auction)
 const brands=[...new Set(Object.values(models).map(v=>v?.brand).filter(Boolean))].sort()
 const rows=!a.open?[]:tab==='Following'?a.rules:tab==='Brands'?brands.map(b=>'b:'+b):Object.keys(models).map(k=>'m:'+k)
 const item=id=>id.startsWith('b:')?{sku:'Brand',brand:id.slice(2)}:{sku:id.slice(2),...models[id.slice(2)]}
 const options=rows.filter(id=>matches(item(id),q)).sort((x,y)=>titleOf(item(x)).localeCompare(titleOf(item(y))))
 return <>
 {fire&&!a.open&&<aside className="notice" role="status"><BellRing size={19}/><button onClick={()=>visit(fire)}>{titleOf(fire)}<small>{fire.sku} · Tracked now{a.notice.count>1?' · +'+(a.notice.count-1)+' more':''}</small></button><button aria-label="Dismiss" onClick={()=>a.notify(null)}><X size={16}/></button></aside>}
 <dialog className="alerts" ref={dialog} onCancel={()=>a.show(false)} aria-label="Auction alerts">
 <div className="ahead"><Bell size={19}/> Auction alerts<button aria-label="Close alerts" onClick={()=>a.show(false)}><X size={20}/></button></div>
 <p>Get a notice here when a matching auction is tracked. Keep FlipLens open. Saved in this browser.</p>
 <div className="modes">{['Models','Brands','Following'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>{choose(t);search('')}}>{t}{t==='Following'?' '+a.rules.length:''}</button>)}</div>
 <input aria-label="Search alerts" placeholder="Brand, model or reference" value={q} onChange={e=>search(e.target.value)}/>
 <div className="options" key={tab+q}>
 {tab==='Following'&&a.hits.filter(l=>matches(l,q)).map(l=><button key={l.auction} onClick={()=>visit(l)}>{titleOf(l)} · Tracked ↗</button>)}
 {options.slice(0,limit).map(id=><div key={id}><span>{titleOf(item(id))}<small>{item(id).sku}</small></span><Follow id={id} alerts={a}>{a.rules.includes(id)?'On':'Add'}</Follow></div>)}
 {!options.length&&<p>{tab==='Following'&&!q?'Choose a model or brand to get started.':'No matches in recorded auctions.'}</p>}
 {options.length>limit&&<button onClick={()=>more(limit+100)}>Show more · {limit} of {options.length}</button>}
 </div></dialog></>
}
