import React,{useEffect,useRef,useState} from 'react'
import {Bot,RefreshCw,X,ArrowUpRight,ChevronDown} from 'lucide-react'
import {titleOf} from './watches.jsx'

const eur=new Intl.NumberFormat('en-IE',{style:'currency',currency:'EUR'})
const cash=x=>x==null?'—':eur.format(x/100)
const pct=x=>x==null?'—':Math.round(100*x)+'%'
const stamp=x=>new Date(x*1000).toLocaleString('en-GB',{timeZone:'Europe/Vienna',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})
const groupName=k=>k.split('-').map(x=>({low:'Bottom 25%',middle:'25–50%',high:'Top half',rare:'5–19 lows',frequent:'20+ lows'})[x]).join(' · ')
function Stats({items}){
 return <div className="botStats">{items.map(([name,value])=><div key={name}>{name}<strong>{value}</strong></div>)}</div>
}
function Trade({item:r,model,portfolio}){
 const closed=r.reviewed!=null
 const label=closed?(r.mark==null?'Unpriced':'Repriced'):portfolio?'Open':r.action
 const profit=closed?r.net:r.estimate
 return <details className="trade">
 <summary><div><b>{titleOf({...model,sku:r.sku})}</b><small>{model?.brand?r.sku+' · ':''}{stamp(r.t)}</small></div>
 <span data-state={label}>{label}</span><ChevronDown size={15}/></summary>
 <p>{portfolio?'Virtual entry':'Ask'} {cash(r.ask)} · {closed?'Revised':'Est.'} profit <b className={profit==null?'':profit>0?'plus':'minus'}>{cash(profit)}</b></p>
 <div className="why">
 <strong>{r.reason}</strong>
 <p>Retail {cash(r.retail)}{r.bid!=null?' · Median bid '+cash(r.bid):''} · Target {cash(r.sale)}</p>
 <p>{r.n} prior lows · Median {cash(r.typical)}</p>
 {r.group&&<p>{groupName(r.group)} · {r.samples} prior tests<br/>{r.samples?'Chance of seeing 5% cheaper within 1h · '+pct(r.prob)+(r.samples<10?' (early estimate)':''):'Collecting examples · No group results yet'}{r.trial&&<><br/>Forecast logged · Review from {stamp(r.t+3600)}</>}</p>}
 {closed&&<p>{stamp(r.reviewed)} · New target {cash(r.mark)} · Original estimate {cash(r.estimate)}</p>}
 {portfolio&&!closed&&<p>First eligible recheck · {stamp(r.t+86400)}</p>}
 <a href={'https://sweetspot.auction/de/auctions/'+r.id} target="_blank" rel="noreferrer">Original auction <ArrowUpRight size={13}/></a>
 </div>
 </details>
}
function Learning({d}){
 const score=x=>d.scored?(x/d.scored).toFixed(3):'—'
 return <>
 <Stats items={[['Scored',d.scored],['Pending',d.pending],['Gaps skipped',d.skipped]]}/>
 <section><h3>Will a cheaper lot appear?</h3>
 <p>One forecast per model per hour. A hit means a different auction for that model was seen at least 5% cheaper in the next hour. At least 8 of 12 five-minute intervals must have scans.</p>
 {Object.entries(d.buckets).sort().map(([k,[hits,n]])=><div className="botRate" key={k}><div>{groupName(k)}<span>{hits}/{n} · {pct(hits/n)}</span></div><i style={{width:pct(hits/n)}}/></div>)}
 {!d.scored&&<p className="botEmpty">No scored forecasts yet. The first review needs an hour of observations.</p>}
 <p>Groups use the current ask’s rank among prior lows and the number of lows seen in 24 hours. Each group starts with four observations’ worth of weight from the overall rate.</p></section>
 <section><h3>Forecast error</h3>
 <p>{d.cheaper} of {d.scored} reviewed forecasts saw a cheaper lot.</p>
 <Stats items={[['Bot',score(d.squared)],['Overall rate',score(d.baseline)]]}/>
 <p>Mean squared probability error (Brier score). Lower is better. Both predictions are recorded before the next hour. This tests price timing, not resale demand.</p></section>
 </>
}
export default function PaperBot({models,close,feed,repo}){
 const dialog=useRef()
 const [tab,choose]=useState(0),[d,update]=useState(null),[err,fail]=useState(false),[busy,loading]=useState(true),[attempt,retry]=useState(0)
 const [reviewed,review]=useState(false)
 useEffect(()=>{const el=dialog.current;el.showModal();return()=>el.close()},[])
 useEffect(()=>{
   let active=true
   async function load(){
     loading(true)
     try{
       const r=await fetch(feed.replace('observations.json','history/paper.json'),{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(20000)})
       if(!r.ok)throw Error()
       const data=await r.json()
       if(!Array.isArray(data.picks)||!data.last)throw Error()
       if(active){update(data);fail(false)}
     }catch{if(active)fail(true)}finally{if(active)loading(false)}
   }
   load();const timer=setInterval(load,300000)
   return()=>{active=false;clearInterval(timer)}
 },[feed,attempt])
 const list=d?(tab===0?d.picks:reviewed?d.settled:d.positions):[]
 return <dialog ref={dialog} className="paper" aria-label="Paper Bot" onCancel={close} onClick={e=>{if(e.target===dialog.current)close()}}>
 <div className="paperBody">
 <div className="botHead"><Bot size={24}/><h2>Paper Bot</h2><span>Simulation</span>
 <button aria-label="Refresh bot" disabled={busy} onClick={()=>retry(x=>x+1)}><RefreshCw size={16}/></button><button aria-label="Close bot" onClick={close}><X size={19}/></button></div>
 <p role="status">{err?'Refresh failed. ':''}{d?(Date.now()/1000-d.last>1200?'Delayed · ':'Last scan · ')+stamp(d.last)+' Vienna':busy?'Loading simulation…':'Report unavailable. Try refresh.'}</p>
 <div className="botTabs">{['Decisions','Portfolio','Learning'].map((name,i)=><button key={i} aria-pressed={tab===i} onClick={()=>choose(i)}>{name}</button>)}</div>
 {d&&<>
 {tab===0&&<><Stats items={[['Models seen',d.models],['With retail',d.picks.length],['Paper buys',d.picks.filter(x=>x.action==='Paper buy').length]]}/>
 <p>Latest scan · Lowest active ask per matched model. Open a row for the reasoning. Auctions can end between scans.</p></>}
 {tab===1&&<><Stats items={[['All buys',d.buys],['Repriced',d.marks],['Revised P/L',cash(d.marks?d.pnl:null)]]}/>
 <div className="botSwitch"><button aria-pressed={!reviewed} onClick={()=>review(false)}>Open · {d.positions.length}</button><button aria-pressed={reviewed} onClick={()=>review(true)}>Reviewed · {d.marks+d.unpriced}</button></div>
 <p>{reviewed?'Latest 60 reviews. Total P/L uses all repriced entries.':'One open position per model. No real money or inventory.'} Reprice using a new shop quote after 24h. Without one by day 7 the position is unpriced. No sales are assumed to have occurred.</p></>}
 {tab===2?<Learning d={d}/>:<div className="botList">{list.length?list.map(r=><Trade item={r} key={tab+r.id+'-'+r.t} model={models[r.sku]} portfolio={tab===1}/>):<p className="botEmpty">{tab===0?'No active retail matches in this scan.':reviewed?'No positions reviewed yet.':'No open positions yet.'}</p>}</div>}
 <details className="botRules"><summary>Simulation rules</summary>
 <p>Shared target of 80% of retail, capped at the median of eligible final bids when available. Retail quotes can be up to 7 days old. Personal calculator settings stay in your browser.</p>
 <p>Assume 14% fees and €18 costs before tax and labour. Require at least €15 and 10% estimated profit on cost, five prior lows and an ask at or below their median. Early trades must be in the bottom quarter. After 10 scored examples in a group, wait if the predicted chance of a lower price is at least 55%.</p>
 <p>Independent paper entries assume a fill at the observed ask, with no capital limit. Estimates may be negative after repricing. A shop price does not confirm resale value.</p></details>
 <div className="botFoot">Since {stamp(d.start)} · {d.decisions} decisions <a href={repo+'/tree/main/history/paper'} target="_blank" rel="noreferrer">Log ↗</a></div>
 </>}
 </div></dialog>
}
