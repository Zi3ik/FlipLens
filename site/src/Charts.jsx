import React,{useEffect,useRef,useState} from 'react'
import {ChartNoAxesCombined,ChartColumn,ChartScatter,X,ChevronRight} from 'lucide-react'

const time=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Vienna',hour:'2-digit',minute:'2-digit'})
const date=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Vienna',day:'2-digit',month:'short'})
const eur=new Intl.NumberFormat('en-IE',{style:'currency',currency:'EUR'})
const tabs=[['Hourly average',ChartNoAxesCombined],['Auction lows',ChartScatter],['Activity',ChartColumn]]
const mean=a=>a.reduce((s,n)=>s+n,0)/a.length
const label=n=>eur.format(n/100)

function points(series,tab,days=1){
 const bins=days===1?24:days
 const buckets=Array.from({length:bins},(_,i)=>({x:i+.5,values:[]}))
 const lows=[]
 for(const [age,cents] of series){
   const x=Math.min(bins,Math.max(0,bins-age/(days===1?3600:86400)))
   if(cents!=null)lows.push({x,y:cents,n:1})
   if(cents!=null||tab===2)buckets[Math.min(bins-1,Math.floor(x))].values.push(cents)
 }
 if(tab===1)return lows
 return buckets.map(({x,values})=>({x,n:values.length,y:tab===2?values.length:mean(values)})).filter(p=>p.n)
}
function segments(data){
 const groups=[]
 for(const p of data){
   if(!groups.length||p.x-groups.at(-1).at(-1).x>1.01)groups.push([])
   groups.at(-1).push(p)
 }
 return groups
}
function Plot({series,tab,stamp,days}){
 const bins=days===1?24:days
 const ref=useRef(),[width,resize]=useState(530),[choice,select]=useState(null)
 useEffect(()=>{
   const obs=new ResizeObserver(([e])=>resize(e.contentRect.width))
   obs.observe(ref.current)
   return()=>obs.disconnect()
 },[])
 const data=points(series,tab,days),counts=tab===2
 const money=n=>counts?String(n):label(n)
 const ys=data.map(p=>p.y)
 const hi=Math.max(...ys,1),lo=Math.min(...ys,hi)
 const span=Math.max(hi-lo,hi*.04,4)
 const high=counts?Math.ceil(hi/4)*4:hi+span*.12
 const low=counts?0:Math.max(0,lo-span*.12)
 const left=counts?26:high>=100000?65:52,right=width-10,top=13,bottom=191
 const X=x=>left+(right-left)*x/bins,Y=y=>bottom-(bottom-top)*(y-low)/(high-low)
 const path=g=>g.map((p,i)=>(i?'L':'M')+X(p.x)+' '+Y(p.y)).join(' ')
 const at=x=>stamp-(bins-x)*days*86400000/bins
 const fmt=x=>(days===1?time:date).format(at(x))
 const ticks=right-left<230?[0,Math.floor(bins/2),bins]:days===7?[0,2,4,7]:days===30?[0,10,20,30]:[0,6,12,18,24]
 const index=choice==null?data.length-1:Math.min(choice,data.length-1)
 const focus=data[index]
 function move(e){
   const rect=e.currentTarget.getBoundingClientRect()
   const x=e.clientX-rect.left,y=e.clientY-rect.top
   const distance=p=>Math.hypot(X(p.x)-x,tab===1?Y(p.y)-y:0)
   const near=data.reduce((best,p,i)=>distance(p)<distance(data[best])?i:best,0)
   select(near)
 }
 return <div ref={ref} className="plot">
 {!focus?<p className="noData">No completed price observations yet. Check Activity for recent sightings.</p>:<>
 <div className="reading" aria-live="polite">
 <strong>{money(focus.y)}{counts?(focus.n===1?' auction':' auctions'):''}</strong>
 <span>{tab===1?fmt(focus.x)+(days>1?' '+time.format(at(focus.x)):''):fmt(focus.x-.5)+' – '+fmt(focus.x+.5)}{tab===0?' · '+focus.n+(focus.n===1?' low':' lows'):''}</span>
 </div>
 <svg width="100%" height="226" role="slider" aria-label={(days>1&&tab===0?'Daily average':tabs[tab][0])+' by time, Vienna'} tabIndex={0} aria-valuemin={1} aria-valuemax={data.length} aria-valuenow={index+1} aria-valuetext={fmt(focus.x)+' '+money(focus.y)} onPointerDown={move} onPointerMove={move}
 onKeyDown={e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();select(Math.max(0,Math.min(data.length-1,index+(e.key==='ArrowLeft'?-1:1))))}}}>
 <defs><linearGradient id="tint" x1="0%" y1="0%" x2="0%" y2="100%"><stop stopColor="currentColor" stopOpacity=".32"/><stop offset="1" stopColor="currentColor" stopOpacity=".015"/></linearGradient></defs>
 {[0,1,2,3,4].map(i=>{
   const v=low+(high-low)*i/4
   return <g key={i}><line x1={left} x2={right} y1={Y(v)} y2={Y(v)} stroke="#ffffff17" strokeDasharray="3 4"/>
   <text x={left-8} y={Y(v)+4} textAnchor="end">{counts?v:'€'+(v/100).toFixed(span<400?2:0)}</text></g>
 })}
 {ticks.map(x=><text key={x} x={X(x)} y="215" textAnchor={x===0?'start':x===bins?'end':'middle'}>{fmt(x)}</text>)}
 {tab===0&&segments(data).map(g=><g key={g[0].x}>
 <path d={path(g)+' L'+X(g.at(-1).x)+' '+bottom+' L'+X(g[0].x)+' '+bottom+' Z'} fill="url(#tint)"/>
 <path d={path(g)} stroke="currentColor" strokeLinejoin="round" strokeWidth="2.4" fill="none"/></g>)}
 {data.map((p,i)=>counts?<rect key={i} x={X(p.x)-(right-left)*.375/bins} y={Y(p.y)} width={(right-left)*.75/bins} height={bottom-Y(p.y)} rx="3" fill="currentColor" opacity={index===i?1:.55}/>:<circle key={i} cx={X(p.x)} cy={Y(p.y)} r={tab===1?3.7:2.6} fill="currentColor" opacity={tab===1?.8:1}/>)}
 <line x1={X(focus.x)} x2={X(focus.x)} y1={top} y2={bottom} stroke="currentColor" strokeDasharray="3 4" opacity=".58"/>
 <circle cx={X(focus.x)} cy={Y(focus.y)} r="10" fill="currentColor" opacity=".2"/>
 <circle cx={X(focus.x)} cy={Y(focus.y)} r="4.3" stroke="#fff" strokeWidth="1.6" fill="currentColor"/>
 </svg>
 <p>{['Mean of observed auction lows, grouped by first sighting.','One dot per auction at its first sighting, showing its lowest recorded ask.','Distinct auctions first seen per interval, including ongoing lots.'][tab]} Gaps mean no matching observations.</p>
 </>}
 </div>
}

export default function Charts({lot,summary:s,stamp,report,base}){
 const dialog=useRef(),[open,show]=useState(false),[tab,choose]=useState(0)
 const series=s.series
 const [snap,freeze]=useState(null)
 const [days,range]=useState(1),[older,setOlder]=useState(null),[failed,fail]=useState(false)
 const tag=snap?.report.archive
 const need=open&&days>1&&!!tag&&older===null
 useEffect(()=>{
   if(!need)return
   const controller=new AbortController()
   const timeout=setTimeout(()=>controller.abort(),15000)
   let active=true
   const shard=Array.from(lot.sku).reduce((sum,c)=>sum+c.codePointAt(0),0)%16
   fetch(base+tag+'-'+shard+'.json',{signal:controller.signal,credentials:'omit'})
    .then(r=>{if(!r.ok)throw Error();return r.json()})
    .then(rows=>{if(active)setOlder(rows[lot.sku]||[])})
    .catch(()=>{if(active)fail(true)})
   return()=>{active=false;clearTimeout(timeout);controller.abort()}
 },[need,tag,base,lot.sku])
 const current=snap?.summary||s
 const end=Date.parse(snap?.stamp||stamp)
 let data=current
 if(days>1&&snap){
   const offset=Math.floor(end/1000)-Date.parse(tag+'T00:00:00Z')/1000
   const history=(older||[]).map(([age,v])=>[age+offset,v])
   const last=snap.report.replace?.includes(lot.sku)?[]:current.series
   const combined=[...history,...(snap.report.extra?.[lot.sku]||[]),...last]
      .filter(([age])=>age<=days*86400).sort((a,b)=>b[0]-a[0])
   const prices=combined.map(p=>p[1]).filter(v=>v!=null)
   data={series:combined,count:combined.length,n:prices.length,
         mean:prices.length?mean(prices)/100:null,low:prices.length?Math.min(...prices)/100:null}
 }
 const dots=points(series,0),values=dots.map(p=>p.y)
 const min=Math.min(...values),max=Math.max(...values)
 function launch(){
   freeze({summary:s,stamp,report,base});choose(s.n?0:2);show(true);dialog.current.showModal()
 }
 return <>
 <button className="chartLink" onClick={launch}><ChartNoAxesCombined size={16}/>View charts
 <svg width="84" height="23" aria-hidden="true">{segments(dots).map(g=><polyline key={g[0].x} points={g.map(p=>[p.x*3.5,max===min?11:20-17*(p.y-min)/(max-min)].join(',')).join(' ')} stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.6" fill="none"/>)}{dots.map(p=><circle key={p.x} cx={p.x*3.5} cy={max===min?11:20-17*(p.y-min)/(max-min)} r="1.1" fill="currentColor"/>)}</svg><ChevronRight size={15}/></button>
 <dialog className="charts" ref={dialog} aria-label="Auction charts" onClose={()=>show(false)} onClick={e=>{if(e.target===dialog.current)dialog.current.close()}}>
 {open&&<div className="chartBody" style={{'--ink':['#ff827b','#b8a2ff','#64dcc0'][tab]}}>
 <div className="chartHead"><div><span>{lot.sku} · {days===1?"24 HOURS":days+" DAYS"}</span><h2>{[lot.brand,lot.name].filter(Boolean).join(' · ')||lot.sku}</h2></div><button aria-label="Close charts" onClick={()=>dialog.current.close()}><X size={18}/></button></div>
 <div className="periods" aria-label="Chart range">{[1,7,30].map(d=><button key={d} aria-pressed={days===d} onClick={()=>{fail(false);range(d)}}>{d===1?'24 hours':d+' days'}</button>)}</div>
 {need||days>1&&!snap.report.extra?<p className="periodWait" role="status">{failed||!snap.report.extra?'History unavailable. Return to 24 hours and try again later.':'Loading history…'}</p>:<>
 <div className="chartStats">{[['Average low',data.mean],['Lowest',data.low],['Auctions',data.count]].map(([k,v],i)=><div key={k}>{k}<strong>{v==null?'—':i===2?v:eur.format(v)}</strong></div>)}</div>
 <div className="chartTabs">{tabs.map(([name,Icon],i)=><button key={i} onClick={()=>choose(i)} aria-pressed={i===tab}><Icon size={15}/>{i===0&&days>1?'Daily average':name}</button>)}</div>
 <Plot key={days+'-'+tab} days={days} series={data.series} stamp={end} tab={tab}/>
 <div className="chartFoot">{data.n} observed lows · {data.count-data.n} pending · Asking prices only<br/>{days>1&&<>{points(data.series,2,days).length} of {days} daily intervals with sightings<br/></>}Vienna time · Through {new Date(end).toLocaleString('en-GB',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:'Europe/Vienna'})}</div>
 </>}
 </div>}
 </dialog>
 </>
}
