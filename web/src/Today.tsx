import {useEffect,useRef,useState,type CSSProperties,type KeyboardEvent,type PointerEvent} from 'react';
import {useCurrency} from './Currency';
import {formatDate,noteText,prettyVendor,shortDate,todayIso} from './format';
import {Icon} from './Icon';
import {t} from './i18n';
import {CountUp,Listen,useVoice} from './kit';
import type {Tab} from './nav';
import type {CashEvent,Forecast,Invoice,Snapshot} from './types';
import './today.css';

export type Decision={id:string;icon:string;title:string;detail:string;label:string;open:()=>void};
type Move={date:string;amount:number;label:string;icon:string};

/** What the books already say about the coming days: planned cash, supplier bills, and whatever is left of a day is customer money. */
function moves(forecast:Forecast,events:CashEvent[],invoices:Invoice[]):Move[]{
  const planned=events.filter(e=>e.status==='scheduled'),open=invoices.filter(i=>i.status==='open');
  return forecast.days.flatMap(day=>{
    const known:Move[]=[
      ...planned.filter(e=>e.effective_on===day.date&&!e.invoice_id).map(e=>({date:day.date,amount:e.direction==='inflow'?e.amount_minor:-e.amount_minor,label:noteText(e.note||'')||(e.direction==='inflow'?t('Planned money in'):t('Planned cost')),icon:e.direction==='inflow'?'down':'up'})),
      ...open.filter(i=>i.due_on===day.date).map(i=>({date:day.date,amount:-i.amount_minor,label:prettyVendor(i.vendor_id),icon:'Invoices'})),
    ];
    const rest=day.inflow_minor-known.filter(m=>m.amount>0).reduce((n,m)=>n+m.amount,0);
    if(rest>0)known.push({date:day.date,amount:rest,label:t('Customers pay'),icon:'Customers'});
    const cost=day.outflow_minor+known.filter(m=>m.amount<0).reduce((n,m)=>n+m.amount,0);
    if(cost>0)known.push({date:day.date,amount:-cost,label:t('Other planned costs'),icon:'up'});
    return known;
  });
}

function DayStrip({forecast,list}:{forecast:Forecast;list:Move[]}){
  const {money}=useCurrency();
  const days=forecast.days,reserve=forecast.reserve_minor??0,n=days.length;
  const values=days.map(d=>d.projected_balance_minor);
  const breach=days.findIndex(d=>d.date===forecast.first_shortfall_on);
  const [active,setActive]=useState(breach>0?breach:0);
  const [drag,setDrag]=useState(false);
  const box=useRef<HTMLDivElement>(null);
  const at=Math.min(active,n-1),hi=Math.max(...values,reserve,1)*1.06,lo=Math.min(...values,0)*1.12;
  const frac=(v:number)=>(v-lo)/(hi-lo),zero=frac(0),v=values[at],below=v<reserve;
  const pick=(e:PointerEvent<HTMLDivElement>)=>{const r=box.current!.getBoundingClientRect();setActive(Math.max(0,Math.min(n-1,Math.floor((e.clientX-r.left)/r.width*n))));};
  const key=(e:KeyboardEvent)=>{
    const step:Record<string,number>={ArrowRight:1,ArrowLeft:-1,PageUp:7,PageDown:-7};
    if(e.key in step){e.preventDefault();setActive(a=>Math.max(0,Math.min(n-1,a+step[e.key])));}
    if(e.key==='Home'){e.preventDefault();setActive(0);}if(e.key==='End'){e.preventDefault();setActive(n-1);}
  };
  // The biggest movements get a mark; a small one is still named when its day is chosen.
  const marks=[...list].sort((a,b)=>Math.abs(b.amount)-Math.abs(a.amount)).filter((m,i,all)=>all.findIndex(x=>x.date===m.date)===i).slice(0,7);
  const index=(date:string)=>days.findIndex(d=>d.date===date);
  const name=(date:string)=>date===todayIso()?t('Today'):shortDate(date);
  return <div className={'strip'+(breach<0?' is-safe':'')} dir="ltr">
    <div className="strip-read" aria-live="polite"><span className="strip-day">{name(days[at].date)}</span>{drag?<b className={'strip-val'+(below?' neg':'')}>{money(v)}</b>:<CountUp className={'strip-val'+(below?' neg':'')} value={v} format={money}/>}
      <span className={'strip-state'+(below?' neg':' pos')}><Icon name={below?'alert':'check'}/>{below?t('Below your safe limit'):t('Safe')}</span>
      <span className="strip-why">{list.filter(m=>m.date===days[at].date).map((m,i)=><span key={i}>{m.label} <b className={m.amount<0?'':'pos'}>{m.amount<0?'−':'+'}{money(Math.abs(m.amount))}</b></span>)}</span></div>
    <div className="stubs" ref={box} role="slider" tabIndex={0} aria-label={t('Cash on each of the next days')} aria-valuemin={0} aria-valuemax={n-1} aria-valuenow={at} aria-valuetext={`${formatDate(days[at].date)}: ${money(v)}${below?', '+t('Below your safe limit'):''}`}
      onPointerDown={e=>{box.current?.setPointerCapture?.(e.pointerId);setDrag(true);pick(e);}} onPointerMove={e=>{if(e.buttons||e.pointerType==='mouse'){setDrag(true);pick(e);}}} onPointerUp={()=>setDrag(false)} onPointerLeave={()=>setDrag(false)} onPointerCancel={()=>setDrag(false)} onKeyDown={key}
      style={{'--res':frac(reserve),'--zero':zero,'--n':n,'--lx':breach>0?Math.min(.6,breach/n):0} as CSSProperties}>
      <span className="zero-line" aria-hidden="true"/>{reserve>0&&<span className="res-line" aria-hidden="true"><em>{t('Safe limit')} <b>{money(reserve)}</b></em></span>}
      {values.map((val,i)=><span key={i} className={'stub'+(val<reserve?' neg':'')+(val<0?' debt':'')+(i===at?' on':'')} style={{'--b':Math.min(frac(val),zero),'--h':Math.max(Math.abs(frac(val)-zero),.012),'--i':i} as CSSProperties}><i/><small>{new Date(days[i].date+'T00:00:00').toLocaleDateString(document.documentElement.lang||'en',{day:'numeric'})}</small></span>)}</div>
    {marks.length>0&&<div className="strip-marks">{marks.map(m=><button key={m.date} type="button" className={(m.amount<0?'out':'in')+(index(m.date)===at?' on':'')} style={{left:`${(index(m.date)+.5)/n*100}%`}} onClick={()=>setActive(index(m.date))} aria-label={`${formatDate(m.date)}: ${m.label} ${money(m.amount)}`}><Icon name={m.icon}/></button>)}</div>}
  </div>;
}

/** Today's decisions, one card at a time: press a button, or push the card off the pile. "Later" hides it until tomorrow. */
function DecisionDeck({list,scope}:{list:Decision[];scope:string}){
  const key=`capzoryx-later:${scope}:${todayIso()}`;
  const [later,setLater]=useState<string[]>(()=>{try{return JSON.parse(localStorage.getItem(key)||'[]') as string[];}catch{return [];}});
  const [out,setOut]=useState<'yes'|'no'|null>(null);
  const card=useRef<HTMLElement>(null),from=useRef<number|null>(null);
  const cards=list.filter(x=>!later.includes(x.id));
  const keep=(ids:string[])=>{setLater(ids);try{localStorage.setItem(key,JSON.stringify(ids));}catch{/* shown again after a reload */}};
  function decide(choice:'yes'|'no'){
    if(out||!cards[0])return;
    const now=cards[0];setOut(choice);
    window.setTimeout(()=>{setOut(null);if(choice==='yes')now.open();else keep([...later,now.id]);},240);
  }
  const push=(x:number|null)=>{
    const el=card.current;if(!el)return;
    if(x===null){el.classList.remove('held');el.style.removeProperty('--x');el.removeAttribute('data-lean');return;}
    el.classList.add('held');el.style.setProperty('--x',String(x));el.dataset.lean=x>40?'yes':x<-40?'no':'';
  };
  const drag={
    onPointerDown:(e:PointerEvent<HTMLElement>)=>{if(out||(e.target as HTMLElement).closest('button'))return;from.current=e.clientX;e.currentTarget.setPointerCapture(e.pointerId);},
    onPointerMove:(e:PointerEvent<HTMLElement>)=>{if(from.current!==null)push(e.clientX-from.current);},
    onPointerUp:(e:PointerEvent<HTMLElement>)=>{if(from.current===null)return;const x=e.clientX-from.current;from.current=null;push(null);if(Math.abs(x)>90)decide(x>0?'yes':'no');},
    onPointerCancel:()=>{from.current=null;push(null);},
  };
  if(!cards.length)return <div className="deck-done"><span className="deck-ic"><Icon name="check"/></span><div><b>{t('All done for today')}</b><p>{list.length?t('{n} put off until tomorrow.',{n:list.length}):t('Nothing needs your decision right now.')}</p></div>{list.length>0&&<button type="button" className="link" onClick={()=>keep([])}>{t('Show them again')}</button>}</div>;
  return <div className="deck" aria-live="polite">{cards.slice(0,3).map((d,k)=><article key={d.id} ref={k===0?card:undefined} className={'deck-card'+(k===0&&out?' out-'+out:'')} style={{'--k':k} as CSSProperties} aria-hidden={k>0} {...(k===0?drag:{})}>
    <div className="deck-top"><span className="deck-ic"><Icon name={d.icon}/></span><span className="deck-n">{list.length-cards.length+k+1} / {list.length}</span></div><h3>{d.title}</h3><p>{d.detail}</p>
    <div className="deck-act"><button type="button" className="secondary" tabIndex={k?-1:0} onClick={()=>decide('no')}>{t('Later')}</button><button type="button" tabIndex={k?-1:0} onClick={()=>decide('yes')}>{d.label}</button></div></article>)}</div>;
}

export function TodayTop({snapshot,month,events,invoices,decisions,scope,owner,simple,setSimple,open,onSample}:{snapshot:Snapshot;month:Forecast|null;events:CashEvent[];invoices:Invoice[];decisions:Decision[];scope:string;owner:boolean;simple:boolean;setSimple:(on:boolean)=>void;open:(page:Tab,target?:string)=>void;onSample?:()=>void}){
  const {money}=useCurrency();
  // Offered at the top of an empty workspace: further down, new owners never saw it.
  const sample=onSample&&<button type="button" className="secondary" onClick={onSample} title={t('Fills this empty workspace with a fictional exporter so you can try every feature. Nothing real is used.')}><Icon name="spark"/>{t('Try a sample business')}</button>;
  const voice=useVoice();
  const [span,setSpan]=useState<7|30>(30);
  // The figure counts up the first time the app opens; after a refresh it is there at once.
  const [named,setNamed]=useState(()=>document.documentElement.classList.contains('boot-again'));
  useEffect(()=>{setNamed(true);},[]);
  const short=month?.days.find(d=>d.date===month.first_shortfall_on);
  const say=t('You have {cash} in hand.',{cash:money(snapshot.balance_minor)})+' '+(!month?'':short?t('Cash falls below your safe limit on {date}.',{date:formatDate(short.date)}):t('Cash stays above your safe limit for the next 30 days.'));
  const figure=<div className="today-cash"><div><span>{t('Cash in hand')}</span><CountUp className={'today-sum'+(snapshot.balance_minor<0?' neg':'')} value={named?snapshot.balance_minor:0} format={money}/></div><Listen voice={voice} text={say}/></div>;
  if(simple)return <div className="today-simple">{figure}{voice.ask}
    <div className="lv-simple"><button type="button" onClick={()=>open(owner?'Counter':'Data')}><Icon name="down"/>{t('Money came in')}</button><button type="button" onClick={()=>open('Data','quick-text')}><Icon name="up"/>{t('Money went out')}</button>
      <button type="button" className={short?'warn':undefined} onClick={()=>open('Cash flow')}><Icon name={short?'alert':'Cash flow'}/>{t('What is ahead')}</button><button type="button" onClick={()=>voice.playing?voice.stop():void voice.say(say)}><Icon name={voice.playing?'stop':'speaker'}/>{voice.playing?t('Stop'):t('Listen')}</button></div>
    <div className="lv-chips">{sample}<button type="button" onClick={()=>setSimple(false)}><Icon name="Insights"/>{t('Show the full page')}</button></div></div>;
  const shown=month&&{...month,days:month.days.slice(0,span===7?7:undefined)};
  const low=shown?shown.days.reduce((a,b)=>b.projected_balance_minor<a.projected_balance_minor?b:a):null;
  const list=month?moves(month,events,invoices):[];
  const reserve=month?.reserve_minor??0;
  // An empty book says nothing about the next 30 days, so it must not be called safe.
  const empty=!snapshot.balance_minor&&!events.length&&!invoices.length&&!list.length;
  return <div className="today"><div>
      {figure}{voice.ask}
      {month&&(short?<div className="warn-plate" role="status"><span className="warn-ic"><Icon name="alert"/></span><div><b>{t('Cash runs short on {date}',{date:formatDate(short.date)})}</b><p>{t('You would have {amount} that day.',{amount:money(short.projected_balance_minor)})}</p></div><button type="button" onClick={()=>open('Cash flow')}>{t('See the fix')} <Icon name="arrow"/></button></div>
        :empty?<div className="warn-plate" role="status"><span className="warn-ic"><Icon name="Data"/></span><div><b>{t('Nothing here yet.')}</b></div><button type="button" onClick={()=>open('Data')}>{t('Add your first record')} <Icon name="arrow"/></button>{sample}</div>
        :<div className="warn-plate is-safe" role="status"><span className="warn-ic"><Icon name="check"/></span><div><b>{t('Safe for the next 30 days')}</b><p>{t('Even on the lowest day you keep {amount}.',{amount:money(month.minimum_balance_minor)})}</p></div></div>)}
      <div className="lv-chips"><button type="button" onClick={()=>open('Assistant')}><Icon name="Assistant"/>{t('Ask your books')}</button>{owner&&<><button type="button" onClick={()=>open('Counter')}><Icon name="Counter"/>{t('Shop counter')}</button><button type="button" onClick={()=>open('Research')}><Icon name="Research"/>{t('Research')}</button><button type="button" onClick={()=>open('Story')}><Icon name="Story"/>{t('Your month')}</button></>}<button type="button" onClick={()=>setSimple(true)}><Icon name="grid"/>{t('Simple view')}</button></div>
      <section aria-labelledby="attention-title"><h2 id="attention-title">{t('Your decisions today')}</h2><DecisionDeck list={decisions} scope={scope}/></section>
    </div>
    <div><section className="panel board dashboard-outlook"><div className="board-head"><div><h2>{span===30?t('Next 30 days'):t('Next 7 days')}</h2>{low&&<p>{t('Lowest')} <b className={Math.min(snapshot.balance_minor,low.projected_balance_minor)<reserve?'neg':'pos'}>{money(Math.min(snapshot.balance_minor,low.projected_balance_minor))}</b></p>}</div>
      <div className="span-seg" role="group" aria-label={t('Outlook length')}>{([7,30] as const).map(n=><button key={n} type="button" aria-pressed={span===n} onClick={()=>setSpan(n)}>{n===7?t('7 days'):t('30 days')}</button>)}</div></div>
      {!month||!shown?<p className="muted">{t('Refresh data to see your outlook.')}</p>:span===30?<DayStrip key={month.first_shortfall_on||'safe'} forecast={month} list={list}/>
        :<ul className="week" aria-label={t('Cash for the next 7 days')}>{shown.days.map(d=>{const below=d.projected_balance_minor<reserve;return <li key={d.date} className={below?'below':''}><span className="d">{d.date===todayIso()?t('Today'):shortDate(d.date)}</span><span className="bal">{money(d.projected_balance_minor)}</span><span className="ok" role="img" aria-label={below?t('Below your safe limit'):t('Safe')}><Icon name={below?'alert':'check'}/></span>{list.filter(m=>m.date===d.date).map((m,i)=><span key={i} className="ev">{m.label} {m.amount<0?'−':'+'}{money(Math.abs(m.amount))}</span>)}</li>;})}</ul>}
      <p className="small muted">{t('Based on scheduled receipts, activity and supplier invoices.')} {t('Forecasts are scenarios, not guarantees.')}</p>
      <button type="button" className="secondary small" onClick={()=>open('Cash flow')}>{t('Explore scenarios')} <Icon name="arrow"/></button></section></div></div>;
}
