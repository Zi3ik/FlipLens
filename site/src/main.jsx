import Charts from './Charts.jsx'
import {Gallery,Alerts,Follow,useModels,useAlerts,matches,titleOf} from './watches.jsx'
import {Bell} from 'lucide-react'
import {validOffers,readStatus,catalogue,estimate,evidence,rank, readBuffer, countdown} from './tracking.js'
import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowDown,ArrowUpRight,Download,Search,Radar,ChartNoAxesCombined,Calculator,Bookmark,History,FileText,Watch,ChevronLeft,CornerDownLeft,Command,Menu,X,Check,ArrowRight,SlidersHorizontal} from 'lucide-react'
const emptySnapshot={lots:[],shops:{},time:null}
import './style.css'

const repo='https://github.com/Zi3ik/FlipLens', report=repo+'/blob/main/MARKET.md'
const feed='https://raw.githubusercontent.com/Zi3ik/FlipLens/main/observations.json'
const money=n=>new Intl.NumberFormat('en-IE',{style:'currency',currency:'EUR'}).format(n)
const date=t=>new Date(t).toLocaleString('en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Europe/Vienna'})+' Vienna'
const url=l=>'https://sweetspot.auction/de/auctions/'+l.auction
const commands=[
 ['Scan watch auctions',Radar,'#ff565c','Command','scan'],
 ['Compare retail prices',ChartNoAxesCombined,'#659cff','Command','compare'],
 ['Calculate resale margin',Calculator,'#aa7bff','Tool','calc'],
 ['Open watchlist',Bookmark,'#ffaf48','Collection','saved'],
 ['View price history',History,'#37ccab','Command','history'],
 ['Market report',FileText,'#8e98ab','Quicklink','report']
]
function Mark(){return <svg viewBox="0 0 32 32" width="29" height="29" aria-hidden="true"><path fill="#ff6464" d="M10 3H32L27 10H5ZM5 13H24L19 20H0ZM5 23H14L9 30H0Z"/></svg>}
function Logo(){return <a href="#top" className="flex items-center gap-2 font-semibold text-[19px] tracking-tight"><Mark/>FlipLens</a>}
function Tile({icon:Icon,color}){return <span className="icon" style={{'--c':color}}><Icon size={18} strokeWidth={1.85}/></span>}
function Calc({lot}){
 const [v,set]=useState([lot?.approx??lot?.price??150,lot?.bid?.median??0,14,18])
 const net=v[1]*(1-v[2]/100)-v[3]-v[0]
 return <div className="p-6 grid grid-cols-2 gap-4 text-sm">
 {lot?.approx!=null&&<small className="col-span-2">Purchase price frozen at the estimate when opened. Edit to match checkout.</small>}
 {['Purchase (€)','Expected sale (€)','Fees (%)','Other costs (€)'].map((name,i)=><label key={name}>{name}<input type="number" value={v[i]} min="0" max={i===2?100:undefined} step="any" onChange={e=>set(v.map((a,j)=>i===j?e.target.value:a))}/></label>)}
 <div className="col-span-2">Estimated margin before tax and labour<strong className="block text-2xl mt-2">{v.some(n=>n===''||n<0)||v[2]>100||!Number(v[1])?'Enter a valid sale and costs':money(net)}</strong></div></div>
}
function Viewer({src,close}){
 const ref=useRef()
 useEffect(()=>{const d=ref.current;d.showModal();return()=>d.close()},[])
 return <dialog ref={ref} className="viewer" onCancel={close} aria-label="Sweetspot live view">
  <div><strong>Sweetspot</strong><a href={src} target="_blank" rel="noreferrer">Open site <ArrowUpRight size={15}/></a><button aria-label="Close live view" onClick={close}><X size={20}/></button></div>
  <p>Official page · Check availability here. For checkout or if the page is blank, use Open site.</p>
  <iframe title="Sweetspot live auctions" referrerPolicy="no-referrer" sandbox="allow-scripts allow-same-origin" src={src}/>
 </dialog>
}
function Patterns({lot,data,clock}){
 const s=data?.models?.[lot.sku]
 const age=clock-Date.parse(data?.time)
 const fmt=sec=>sec>=3600?(sec/3600).toFixed(1)+' h':sec>=60?Math.round(sec/60)+' min':sec+'s'
 const price=lot.approx??lot.price
 const delta=s?.median?100*(price/s.median-1):null
 const elapsed=lot.tracked&&lot.duration?lot.duration-(lot.endMs-clock)/1000:null
 const peers=elapsed>=0&&elapsed!=null?s?.durations?.filter(t=>t>elapsed):null
 const enough=peers?.length>=30
 const soon=enough?peers.filter(t=>t<=elapsed+30).length:null
 return <div className="scenario w-full">
 <a href={repo+'/blob/main/history/BEHAVIOR.md'} target="_blank" rel="noreferrer" className="text-sm font-medium">Auction patterns · 24h ↗</a>
 {!s||age>1800000?<small>{data?(age>1800000?'Update overdue. Check the report.':'No recent records for this watch.'):'Waiting for market data…'}</small>:<>
 {s.series?.length>0&&<Charts key={lot.auction} lot={lot} summary={s} stamp={data.time} report={data} base={feed.replace('observations.json','history/charts/')}/>}
 <small>{s.count} auctions seen {s.gap!=null?'· Median gap '+fmt(s.gap):''}</small>
 {s.n>=5&&delta!=null?<><strong className={delta<0?'plus':''}>{lot.approx!=null?'Estimated price':'Last ask'} · {Math.abs(delta)<0.05?'At median':Math.abs(delta).toFixed(1)+'% '+(delta<0?'below':'above')+' typical low'}</strong>
 <small>Median {money(s.median)} · Average {money(s.mean)} · Lowest {money(s.low)}</small>
 <small>{s.n} observed lows · {s.repeat} auctions seen more than once. Actual prices may have fallen further.</small></>:<small>Building a baseline · {s.n}/5 observed lows</small>}
 <small>{s.closes>=3?'Median duration '+fmt(s.seconds)+' · '+s.closes+' verified endings':'Duration sample · '+s.closes+'/3 verified endings'} (30 days)</small>
 {lot.tracked&&<small>{enough?soon+' of '+peers.length+' past auctions still running at this age ended within 30s ('+Math.round(100*soon/peers.length)+'%).':elapsed==null?'Waiting for the start time.':'30s estimate needs 30 comparable endings.'}</small>}
 </>}
 </div>
}

function App(){
 const [patterns,setPatterns]=useState(null)
 useEffect(()=>{
   async function load(){
     try{
       const r=await fetch(feed.replace('observations.json','history/behavior.json'),{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(20000)})
       if(r.ok)setPatterns(await r.json())
     }catch{}
   }
   load()
   const timer=setInterval(load,300000)
   return()=>clearInterval(timer)
 },[])
 const [viewer,show]=useState(null)
 const [history,setHistory]=useState([]),[connected,connect]=useState(false),[menu,toggle]=useState(false)
 const [view,setView]=useState('scan'),[q,query]=useState(''),[active,select]=useState(0),[chosen,pick]=useState(null)
 const [saved,save]=useState(()=>{try{return JSON.parse(localStorage.fliplens||'[]')}catch{return []}})
 const input=useRef(),box=useRef(),list=useRef()
 const [clock,tick]=useState(Date.now),[scans,setScans]=useState([]),[loading,busy]=useState(true)
 const [filter,choose]=useState('All')
 const [retail,setRetail]=useState(null)
 const current=history.at(-1)||emptySnapshot
 const offers=validOffers(current,retail,clock)
 const now={...current,shops:Object.fromEntries(Object.entries(offers).map(([k,x])=>[k,x.eur]))}
 const [direct,setDirect]=useState([]),[bids,setBids]=useState(null)
 const market=evidence(bids,clock)
 const stream=[...scans,...direct].sort((a,b)=>Date.parse(a.time)-Date.parse(b.time))
 const latest=stream.at(-1)
 useEffect(()=>{
   fetch(feed.replace('observations.json','comparables.json'),{credentials:'omit',signal:AbortSignal.timeout(20000)}).then(r=>r.json()).then(setBids).catch(()=>{})
 },[])
 useEffect(()=>{
   let stop=false,timer,waiting=false,next=0
   async function poll(){
     if(stop||document.hidden||waiting)return
     clearTimeout(timer)
     if(Date.now()<next){timer=setTimeout(poll,next-Date.now());return}
     waiting=true
     next=Date.now()+15000
     try{
       const r=await fetch('https://sweetspot.auction/de/categories/watches',{cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(18000)})
       if(!r.ok){next=Date.now()+120000;return}
       const page=catalogue(await r.text(),Date.now())
       if(!stop)setDirect(old=>[...old.slice(-3),page])
     }catch{next=Date.now()+45000}
     finally{waiting=false;if(!stop)timer=setTimeout(poll,Math.max(3000,next-Date.now()))}
   }
   poll()
   document.addEventListener('visibilitychange',poll)
   return()=>{stop=true;clearTimeout(timer);document.removeEventListener('visibilitychange',poll)}
 },[ ])
 const age=latest?Math.max(0,Math.floor((clock-Date.parse(latest.time))/1000)):null
 const fresh=age!==null&&age<=90
 const [brand,byBrand]=useState('')
 const models=useModels(scans,direct,history,connected)
 const [checks,checked]=useState(()=>{try{return JSON.parse(sessionStorage.flEnded||'{}')}catch{return {}}})
 const [checking,mark]=useState(null), nextCheck=useRef(new Map()), pause=useRef(0)
 const ranked=rank(saved,stream,history.length?history:[emptySnapshot],clock,checks).map(l=>{
   const card=direct.at(-1)?.lots.find(x=>x.auction===l.auction)
   const linked=card&&card.endMs===l.endMs&&card.rrp===l.rrp&&clock-Date.parse(direct.at(-1).time)<=22000
   const approx=linked?estimate({...l,duration:card.duration},clock):null,bid=market.get(l.sku)
   return {...models[l.sku],...l,duration:card?.duration||l.duration,approx,bid,margin:bid?Math.round((bid.limit-(approx??l.price))*100)/100:null}
 })
 const alerts=useAlerts(ranked)
 const brands=[...new Set(ranked.map(l=>l.brand).filter(Boolean))].sort()
 const lot=view==='detail'?ranked.find(l=>l.auction===chosen.auction)||{
   ...chosen,...rank([],stream,[{lots:[chosen],time:chosen.time}],clock,checks).find(l=>l.auction===chosen.auction),approx:null,bid:null
 }:chosen
 const tracked=ranked.filter(l=>l.tracked).length
 useEffect(()=>{
   let stop=false,timer,running=false
   async function refresh(){
     if(stop||running||document.hidden)return
     clearTimeout(timer);running=true
     let delay=60000
     try{
       const recent=await readBuffer()
       if(!stop&&recent.length){
         setScans(recent)
         const target=Date.parse(recent.at(-1).time)+67000-Date.now()
         delay=Math.min(60000,Math.max(20000,target))
       }
     }catch{}finally{running=false;if(!stop){busy(false);timer=setTimeout(refresh,delay)}}
   }
   refresh()
   const second=setInterval(()=>tick(Date.now()),1000)
   document.addEventListener('visibilitychange',refresh)
   return()=>{stop=true;clearTimeout(timer);clearInterval(second);document.removeEventListener('visibilitychange',refresh)}
 },[])
 useEffect(()=>{
   if(!stream.length)return
   save(prev=>{
     const updated=prev.map(l=>{
       const last=stream.slice().reverse().find(h=>h.lots.some(x=>x.auction===l.auction))
       return last&&Date.parse(last.time)>=Date.parse(l.time||0)?{...last.lots.find(x=>x.auction===l.auction),time:last.time}:l
     })
     try{localStorage.fliplens=JSON.stringify(updated)}catch{}
     return updated
   })
 },[scans,direct])
 useEffect(()=>{
 let stop=false
 async function sync(){try{
 const res=await fetch(feed,{cache:'no-store',signal:AbortSignal.timeout(15000)})
 if(!res.ok)throw Error()
 const data=await res.json()
 if(!data.at(-1)?.lots?.length)throw Error()
 if(!stop){setHistory(data);connect(true)}
 }catch{if(!stop)connect(false)}}
 async function syncRetail(){
   try{
     const r=await fetch(feed.replace('observations.json','history/retail.json'),{cache:'no-store',signal:AbortSignal.timeout(15000)})
     if(r.ok){const data=await r.json();if(!stop&&data?.offers)setRetail(data)}
   }catch{}
 }
 function refresh(){sync();syncRetail()}
 refresh();const id=setInterval(refresh,60000);return()=>{stop=true;clearInterval(id)}
 },[])
 function download(){
 const csv=['Reference,Ask EUR,Shop EUR,Observed UTC,Auction,Shop observed UTC',...now.lots.map(l=>[/^[=+@-]/.test(l.sku)?"'"+l.sku:l.sku,l.price,now.shops[l.sku]??'',now.time,url(l),offers[l.sku]?.time??''].join(','))].join('\r\n')
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='FlipLens-'+now.time.slice(0,10)+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 const calcOrigin=useRef(null)
 useEffect(()=>{
   function restore(event){
     const origin=calcOrigin.current
     if(!origin)return
     if(event.state?.flipCalc===origin.id){
       setView('calc');pick(origin.lot)
     }else{
       setView('detail');pick(origin.lot)
     }
     requestAnimationFrame(()=>box.current?.scrollIntoView({block:'center'}))
   }
   window.addEventListener('popstate',restore)
   return()=>window.removeEventListener('popstate',restore)
 },[])
 function go(page='main',target=null,scroll=false){
 toggle(false)
 if(page==='report'){window.open(report,'_blank','noopener');return}
 calcOrigin.current=null
 if(page==='calc'&&target?.auction){
   const id=target.auction+'-'+Date.now()
   try{
     window.history.pushState({flipCalc:id},'')
     calcOrigin.current={id,lot:target}
   }catch{}
 }
 choose('All');setView(page);pick(target);select(0);query('')
 requestAnimationFrame(()=>{if(scroll||page==='detail')box.current.scrollIntoView({block:'center'});if(matchMedia('(pointer:fine)').matches)input.current?.focus({preventScroll:true});if(list.current)list.current.scrollTop=0})
 }
 function back(){
   if(view==='calc'&&chosen?.auction){
     if(calcOrigin.current&&window.history.state?.flipCalc===calcOrigin.current.id){
       window.history.back()
     }else go('detail',chosen)
     return
   }
   go(view==='snapshot'?'history':view==='detail'?'scan':view==='main'?'scan':'main')}
 const isSaved=l=>saved.some(s=>s.auction===l.auction)
 function star(l){const {bid,margin,approx,...observed}=l;const next=isSaved(l)?saved.filter(s=>s.auction!==l.auction):[...saved,{...observed,time:l.time||now.time}];save(next);try{localStorage.fliplens=JSON.stringify(next)}catch{}}
 const term=q.trim().toLowerCase()
 const source=ranked.filter(l=>!brand||view!=='scan'||brand==='@az'||l.brand===brand).filter(l=>view==='saved'?l.pinned:view==='compare'?now.shops[l.sku]:view!=='scan'||filter==='All'||(filter==='Tracked'?l.tracked:filter==='Saved'?l.pinned:filter==='Finished'?l.order===2: l.order===3))
 if(brand==='@az'&&view==='scan')source.sort((a,b)=>(a.brand||'zzzzz').localeCompare(b.brand||'zzzzz')||a.order-b.order)
 useEffect(()=>{
   if(checking||document.hidden||clock<pause.current||(!connected&&!latest))return
   const detail=view==='detail'
   const canCheck=l=>l&&l.status!=='Ended'&&/^[a-f0-9-]{36}$/.test(l.auction)&&clock>=(nextCheck.current.get(l.auction)||0)
   const target=detail?lot:(view==='scan'&&filter==='Unknown'||view==='saved'||filter==='Saved')?
     source.find(l=>l.order===3&&matches(l,term)&&canCheck(l)):null
   if(!canCheck(target))return
   const id=target.auction
   nextCheck.current.set(id,clock+60000)
   mark(id)
   async function verify(){
     try{
       const r=await fetch(url(target),{credentials:'omit',cache:'no-store',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(12000)})
       if(!r.ok){
         if(r.status===429||r.status===403)pause.current=Date.now()+120000
         return
       }
       const result=readStatus(await r.text(),target,Date.now())
       if(!result)return
       if(result.state==='ended'){
         const {auction,sku,price,rrp,time}=target
         result.last={auction,sku,price,rrp,time}
       }
       nextCheck.current.set(id,Date.now()+20000)
       checked(old=>{
         const updated={...old,[id]:result}
         if(result.state==='ended'){
           const closed=Object.entries(updated).filter(([,v])=>v.state==='ended').slice(-400)
           try{sessionStorage.flEnded=JSON.stringify(Object.fromEntries(closed))}catch{}
         }
         return updated
       })
     }catch{}finally{
       pause.current=Math.max(pause.current,Date.now()+2200)
       mark(null)
     }
   }
   verify()
 })
 const rows=view==='history'?(scans.length?scans:history).slice().reverse().map(h=>[date(h.time),History,'#37ccab',h.lots.length+' quotes',()=>window.open(repo+'/tree/main/history','_blank','noopener'),h.lots.map(l=>titleOf({...models[l.sku],sku:l.sku})+' '+l.sku).join(' '),h]):
 [...(view==='main'?commands.map(([n,I,c,b,p])=>[n,I,c,b,()=>go(p)]):[]),
 ...((view!=='main'||term)?source.map(l=>[l.sku,Watch,'#ff6363',(l.approx!=null?'≈'+money(l.approx):money(l.price))+(view==='compare'?' / '+money(now.shops[l.sku]):''),()=>go('detail',l),l]):[])]
 .filter(r=>r[1]===Watch?matches(r[5],term):r[0].toLowerCase().includes(term))
 const filtered=view==='history'?rows.filter(r=>r[0].toLowerCase().includes(term)||r[5].toLowerCase().includes(term)):rows
 const title=commands.find(c=>c[4]===view)?.[0]
 const inList=!['detail','calc'].includes(view)
 function run(row){if(row?.[6]){go('snapshot',row[6])}else row?.[4]()}
 useEffect(()=>{
 function handle(e){
 if(viewer||alerts.open||document.querySelector('.charts[open]'))return
 if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();go('main',null,true);return}
 if(e.key==='Escape'){toggle(false);if(view==='main'&&!q)input.current?.blur();else back();return}
 if(document.activeElement!==input.current||!filtered.length)return
 if(e.key==='Enter'){e.preventDefault();run(filtered[active])}
 if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();const n=(active+(e.key==='ArrowDown'?1:-1)+filtered.length)%filtered.length;select(n);list.current.children[n]?.scrollIntoView({block:'nearest'})}
 }
 window.addEventListener('keydown',handle);return()=>window.removeEventListener('keydown',handle)
 })
 const links=<><a href="#features" onClick={()=>toggle(false)}>Features</a><button onClick={()=>go('scan',null,true)}>Auctions</button><button onClick={()=>go('saved',null,true)}>Watchlist</button><a href={report} target="_blank" rel="noreferrer">Reports</a><a href={repo} target="_blank" rel="noreferrer">GitHub</a></>
 return <div id="top">
 <div className="scene" aria-hidden="true"><div className="glow"/><div className="rays"/><div className="strands"/><div className="mist"/></div>
 <header className="glass flex items-center justify-between"><Logo/><nav className="hidden md:flex gap-7">{links}</nav><div className="flex gap-3 items-center"><button className="white small" disabled={!now.time} onClick={download}>Download <Download size={14}/></button><button className="md:hidden" aria-label="Menu" aria-expanded={menu} onClick={()=>toggle(!menu)}>{menu?<X/>:<Menu/>}</button></div>{menu&&<nav className="mobile glass md:hidden">{links}</nav>}</header>
 <main>
 <Alerts alerts={alerts} models={models} openLot={l=>go('detail',l,true)}/>
 {viewer&&<Viewer src={viewer} close={()=>show(null)}/>}
 <section className="hero text-center">
 <h1>Your edge at auction<span>.</span></h1>
 <p>Follow estimated prices by the second and check past bids.<br className="hidden sm:block"/> Tap the bookmark to keep it at the top while tracked.</p>
 <div className="flex justify-center gap-3 flex-wrap items-center"><button onClick={()=>go('scan',null,true)} className="white primary"><Radar size={18}/>Browse auctions</button><button className="secondary glass" onClick={()=>show('https://sweetspot.auction/de/categories/watches')}><span className="signal"/>Live view</button></div>
 </section>
 <div className={'frame '+(view==='detail'&&lot.photos?.length?'expanded':'')} ref={box} id="palette"><section className="glass palette">
 {['scan','history','snapshot'].includes(view)&&<div className="modes">
 <button aria-pressed={view==='scan'} onClick={()=>go('scan')}>Auctions</button>
 <button aria-pressed={view!=='scan'} onClick={()=>go('history')}>History</button>
 <button className="alertbtn" onClick={()=>alerts.show(true)}><Bell size={14}/> Alerts{alerts.rules.length?' '+alerts.rules.length:''}</button><a href={repo+'/tree/main/history'} target="_blank" rel="noreferrer">Archive <ArrowUpRight size={13}/></a></div>}
 <div className="search flex gap-3 items-center">
 {view!=='main'&&view!=='scan'?<button onClick={back} aria-label="Back"><ChevronLeft/></button>:<Search size={22}/>}
 {inList&&view!=='snapshot'?<input aria-label="Search watches and commands" ref={input} placeholder={view==='scan'?'Find watches...':view==='main'?'Search watches and commands...':title+'...'} value={q} onChange={e=>{query(e.target.value);select(0);list.current.scrollTop=0}}/>:<strong className="flex-1">{view==='snapshot'?date(lot.time):title||lot.sku}</strong>}
 {view==='scan'&&<label className="brandfilter"><SlidersHorizontal size={15}/><span>{brand==='@az'?'A–Z':brand||'Brand'}</span><select aria-label="Filter by brand" value={brand} onChange={e=>{byBrand(e.target.value);select(0);list.current.scrollTop=0}}><option value="">All brands</option><option value="@az">Brand A–Z</option>{[...new Set([...brands,brand].filter(x=>x&&x!=='@az'))].sort().map(b=><option key={b}>{b}</option>)}</select></label>}
 <button onClick={()=>go(view==='main'?'scan':'main')} className="text-xs">{view==='main'?'Auctions':'Tools'}</button></div>
 {!inList?view==='calc'?<Calc lot={lot}/>:<div className={'product '+(lot.photos?.length?'hasphoto':'')}><Gallery key={lot.auction} lot={lot}/><div className="details"><h2>{titleOf(lot)}</h2><small>{lot.sku}</small><div className="flex flex-wrap justify-center gap-2">{Object.hasOwn(models,lot.sku)&&<Follow id={'m:'+lot.sku} alerts={alerts}>This model</Follow>}{lot.brand&&<Follow id={'b:'+lot.brand} alerts={alerts}>{lot.brand}</Follow>}</div>{lot.approx!=null&&<strong className="ticker">≈{money(lot.approx)} now</strong>}<p>Last observed ask {money(lot.price)} · Shop {now.shops[lot.sku]?money(now.shops[lot.sku])+' ('+date(offers[lot.sku].time)+')':'unavailable'}</p><small>Price seen {date(lot.time||now.time)}</small><strong className={'status s'+lot.order}>{checking===lot.auction&&lot.order===3?'Checking…':lot.status} {countdown(lot)}</strong><small>{lot.tracked?'Estimated time left. This auction can close early.':lot.status==='Time up'?'Scheduled end passed. Sale not confirmed.':lot.status==='Ended'?(lot.endedAt?'Ended '+date(lot.endedAt)+'. Sale not confirmed.':'Sweetspot reported a close.'):(checking===lot.auction?'Checking the auction page…':'Status unavailable. Open Live view to verify.')}</small>
 <Patterns lot={lot} data={patterns} clock={clock}/>
 <div className="scenario">{lot.bid?<><b className={lot.margin>0?'plus':'minus'}>{lot.margin>0?'Potential surplus':'At or below break-even'} · {money(lot.margin)}</b>
 <small>Based on {lot.approx!=null?'estimated':'last observed'} ask · Break-even buy {money(lot.bid.limit)}</small>
 <small><a target="_blank" rel="noreferrer" href={repo+'/blob/main/history/RESULTS.md'}>{lot.bid.n} Catawiki final bids ↗</a> · Median {money(lot.bid.median)}</small>
 <small>{money(lot.bid.low)} – {money(lot.bid.high)} · {lot.bid.n<5?'Small sample':'Historical bids'}</small>
 <small>Condition recorded for {lot.bid.condition}/{lot.bid.n} · Accessories for {lot.bid.kit}/{lot.bid.n}</small>
 <small>At the lowest bid, break-even buy {money(lot.bid.low*0.86-18)}</small>
 <small>Assumes 14% fees + €18 costs, before tax and labour. Condition varies.</small></>:<small>No bid estimate available · Need 3 distinct, recently reviewed final bids for this reference.</small>}</div>
 <div className="flex flex-wrap gap-3 justify-center mt-3"><button className="white small" onClick={()=>show(url(lot))}><span className="signal"/>Live view</button><a className="glass small" href={url(lot)} target="_blank" rel="noreferrer">Sweetspot <ArrowUpRight size={14}/></a><button className="glass small" onClick={()=>star(lot)}>{isSaved(lot)?<Check size={16}/>:<Bookmark size={16}/>}{isSaved(lot)?'Remove':'Save'}</button><button className="glass small" onClick={()=>go('calc',lot)}>Calculate</button></div></div></div>:
 <><div className="caption">{view==='scan'?<div className="filters">{['All','Tracked','Saved','Finished','Unknown'].map(k=><button key={k} aria-pressed={filter===k} onClick={()=>{choose(k);query('');select(0);list.current.scrollTop=0}}>{k}{k==='Tracked'?' '+tracked:''}</button>)}</div>:view==='main'?(q?'Results':'Suggested commands'):view==='compare'?'Reference · Ask / shop':view==='snapshot'?'Historical prices · links open Sweetspot today':view==='history'?(scans.length?'Last 15 scans · Vienna time':'GitHub snapshots · Vienna time'):title}</div>
 <div ref={list} className="rows">{view==='snapshot'?lot.lots.map(l=><a className="row" key={l.auction} href={url(l)} target="_blank" rel="noreferrer"><span className="truncate">{titleOf({...models[l.sku],sku:l.sku})}<small className="block text-gray-400">{l.sku}</small></span><span className="ml-auto">{money(l.price)}</span></a>):filtered.length?filtered.map((r,i)=>r[1]===Watch?<div key={r[5].auction} className={'row watchrow '+(active===i?'active':'')} onMouseMove={()=>select(i)}>
 <button aria-pressed={r[5].pinned} className="pin" aria-label={(r[5].pinned?'Unsave ':'Save ')+r[0]} onClick={()=>star(r[5])}><Bookmark size={18} fill={r[5].pinned?'currentColor':'none'}/></button>
 <button onClick={r[4]} className="lot"><span className="truncate" title={titleOf(r[5])}><span className="watchname">{titleOf(r[5])}</span><small>{r[5].brand?r[0]:''}<span className={r[5].brand?'timehint':''}>{r[5].brand?' · ':''}{r[5].pinned?'Saved · ':''}Seen {new Date(r[5].time).toLocaleTimeString('en-GB',{timeZone:'Europe/Vienna'})}</span></small></span><span className={'status s'+r[5].order}>{checking===r[5].auction&&r[5].order===3?'Checking…':r[5].status} {countdown(r[5])}</span><span className="amt">{r[3]}{r[5].bid&&r[5].tracked&&view!=='compare'&&<small className={r[5].margin>0?'plus':'minus'}>{r[5].margin>0?'+':''}{money(r[5].margin)} est.</small>}</span></button></div>:<button key={i} className={'row '+(active===i?'active':'')} onMouseMove={()=>select(i)} onClick={()=>run(r)}><Tile icon={r[1]} color={r[2]}/><span className="truncate">{r[0]}</span><span className="badge ml-auto">{r[3]}</span>{active===i&&<CornerDownLeft className="enter" size={15}/>}</button>):<p className="text-center p-8 text-gray-400">{(view==='saved'||filter==='Saved')&&!q?'Tap a bookmark in Auctions to save a watch.':view==='scan'&&filter==='Unknown'&&!q?'No uncertain lots in this view. Check Tracked or Finished.':'No matches in this view.'}</p>}</div></>}
 <div className="bar flex items-center"><span className={'dot '+(fresh?'fresh':'')}/><span title={latest||now.time?date(latest?.time||now.time):undefined}>{view==='snapshot'?'Historical prices':latest?(direct.includes(latest)?'Check ':'Scan ')+(age<120?age+'s':Math.floor(age/60)+'m')+' ago':loading?'Checking…':'Minute feed offline'}</span><div className="flex items-center gap-2 ml-auto">{inList&&view!=='snapshot'&&<button className="open" onClick={()=>run(filtered[active])}>Open <kbd><CornerDownLeft size={13}/></kbd></button>}<button onClick={()=>go("main",null,true)}>Actions <kbd><Command size={12}/></kbd><kbd>K</kbd></button></div></div>
 </section></div>
 <p className="guide">{view==='scan'&&filter==='Unknown'?'Checking uncertain lots individually. Confirmed results move to Tracked or Finished.':view==='scan'||view==='saved'?'≈ updates every second between first-page checks. Plain prices are last observations.':'Prices are observations. Confirm availability on Sweetspot.'}<br/>Tracked lots can close early. Confirm in Live view. Times in Vienna.</p>
 <section id="features"><h2>From asking price to resale.</h2><p>Research each watch before you bid.</p>
 <div className="bento grid md:grid-cols-5 gap-4">{[0,3,2,1].map((id,i)=>{const [name,I,c,,page]=commands[id];return <button key={id} onClick={()=>go(page,null,true)} className={'card glass '+([0,3].includes(i)?'md:col-span-3':'md:col-span-2')}><Tile icon={I} color={c}/><ArrowRight className="absolute right-7 top-8" size={18}/><h3>{name}</h3><p>{['Search by reference across the latest Sweetspot snapshot.','Save lots on this device for a closer look.','Adjust the sale price, fees and other costs.','Check matched shop offers alongside auction asks.'][i]}</p>
 <div className="illustration">{i===0?<><div className="radar"/><b>{now.lots.length} watches</b></>:i===1?<><Bookmark size={32} color={c}/>{saved.length} saved</>:i===2?<><SlidersHorizontal size={27} color={c}/> Fees · 14% <span>€18 costs</span></>:<div className="w-full">{now.lots.filter(l=>now.shops[l.sku]).slice(0,3).map(l=><div key={l.auction} className="flex justify-between py-1"><span>{l.sku}</span>{money(l.price)} / {money(now.shops[l.sku])}</div>)}</div>}</div></button>})}</div>
 <footer className="flex justify-between items-center flex-wrap gap-4"><Logo/><span>{now.time?(connected?"GitHub":"Offline")+" snapshot · "+date(now.time):"No GitHub snapshot loaded"}</span><a href={report}>Market report ↗</a></footer>
 </section></main></div>
}
createRoot(document.getElementById('root')).render(<App/>)
