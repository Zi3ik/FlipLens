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
 {r.forecast!=null&&<div className="botTrace">
 <strong>Learned forecast · v{r.version}</strong>
 <p>{pct(r.forecast)} chance of a 5% cheaper lot in 1h · {r.forecastN} examples</p>
 {r.forecastPath.map(x=><div key={x}>{x}</div>)}
 {r.mode&&<><p>{r.mode} · Learned {r.buy?'buy':'wait'} vs original {r.old?'buy':'pass'} · {signed(r.advantage)}</p>
 {r.rule.length?r.rule.map(x=><div key={x}>{x}</div>):<div>Same estimate across {r.leaf} entry examples</div>}</>}
 </div>}
 {r.group&&<p>Original · {groupName(r.group)} · {r.samples} prior tests<br/>{r.samples?'Chance of seeing 5% cheaper within 1h · '+pct(r.prob)+(r.samples<10?' (early estimate)':''):'Collecting examples · No group results yet'}{r.trial&&<><br/>Forecast logged · Review from {stamp(r.t+3600)}</>}</p>}
 {closed&&<p>{stamp(r.reviewed)} · New target {cash(r.mark)} · Original estimate {cash(r.estimate)}</p>}
 {portfolio&&!closed&&<p>First eligible recheck · {stamp(r.t+86400)}</p>}
 <a href={'https://sweetspot.auction/de/auctions/'+r.id} target="_blank" rel="noreferrer">Original auction <ArrowUpRight size={13}/></a>
 </div>
 </details>
}
function paths(node,features,path=[]){
 if(node.j==null)return [{path,...node}]
 return ['yes','no'].flatMap(k=>paths(node[k],features,[...path,features[node.j]+' '+(k==='yes'?'≤':'>')+' '+node.cut]))
}
const signed=v=>(v>0?'+':'')+v.toFixed(2)+' pp'
function LearnedRules({a}){
 const [entry,toggle]=useState(false)
 const m=entry?a.policy:a.model
 const c=a.comparison
 return <>
 <section className="lab">
 <div className="labHead"><h3>Learned rules</h3><span>{a.mode} · v{a.version}</span></div>
 <p>{a.mode==='Shadow'?'The challenger is testing decisions alongside the original strategy. Only the original controls paper buys.':'Learned rules control paper entries. The original strategy still runs for comparison.'}</p>
 <div className="botSwitch"><button aria-pressed={!entry} onClick={()=>toggle(false)}>Cheaper lot</button><button aria-pressed={entry} onClick={()=>toggle(true)}>Buy vs wait</button></div>
 {m?<><Stats items={[['Examples',m.trained],['Validation',m.validation],['Depth',m.depth]]}/>
 <p>{entry?'Estimated advantage of buying now, in percentage points of the current ask.':'Estimated chance of seeing a different auction at least 5% cheaper within an hour.'}</p>
 {paths(m.tree,a.features).map(({path,n,value},i)=><div className="ruleRow" key={i}>
 <div><b>{entry?(value>0?'Buy':'Wait')+' · '+signed(value):pct(value)+' cheaper-lot chance'}</b><small>{n} examples</small></div>
 {path.length?path.map(condition=><div key={condition}>{condition}</div>):<div>No split improved validation. One estimate applies across the sample.</div>}
 </div>)}
 <details><summary>How the rules were selected</summary>
 <p>Four tree depths compete on later observations, with an hour excluded before validation. Lower {entry?'missed advantage in percentage points':'forecast error'} wins. The selected depth is then refitted on all available training examples.</p>
 {m.losses.map((loss,i)=><div className="lossRow" key={i}><span>{i?'Depth '+i:'Constant'}</span><div><i style={{width:pct(loss/(Math.max(...m.losses)||1))}}/></div><b>{loss.toFixed(3)}{i===m.depth?' ✓':''}</b></div>)}
 </details></>:<p>Collecting enough examples for a time-ordered test.</p>}
 <p>Last fit · {stamp(a.lastFit)} Vienna. Refits hourly when new outcomes are available. Initial replay · {a.warm} forecasts, {a.warmTrades} entry examples.</p>
 </section>
 <section>
 <h3>Live strategy test</h3>
 <Stats items={[['Matched',c.n+'/30'],['Different',c.different+'/10'],['Hour groups',c.hours+'/3']]}/>
 <p>Average advantage vs original · {c.edge==null?'Awaiting results':signed(c.edge)}</p>
 <p>For positive estimates, compare entry now with taking the first later scan’s best different lot within one hour. If no profitable alternative appears, waiting scores zero. The resale target stays fixed. Each decision is scored separately, independent of inventory.</p>
 <p>Activation requires 30 comparisons, including 10 disagreements across 3 hours. The challenger must lead across the latest 150 tests or fewer and the latest 10 disagreements. Losing either lead restores the original.</p>
 {a.switches.map(([t,mode])=><p key={t}>{stamp(t)} · {mode}</p>)}
 {a.paired&&<p>Forecast error on {a.paired[0]} paired live tests · Tree {a.paired[1].toFixed(3)} · Original {a.paired[2].toFixed(3)}. Lower is better.</p>}
 </section>
 </>
}
function Learning({d}){
 const score=x=>d.scored?(x/d.scored).toFixed(3):'—'
 return <>
 {d.learning&&<LearnedRules a={d.learning}/>}
 <Stats items={[['Scored',d.scored],['Pending',d.pending],['Gaps skipped',d.skipped]]}/>
 <section><h3>Original forecast · Cheaper lot</h3>
 <p>One forecast per model per hour. A hit means a different auction for that model was seen at least 5% cheaper in the next hour. At least 8 of 12 five-minute intervals must have scans.</p>
 {Object.entries(d.buckets).sort().map(([k,[hits,n]])=><div className="botRate" key={k}><div>{groupName(k)}<span>{hits}/{n} · {pct(hits/n)}</span></div><i style={{width:pct(hits/n)}}/></div>)}
 {!d.scored&&<p className="botEmpty">No scored forecasts yet. The first review needs an hour of observations.</p>}
 <p>Groups use the current ask’s rank among prior lows and the number of lows seen in 24 hours. Each group starts with four observations’ worth of weight from the overall rate.</p></section>
 <section><h3>Original forecast error</h3>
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
 <div className="botTabs">{['Decisions','Portfolio','Learning'].map((name,i)=><button key={i} aria-pressed={tab===i} onClick={()=>{choose(i);dialog.current.scrollTop=0}}>{name}</button>)}</div>
 {d&&<>
 {tab===0&&<><Stats items={[['Models seen',d.models],['With retail',d.picks.length],['Paper buys',d.picks.filter(x=>x.action==='Paper buy').length]]}/>
 <p>Latest scan · Lowest active ask per matched model. Open a row for the reasoning. Auctions can end between scans.</p></>}
 {tab===1&&<><Stats items={[['All buys',d.buys],['Repriced',d.marks],['Revised P/L',cash(d.marks?d.pnl:null)]]}/>
 <div className="botSwitch"><button aria-pressed={!reviewed} onClick={()=>review(false)}>Open · {d.positions.length}</button><button aria-pressed={reviewed} onClick={()=>review(true)}>Reviewed · {d.marks+d.unpriced}</button></div>
 <p>{reviewed?'Latest 60 reviews. Total P/L uses all repriced entries.':'One open position per model. No real money or inventory.'} Reprice using a new shop quote after 24h. Without one by day 7 the position is unpriced. No sales are assumed to have occurred.</p></>}
 {tab===2?<Learning d={d}/>:<div className="botList">{list.length?list.map(r=><Trade item={r} key={tab+r.id+'-'+r.t} model={models[r.sku]} portfolio={tab===1}/>):<p className="botEmpty">{tab===0?'No active retail matches in this scan.':reviewed?'No positions reviewed yet.':'No open positions yet.'}</p>}</div>}
 <details className="botRules"><summary>Simulation rules</summary>
 <p>Shared target of 80% of retail, capped at the median of eligible final bids when available. Retail quotes can be up to 7 days old. Personal calculator settings stay in your browser.</p>
 <p>Assume 14% fees and €18 costs before tax and labour. Both strategies require five prior lows and a positive profit estimate. The original requires at least €15 and 10% estimated profit on cost and an ask at or below their median. Original early trades must be in the bottom quarter. After 10 scored examples in a group, wait if the predicted chance of a lower price is at least 55%.</p>
 <p>Independent paper entries assume a fill at the observed ask, with no capital limit. Estimates may be negative after repricing. A shop price does not confirm resale value.</p></details>
 <div className="botFoot">Since {stamp(d.start)} · {d.decisions} decisions <a href={repo+'/tree/main/history/paper'} target="_blank" rel="noreferrer">Log ↗</a></div>
 </>}
 </div></dialog>
}
