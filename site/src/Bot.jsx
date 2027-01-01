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
function BidLinks({rows=[]}){
 return <div className="bidLinks">{rows.map(x=><a href={x.url} key={x.url} target="_blank" rel="noopener noreferrer">{cash(Math.round(x.eur*100))} ↗<small>Checked {x.checked}</small></a>)}</div>
}
function Sales({d,models}){
 const [q,set]=useState('')
 const c=d.coverage
 if(!c)return <p>Waiting for the next evidence update.</p>
 const keys=Object.keys(d.evidence).filter(k=>(k+' '+titleOf({...models[k],sku:k})).toLowerCase().includes(q.toLowerCase().trim())).sort((a,b)=>d.evidence[b].length-d.evidence[a].length||a.localeCompare(b))
 return <>
 <Stats items={[['Final bids',c.bids],['Models',c.models],['3+ bids',c.usable]]}/>
 <p>Exact references on Catawiki lots marked sold. Each link shows the final bid and review date. Payment, sale date, condition and seller payout are not verified.</p>
 <input className="bidSearch" placeholder="Search brand or reference" aria-label="Search final bids" value={q} onChange={e=>set(e.target.value)}/>
 {!keys.length&&<p>No final bids on file for this search.</p>}
 {keys.map(k=>{
 const rows=d.evidence[k],n=rows.length,amounts=rows.map(e=>e.eur).sort((a,b)=>a-b)
 const median=(amounts[Math.floor(n/2)]+amounts[Math.floor((n-1)/2)])/2
 return <details key={k} className="trade">
 <summary><div><b>{titleOf({...models[k],sku:k})}</b><small>{models[k]?.brand?k+' · ':''}{n} {n===1?'bid':'bids'}</small></div><span>{n>=3?'Median '+cash(Math.round(100*median)):'Research only'}</span><ChevronDown size={15}/></summary>
 <BidLinks rows={rows}/>
 </details>
 })}
 </>
}
function Portfolio({d,models}){
 const [view,set]=useState(0)
 const w=d.wallet
 if(!w)return <p>Waiting for the budget report.</p>
 const lists=[d.positions.filter(r=>r.funded),d.settled.filter(r=>r.funded),[...d.positions,...d.settled].filter(r=>!r.funded)]
 return <>
 <div className="wallet">
 <p>Paper account · {cash(w.initial)} starting cash</p>
 <Stats items={[['Available',cash(w.cash)],['Reserved',cash(w.locked)],['Exit P/L',w.exits?cash(w.pnl):'—']]}/>
 <div className="cashBar"><i style={{width:pct(w.locked/Math.max(1,w.locked+w.cash))}}/></div>
 <p>{w.buys} entries · {w.exits} simulated exits · {cash(w.limit)} max per model</p>
 </div>
 <div className="botSwitch">{['Open','Exits','Legacy'].map((name,i)=><button key={i} aria-pressed={i===view} onClick={()=>set(i)}>{name} · {lists[i].length}</button>)}</div>
 <p>{view===2?'Earlier unlimited simulations. These do not affect the account.':view===1?'Exits are simulated with a fresh retail quote and eligible bids after 24 hours, with a 10% haircut. No actual sales.':'Funds stay reserved until a simulated exit. Each position includes €18 costs.'} The journal retains the full 60-day log.</p>
 {lists[view].length?lists[view].map(r=><Trade item={r} key={r.id+'-'+r.t} model={models[r.sku]} portfolio evidence={d.evidence?.[r.sku]}/>):<p className="botEmpty">{view===0?'No open positions. Cash is available for qualifying lots.':'No entries in this view yet.'}</p>}
 </>
}
function Trade({item:r,model,portfolio,evidence=[]}){
 const closed=r.reviewed!=null
 const label=closed&&r.funded?'Paper exit':closed?(r.mark==null?'Unpriced':'Repriced'):portfolio?'Open':r.action
 const profit=closed?r.net:r.estimate
 return <details className="trade">
 <summary><div><b>{titleOf({...model,sku:r.sku})}</b><small>{model?.brand?r.sku+' · ':''}{stamp(r.t)}</small></div>
 <span data-state={label}>{label}</span><ChevronDown size={15}/></summary>
 <p>{portfolio?'Virtual entry':'Ask'} {cash(r.ask)} · {closed?'Revised':r.bid?'Est.':'Retail scenario'} P/L <b className={profit==null?'':profit>0?'plus':'minus'}>{cash(profit)}</b></p>
 <div className="why">
 <strong>{r.reason}</strong>
 <p>Retail {cash(r.retail)}{r.bid!=null?' · Median bid '+cash(r.bid):''} · Target {cash(r.sale)}</p>
 {r.stress!=null&&<p>With 10% lower resale · {cash(r.stress)} after fees and costs</p>}
 <p>{evidence.length} final bids on file · {evidence.length>=3?'Eligible sample':'Insufficient for a new entry'}</p>
 <BidLinks rows={evidence}/>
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
 <p>{a.mode==='Shadow'?'The challenger is testing decisions alongside the original strategy. Only the original controls paper buys.':'Learned rules control paper entries. Budget and evidence checks can block any signal.'}</p>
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
 const list=d?.picks||[]
 return <dialog ref={dialog} className="paper" aria-label="Paper Bot" onCancel={close} onClick={e=>{if(e.target===dialog.current)close()}}>
 <div className="paperBody">
 <div className="botHead"><Bot size={24}/><h2>Paper Bot</h2><span>Simulation</span>
 <button aria-label="Refresh bot" disabled={busy} onClick={()=>retry(x=>x+1)}><RefreshCw size={16}/></button><button aria-label="Close bot" onClick={close}><X size={19}/></button></div>
 <p role="status">{err?'Refresh failed. ':''}{d?(Date.now()/1000-d.last>1200?'Delayed · ':'Last scan · ')+stamp(d.last)+' Vienna':busy?'Loading simulation…':'Report unavailable. Try refresh.'}</p>
 <ForwardOverview runtime={React} report={d} feed={feed} attempt={attempt}/><div className="botTabs">{['Decisions','Portfolio','Learning','Sales'].map((name,i)=><button key={i} aria-pressed={tab===i} onClick={()=>{choose(i);dialog.current.scrollTop=0}}>{name}</button>)}</div>
 {d&&<>
 {tab===0&&paperActivity(d,React.createElement,Stats,stamp)}
 {tab===1?<Portfolio d={d} models={models}/>:tab===2?<Learning d={d}/>:tab===3?<Sales d={d} models={models}/>:<div className="botList">{list.length?list.map(r=><Trade item={r} key={r.id+'-'+r.t} model={models[r.sku]} evidence={d.evidence?.[r.sku]}/>):<p className="botEmpty">No retail matches in this scan.</p>}</div>}
 <details className="botRules"><summary>Simulation rules</summary>
 <p>Shared target of 80% of retail, capped at the median of eligible final bids when available. Retail quotes can be up to 7 days old. Personal calculator settings stay in your browser.</p>
 <p>Assume 14% fees and €18 costs before tax and labour. Both strategies require five prior lows and a positive profit estimate. The original requires at least €15 and 10% estimated profit on cost and an ask at or below their median. Original early trades must be in the bottom quarter. After 10 scored examples in a group, wait if the predicted chance of a lower price is at least 55%.</p>
 <p>The account requires 3 distinct final bids reviewed in the last 30 days. After a further 10% drop in resale price, profit must still reach €15 and 10% of reserved cash. Entries are ranked by this return. One position per model, €200 maximum including costs. All fills and exits are hypothetical.</p></details>
 <div className="botFoot">Since {stamp(d.start)} · {d.decisions} decisions <a href={repo+'/tree/main/history/paper'} target="_blank" rel="noreferrer">Log ↗</a></div>
 </>}
 </div></dialog>
}

function paperActivity(d,h,stats,format){
 const s=d.accountStats,day=s?.day
 const grid=items=>h(stats,{items})
 const line=t=>h('p',null,t)
 const reasons=obj=>Object.entries(obj).sort((a,b)=>b[1]-a[1]).map(([why,n])=>h('p',{key:why},n+' · '+why))
 return h('section',null,
  grid([['Models now',d.models],['Priced now',d.picks.length],['Buys this scan',d.picks.filter(x=>x.funded).length]]),
  line('Latest scan · '+d.active+' live lots. '+(d.coverage?.matched??0)+' priced models with 3+ final bids.'),
  s&&h('details',{className:'botRules'},h('summary',null,'Latest scan · skipped models'),
    line(s.unpriced+' without a shop price, including '+s.bidOnly+' with a bid median. Only the lowest live ask per priced model is evaluated.'),...reasons(s.current)),
  day&&line('24h · '+day.observed.toLocaleString('en-GB')+' unique auction IDs including backup scans. '+day.budgetMatched+' of '+day.budget.toLocaleString('en-GB')+' within budget had a bid median. '+day.budgetPositive+' positive after costs.'),
  s&&h('details',{className:'botRules'},h('summary',null,'Account · '+s.decisions.toLocaleString('en-GB')+' decisions · '+d.wallet.buys+' buys'),
   line('Since '+format(s.start)+' Vienna. Repeated checks count separately. Backup observations are historical only.'),
   line(s.inBudget+' within budget · '+s.withBids+' with 3+ bids · '+s.both+' met both. '+s.signals+' entry signals before account checks.'),
   ...reasons(s.reasons)),
  line('All runs including legacy · '+d.decisions.toLocaleString('en-GB')+' decisions since '+format(d.start)))
}

function ForwardOverview({runtime,report,feed,attempt}){
 const h=runtime.createElement
 const [live,setLive]=runtime.useState(null),[failed,setFailed]=runtime.useState(false)
 runtime.useEffect(()=>{
  let active=true
  async function poll(){
   try{
    const url=feed.replace('observations.json','history/league.json')+'?t='+Math.floor(Date.now()/60000)
    const r=await fetch(url,{cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(18000)})
    if(!r.ok)throw Error()
    const {live:s}=await r.json()
    if(!s?.accounts)throw Error()
    if(active){setLive(s);setFailed(false)}
   }catch{if(active)setFailed(true)}
  }
  poll()
  const timer=setInterval(poll,60000)
  return ()=>{active=false;clearInterval(timer)}
 },[feed,attempt])
 const eur=x=>(x/100).toLocaleString('en-IE',{style:'currency',currency:'EUR'})
 const time=t=>new Date(t*1000).toLocaleString('en-GB',{timeZone:'Europe/Vienna',day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})
 const stats=report?.accountStats
 return h('section',{style:{background:'#16191f',borderRadius:16,padding:14,marginBottom:14}},
 h('a',{href:'./league.html',style:{color:'#95e0c3',fontWeight:650}},'Strategy Lab · virtual accounts ↗'),
 h('p',null,failed?'Refresh failed · check Strategy Lab':live?(Date.now()/1000-live.last>240?'Delayed · ':'')+live.frames+' scans · '+time(live.last)+' Vienna':'Loading accounts…'),
 live&&Object.entries(live.accounts).map(([name,w])=>{
 const last=Math.max(0,...w.open.map(x=>x.t),...w.closed.map(x=>x.t))
 return h('details',{key:name,style:{padding:'9px 0',borderTop:'1px solid #34383e'}},
 h('summary',{style:{cursor:'pointer',fontSize:14}},name+' · '+w.entries+' buys · '+eur(w.cash)+' free'),
 h('p',null,w.open.length+' open · '+(w.entries-w.open.length)+' simulated exits · Max ask '+eur(Math.max(0,Math.min(w.cash-1800,18200)))),
 last>0&&h('p',null,'Last buy '+time(last)+' Vienna. Exit review after 24h with fresh price evidence.'),
 w.scan&&h('p',null,'Latest scan · '+Object.entries(w.scan.outcomes).sort((a,b)=>b[1]-a[1]).map(([k,v])=>v+' '+k).join(' · ')),
 ...w.open.map(x=>h('p',{key:x.id},x.sku+' · '+eur(x.ask)+' + €18 · '+time(x.t))))
 }),
 h('p',null,'Each strategy has its own €1,000. Open positions tie up cash.'),
 h('strong',null,'Separate Paper Bot account'+(report?.wallet?' · '+report.wallet.buys+' buys':'')),
 stats&&h('p',null,stats.both+' of '+stats.decisions+' decisions had both 3+ final bids and an ask up to €182. Tabs below cover this account only.'))
}
