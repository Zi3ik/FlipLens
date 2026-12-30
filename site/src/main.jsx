import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowDown,ArrowUpRight,Download,Search,Radar,ChartNoAxesCombined,Calculator,Bookmark,History,FileText,Watch,ChevronLeft,CornerDownLeft,Command,Menu,X,Check,ArrowRight,SlidersHorizontal} from 'lucide-react'
import sample from './sample.json'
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
 const [v,set]=useState([lot?.price??150,0,14,18])
 const net=v[1]*(1-v[2]/100)-v[3]-v[0]
 return <div className="p-6 grid grid-cols-2 gap-4 text-sm">
 {['Purchase (€)','Expected sale (€)','Fees (%)','Other costs (€)'].map((name,i)=><label key={name}>{name}<input type="number" value={v[i]} min="0" max={i===2?100:undefined} step="any" onChange={e=>set(v.map((a,j)=>i===j?e.target.value:a))}/></label>)}
 <div className="col-span-2">Estimated margin before tax and labour<strong className="block text-2xl mt-2">{v.some(n=>n===''||n<0)||v[2]>100||!Number(v[1])?'Enter a valid sale and costs':money(net)}</strong></div></div>
}
function App(){
 const [history,setHistory]=useState([sample]),[connected,connect]=useState(false),[menu,toggle]=useState(false)
 const [view,setView]=useState('main'),[q,query]=useState(''),[active,select]=useState(0),[lot,pick]=useState(null)
 const [saved,save]=useState(()=>{try{return JSON.parse(localStorage.fliplens||'[]')}catch{return []}})
 const input=useRef(),box=useRef(),list=useRef()
 const now=history.at(-1),fresh=connected&&Date.now()-Date.parse(now.time)<720000
 useEffect(()=>{
 let stop=false
 async function sync(){try{
 const res=await fetch(feed,{cache:'no-store',signal:AbortSignal.timeout(15000)})
 if(!res.ok)throw Error()
 const data=await res.json()
 if(!data.at(-1)?.lots?.length)throw Error()
 if(!stop){setHistory(data);connect(true)}
 }catch{if(!stop)connect(false)}}
 sync();const id=setInterval(sync,60000);return()=>{stop=true;clearInterval(id)}
 },[])
 function download(){
 const csv=['Reference,Ask EUR,Shop EUR,Observed UTC,Auction',...now.lots.map(l=>[/^[=+@-]/.test(l.sku)?"'"+l.sku:l.sku,l.price,now.shops[l.sku]??'',now.time,url(l)].join(','))].join('\r\n')
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='FlipLens-'+now.time.slice(0,10)+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 function go(page='main',target=null,scroll=false){
 toggle(false)
 if(page==='report'){window.open(report,'_blank','noopener');return}
 setView(page);pick(target);select(0);query('')
 requestAnimationFrame(()=>{if(scroll)box.current.scrollIntoView({block:'center'});input.current?.focus({preventScroll:true});if(list.current)list.current.scrollTop=0})
 }
 function back(){go(view==='detail'?'scan':'main')}
 const isSaved=l=>saved.some(s=>s.auction===l.auction)
 function star(l){const next=isSaved(l)?saved.filter(s=>s.auction!==l.auction):[...saved,{...l,time:now.time}];save(next);try{localStorage.fliplens=JSON.stringify(next)}catch{}}
 const term=q.trim().toLowerCase()
 const source=view==='saved'?saved.map(s=>now.lots.find(l=>l.auction===s.auction)||s):view==='compare'?now.lots.filter(l=>now.shops[l.sku]):now.lots
 const rows=view==='history'?history.slice().reverse().map(h=>[date(h.time),History,'#37ccab',h.lots.length+' quotes',()=>window.open(repo+'/tree/main/history','_blank','noopener'),h.lots.map(l=>l.sku).join(' '),h]):
 [...(view==='main'?commands.map(([n,I,c,b,p])=>[n,I,c,b,()=>go(p)]):[]),
 ...((view!=='main'||term)?source.map(l=>[l.sku,Watch,'#ff6363',money(l.price)+(view==='compare'?' / '+money(now.shops[l.sku]):''),()=>go('detail',l)]):[])]
 .filter(r=>r[0].toLowerCase().includes(term))
 const filtered=view==='history'?rows.filter(r=>r[0].toLowerCase().includes(term)||r[5].toLowerCase().includes(term)):rows
 const title=commands.find(c=>c[4]===view)?.[0]
 const inList=!['detail','calc'].includes(view)
 function run(row){if(row?.[6]){go('snapshot',row[6])}else row?.[4]()}
 useEffect(()=>{
 function handle(e){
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
 <header className="glass flex items-center justify-between"><Logo/><nav className="hidden md:flex gap-7">{links}</nav><div className="flex gap-3 items-center"><button className="white small" onClick={download}>Download <Download size={14}/></button><button className="md:hidden" aria-label="Menu" aria-expanded={menu} onClick={()=>toggle(!menu)}>{menu?<X/>:<Menu/>}</button></div>{menu&&<nav className="mobile glass md:hidden">{links}</nav>}</header>
 <main>
 <section className="hero text-center">
 <h1>Your edge at auction<span>.</span></h1>
 <p>Track watch auctions, compare retail prices, and calculate<br className="hidden sm:block"/> resale margins. All from one command bar.</p>
 <div className="flex justify-center gap-3 flex-wrap items-center"><button onClick={download} className="white primary"><Download size={18}/>Download CSV <span>v1.0</span></button><a href="#features" className="secondary glass">Explore features <ArrowDown size={16}/></a></div>
 </section>
 <div className="frame" ref={box} id="palette"><section className="glass palette">
 <div className="search flex gap-3 items-center">
 {view!=='main'?<button onClick={back} aria-label="Back"><ChevronLeft/></button>:<Search size={22}/>}
 {inList&&view!=='snapshot'?<input aria-label="Search watches and commands" ref={input} placeholder={view==='main'?'Search watches and commands...':title+'...'} value={q} onChange={e=>{query(e.target.value);select(0);list.current.scrollTop=0}}/>:<strong className="flex-1">{view==='snapshot'?date(lot.time):title||lot.sku}</strong>}
 <button onClick={()=>go()} aria-label="Return to commands"><kbd>Esc</kbd></button></div>
 {!inList?view==='calc'?<Calc lot={lot}/>:<div className="details"><Watch size={44} color="#ff6363"/><h2>{lot.sku}</h2><p>Observed ask {money(lot.price)} · Shop {now.shops[lot.sku]?money(now.shops[lot.sku]):'unavailable'}</p><small>{date(lot.time||now.time)} · Availability may change</small>
 <div className="flex flex-wrap gap-3 justify-center mt-6"><a className="white small" href={url(lot)} target="_blank" rel="noreferrer">Sweetspot <ArrowUpRight size={14}/></a><button className="glass small" onClick={()=>star(lot)}>{isSaved(lot)?<Check size={16}/>:<Bookmark size={16}/>}{isSaved(lot)?'Remove':'Save'}</button><button className="glass small" onClick={()=>go('calc',lot)}>Calculate</button></div></div>:
 <><div className="caption">{view==='main'?(q?'Results':'Suggested commands'):view==='compare'?'Reference · Ask / shop':view==='snapshot'?'Historical asking prices':title}</div>
 <div ref={list} className="rows">{view==='snapshot'?lot.lots.map(l=><a className="row" key={l.auction} href={url(l)} target="_blank" rel="noreferrer">{l.sku}<span className="ml-auto">{money(l.price)}</span></a>):filtered.length?filtered.map((r,i)=><button key={i} className={'row '+(active===i?'active':'')} onMouseMove={()=>select(i)} onClick={()=>run(r)}><Tile icon={r[1]} color={r[2]}/><span className="truncate">{r[0]}</span><span className="badge ml-auto">{r[3]}</span>{active===i&&<CornerDownLeft className="enter" size={15}/>}</button>):<p className="text-center p-8 text-gray-400">{view==='saved'&&!q?'Open a watch and select Save to add it here.':'No matches in this snapshot.'}</p>}</div></>}
 <div className="bar flex items-center"><span className={'dot '+(fresh?'fresh':'')}/><span title={date(now.time)}>{fresh?'Live':connected?'Last scan':'Snapshot'} · {now.lots.length} watches</span><div className="flex items-center gap-2 ml-auto">{inList&&view!=='snapshot'&&<button className="open" onClick={()=>run(filtered[active])}>Open <kbd><CornerDownLeft size={13}/></kbd></button>}<button onClick={()=>go("main",null,true)}>Actions <kbd><Command size={12}/></kbd><kbd>K</kbd></button></div></div>
 </section></div>
 <section id="features"><h2>From asking price to resale.</h2><p>Research each watch before you bid.</p>
 <div className="bento grid md:grid-cols-5 gap-4">{[0,3,2,1].map((id,i)=>{const [name,I,c,,page]=commands[id];return <button key={id} onClick={()=>go(page,null,true)} className={'card glass '+([0,3].includes(i)?'md:col-span-3':'md:col-span-2')}><Tile icon={I} color={c}/><ArrowRight className="absolute right-7 top-8" size={18}/><h3>{name}</h3><p>{['Search by reference across the latest Sweetspot snapshot.','Save lots on this device for a closer look.','Adjust the sale price, fees and other costs.','Check matched shop offers alongside auction asks.'][i]}</p>
 <div className="illustration">{i===0?<><div className="radar"/><b>{now.lots.length} watches</b></>:i===1?<><Bookmark size={32} color={c}/>{saved.length} saved</>:i===2?<><SlidersHorizontal size={27} color={c}/> Fees · 14% <span>€18 costs</span></>:<div className="w-full">{now.lots.filter(l=>now.shops[l.sku]).slice(0,3).map(l=><div key={l.auction} className="flex justify-between py-1"><span>{l.sku}</span>{money(l.price)} / {money(now.shops[l.sku])}</div>)}</div>}</div></button>})}</div>
 <footer className="flex justify-between items-center flex-wrap gap-4"><Logo/><span>Snapshot · {date(now.time)}</span><a href={report}>Market report ↗</a></footer>
 </section></main></div>
}
createRoot(document.getElementById('root')).render(<App/>)
