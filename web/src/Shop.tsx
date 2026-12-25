import {useCallback,useEffect,useRef,useState,type CSSProperties,type FormEvent,type ReactNode} from 'react';
import {ApiError} from './api';
import {useCurrency} from './Currency';
import {formatDate,shortDate,todayIso} from './format';
import {Icon} from './Icon';
import {plainAmount} from './digits';
import {t,T} from './i18n';
import {calm,CountUp,Dialog,Listen,useVoice} from './kit';
import type {Tab} from './nav';
import type {Session} from './types';
import './shop.css';

type Request=<R,>(path:string,body?:unknown)=>Promise<R>;
export type ShopProps={request:Request;session:Session;revision:string;onSaved:()=>Promise<void>;open:(page:Tab,target?:string)=>void};
type Entry={id:string;source_id:string;amount_minor:number;on:string;direction:string;note:string;kind:string};
type Goal={id:string;name:string;target_minor:number;weekly_minor:number;saved_minor:number;full_on:string|null};
type Item={id:string;name:string;unit:string;full_milli:number;cost_minor:number;price_minor:number;per_day_milli:number;left_milli:number;measured:boolean;pace_milli:number;days_left:number|null;order:{id:string;quantity_milli:number;due_on:string;cash_id:string|null}|null};
export type ShopData={currency:string;as_of:string;
  money:{cash_minor:number;set_aside_minor:number;free_minor:number;reserve_minor:number;lowest_minor:number;lowest_on:string;first_shortfall_on:string|null};
  goals:Goal[];items:Item[];counter:{total_minor:number;entries:Entry[]};home:{month:string;taken_minor:number;limit_minor:number;entries:Entry[]}};
type StoryData={month:string;months:string[];finished:boolean;came_in_minor:number;previous_minor:number;spent_minor:number;home_minor:number;kept_minor:number;
  bars:{month:string;came_in_minor:number}[];best:{name:string;unit:string;quantity_milli:number;amount_minor:number}|null;bills_paid:number;bills_on_time:number;first_shortfall_on:string|null;lowest_minor:number};
type Refill={quantity_milli:number;bill_minor:number;due_on:string;lowest_minor:number;lowest_on:string;reserve_minor:number;set_aside_minor:number;fine:boolean;short_before:boolean};

const ERRORS:Record<string,string>={
  NOT_ENOUGH_FREE_CASH:T('You do not have that much free cash right now.'),
  GOAL_WOULD_OVERFILL:T('That is more than this box still needs.'),
  GOAL_HAS_LESS:T('There is less than that in this box.'),
  GOAL_NOT_FOUND:T('That box is no longer here. Refresh the page.'),
  TOO_MANY_GOALS:T('You already have the most boxes a shop can keep. Close one first.'),
  NOT_ENOUGH_STOCK:T('The shelf has less than that. Count it again if the number is wrong.'),
  ITEM_NOT_FOUND:T('That item is no longer on your shelf. Refresh the page.'),
  TOO_MANY_ITEMS:T('You already have the most items a shop can keep. Remove one first.'),
  REFILL_ALREADY_PLANNED:T('A refill for this item is already planned.'),
  REFILL_DATE_OUT_OF_RANGE:T('Choose a day in the next 30 days.'),
};
const problem=(e:unknown)=>e instanceof ApiError&&ERRORS[e.code]?t(ERRORS[e.code]):e instanceof Error?e.message:t('Request failed.');
const locale=()=>document.documentElement.lang||'en';
const amount=(milli:number)=>(milli/1000).toLocaleString(locale(),{maximumFractionDigits:3});
const monthName=(month:string,style:'long'|'short'='long')=>new Date(month+'-01T00:00:00').toLocaleDateString(locale(),{month:style,...(style==='long'?{year:'numeric'}:{})});
const percent=(part:number,whole:number)=>whole>0?Math.round(part/whole*100):0;
const daysLeft=(n:number)=>n===1?t('1 day'):t('{n} days',{n});
const addDays=(iso:string,n:number)=>{const d=new Date(iso+'T12:00:00');d.setDate(d.getDate()+n);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};
/** "12.5" to 12500. Quantities keep three decimals, so half a metre stays half a metre. */
function parseMilli(text:string):number{
  const clean=text.replace(/[০-৯]/g,d=>String('০১২৩৪৫৬৭৮৯'.indexOf(d))).replaceAll(',','').trim();
  if(!/^\d{1,7}(\.\d{1,3})?$/.test(clean))throw new Error(t('Enter a quantity such as 12 or 12.5.'));
  return Math.round(Number(clean)*1000);
}

/** One source for the four shop pages: read once, act, read again. An action that failed to answer is retried under the same id, so nothing is saved twice. */
function useShop({request,revision,onSaved}:Pick<ShopProps,'request'|'revision'|'onSaved'>){
  const [data,setData]=useState<ShopData|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const lock=useRef(false),attempt=useRef<{key:string;id:string}|null>(null);
  const load=useCallback(async()=>{setData(await request<ShopData>('/shop'));},[request]);
  useEffect(()=>{let live=true;load().catch(e=>{if(live)setError(problem(e));});return()=>{live=false;};},[load,revision]);
  async function act(path:string,body:Record<string,unknown>,{money=true,id=true}:{money?:boolean;id?:boolean}={}):Promise<boolean>{
    if(lock.current)return false;
    lock.current=true;setBusy(true);setError('');
    const key=path+JSON.stringify(body);
    const request_id=attempt.current?.key===key?attempt.current.id:crypto.randomUUID();
    attempt.current={key,id:request_id};
    try{
      await request(path,id?{...body,request_id}:body);
      attempt.current=null;
      await load();
      if(money)void onSaved();
      return true;
    }catch(e){
      if(!(e instanceof ApiError&&e.status===0))attempt.current=null;
      setError(problem(e));return false;
    }finally{lock.current=false;setBusy(false);}
  }
  return {data,error,setError,busy,act};
}
const correction=(session:Session,id:string,source:string,replacement:unknown=null)=>({expected_business_id:session.business_id,expected_user_id:session.user_id,original_id:id,previous_source_id:source,confirmed:true,replacement});

// ---------- shared pieces ----------

type Step={who:'you'|'phone'|'server';text:string};
const WHO={you:T('You'),phone:T('Your phone'),server:T('Capzoryx')};
const FLOWS:Record<'counter'|'goals'|'stock',Step[]>={
  counter:[
    {who:'you',text:T('Tap the notes the customer gave and press Money received. A bKash or Nagad payment you share with the app is picked up by itself.')},
    {who:'phone',text:T('Says the name and the amount aloud, so nobody has to look at the screen.')},
    {who:'server',text:T('Adds the cash sale to your books and works out the next 30 days again. A wallet payment waits until you have checked it.')},
    {who:'you',text:T('Money you take home is written apart from shop costs, so your profit stays true.')},
  ],
  goals:[
    {who:'you',text:T('Choose what you are saving for and tap the notes you can spare.')},
    {who:'server',text:T('Counts that money as set aside, so it is no longer shown as free cash.')},
    {who:'server',text:T('Warns you first when a coming day would fall below your safe limit.')},
    {who:'you',text:T('The money stays in your own drawer or account. Capzoryx never holds it.')},
  ],
  stock:[
    {who:'you',text:T('Record a sale with one tap.')},
    {who:'server',text:T('Takes it off the shelf and works out how many days are left at your usual pace.')},
    {who:'server',text:T('Before you order, it puts the supplier’s bill on its day and checks every day after it.')},
    {who:'you',text:T('You place the order yourself. Capzoryx never buys anything for you.')},
  ],
};
function HowItWorks({flow}:{flow:keyof typeof FLOWS}){
  const [open,setOpen]=useState(false);
  return <><button type="button" className="link" onClick={()=>setOpen(true)}>{t('How does this work?')}</button>
    <Dialog open={open} onClose={()=>setOpen(false)} title={t('What happens behind it')}><ol className="lv-flow">{FLOWS[flow].map((s,i)=><li key={i} className={'by-'+s.who}><span><Icon name={s.who==='you'?'Customers':s.who==='phone'?'speaker':'check'}/></span><div><small>{t(WHO[s.who])}</small><p>{t(s.text)}</p></div></li>)}</ol></Dialog></>;
}

/** Close to the colours of the real notes, because that is how people who do not read tell them apart. */
const TAKA=[[1000,'#7d5a86'],[500,'#2f7a6e'],[200,'#9c7333'],[100,'#3d6a9e'],[50,'#a2573d'],[20,'#4d7f45'],[10,'#a04f6d']] as const;
const OTHER=[[500,'#7d5a86'],[200,'#9c7333'],[100,'#3d6a9e'],[50,'#a2573d'],[20,'#4d7f45'],[10,'#a04f6d'],[5,'#7b763a']] as const;
/** Tap notes to build an amount, or type it. */
export function AmountPad({value,onChange,disabled}:{value:string;onChange:(v:string)=>void;disabled?:boolean}){
  const {currency,digits}=useCurrency();
  const sum=Number(plainAmount(value).replaceAll(',',''))||0;
  return <div className="lv-pad"><div className="lv-pad-sum"><label>{t('Amount')} ({currency})<input inputMode="decimal" autoComplete="off" value={value} disabled={disabled} placeholder="0" onChange={e=>onChange(e.target.value)}/></label>
      {value&&<button type="button" className="link" disabled={disabled} onClick={()=>onChange('')}>{t('Clear amount')}</button>}</div>
    <div className="lv-notes" role="group" aria-label={t('Tap notes to add them up')}>{(currency==='BDT'||currency==='INR'?TAKA:OTHER).map(([note,hue])=><button key={note} type="button" className="lv-note" disabled={disabled} style={{'--note':hue} as CSSProperties} onClick={()=>onChange(String(Number((sum+note).toFixed(digits))))}>{note.toLocaleString(locale())}</button>)}</div></div>;
}

function Entries({rows,empty,busy,undo}:{rows:Entry[];empty:string;busy:boolean;undo:(e:Entry)=>void}){
  const {nativeMoney}=useCurrency();
  if(!rows.length)return <p className="muted">{empty}</p>;
  return <ul className="lv-list">{rows.map(e=><li key={e.id}><span className="lv-ic"><Icon name={e.kind==='home'?'home':e.direction==='inflow'?'down':'up'}/></span><div><strong>{e.kind==='home'?t('Taken home'):e.note==='Counter sale'||!e.note?t('Counter sale'):e.note}</strong><small>{e.on===todayIso()?t('Today'):shortDate(e.on)}</small></div>
    <b className={e.direction==='inflow'?'positive':undefined}>{e.direction==='inflow'?'+':'−'}{nativeMoney(e.amount_minor)}</b>
    {(e.kind==='home'||e.kind==='sale')&&<button type="button" className="link" disabled={busy} onClick={()=>undo(e)}>{t('Undo')}</button>}</li>)}</ul>;
}
const Waiting=({error}:{error:string})=>error?<section className="panel"><p className="error" role="alert">{error}</p></section>:<section className="panel" role="status">{t('Loading…')}</section>;

// ---------- the counter ----------

type WalletEvent={id:string;provider:string;amount_minor:number;direction:string;counterparty:string;status:string};
const PROVIDER:Record<string,string>={bkash:'bKash',nagad:'Nagad',rocket:'Rocket'};

export function Counter(props:ShopProps){
  const {request,session,open}=props;
  const {nativeMoney,parseMinor,currency}=useCurrency();
  const {data,error,setError,busy,act}=useShop(props);
  const voice=useVoice();
  const [on,setOn]=useState<'shop'|'home'>('shop');
  const [amountText,setAmount]=useState('');const [payer,setPayer]=useState('');
  const [beat,setBeat]=useState(0);const [last,setLast]=useState('');
  const [limit,setLimit]=useState<string|null>(null);
  const [wallet,setWallet]=useState<WalletEvent[]>([]);
  const say=useRef(voice.say);say.current=voice.say;
  const line=(who:string,minor:number)=>who?t('{who} paid {amount}.',{who,amount:nativeMoney(minor)}):t('{amount} received.',{amount:nativeMoney(minor)});
  const announce=useRef((_:WalletEvent)=>{});
  announce.current=(e:WalletEvent)=>{const text=line(e.counterparty||PROVIDER[e.provider]||'',e.amount_minor);setBeat(b=>b+1);setLast(text);void say.current(text);};
  // A wallet message shared with the app while this page is open is said aloud too. It is money only after the owner checks it.
  useEffect(()=>{
    if(currency!=='BDT')return;
    let live=true,known:Set<string>|null=null;
    const look=async()=>{
      if(document.visibilityState!=='visible')return;
      try{
        const {events}=await request<{events:WalletEvent[]}>('/payments/feed');
        if(!live)return;
        const waiting=events.filter(e=>e.direction==='in'&&e.status==='new');
        const fresh=known?waiting.filter(e=>!known!.has(e.id)):[];
        known=new Set(events.map(e=>e.id));setWallet(waiting);
        if(fresh[0])announce.current(fresh[0]);
      }catch{/* the counter itself still works; the next look tries again */}
    };
    void look();const timer=window.setInterval(()=>void look(),20_000);
    return()=>{live=false;window.clearInterval(timer);};
  },[request,currency]);
  if(!data)return <Waiting error={error}/>;
  let minor=0;try{minor=amountText?parseMinor(amountText):0;}catch{/* the amount is still being typed */}
  async function receive(e:FormEvent){
    e.preventDefault();
    const who=payer.trim();
    if(minor<=0){setError(t('Tap the notes or type the amount first.'));return;}
    if(await act('/shop/sales',{amount_minor:minor,payer:who})){
      const text=line(who,minor);setBeat(b=>b+1);setLast(text);setAmount('');setPayer('');void voice.say(text);
    }
  }
  async function takeHome(e:FormEvent){
    e.preventDefault();
    if(minor<=0){setError(t('Tap the notes or type the amount first.'));return;}
    if(await act('/shop/home',{amount_minor:minor}))setAmount('');
  }
  const undo=(e:Entry)=>void act('/workspace/cash-corrections',correction(session,e.id,e.source_id)).then(ok=>{if(ok)setLast('');});
  const {taken_minor:taken,limit_minor:cap}=data.home;
  return <div className="lv">
    <div className="lv-bar">
      <div className="lv-seg" role="group" aria-label={t('Whose money')}>{([['shop',T('Shop money'),'Stock'],['home',T('Home money'),'home']] as const).map(([id,label,icon])=><button key={id} type="button" aria-pressed={on===id} onClick={()=>{setOn(id);setAmount('');setError('');}}><Icon name={icon}/>{t(label)}</button>)}</div>
      <div className="lv-bar-act"><Listen voice={voice} text={t('When a customer pays, the phone says the name and the amount. Money you take home is kept apart from the shop.')}/><HowItWorks flow="counter"/></div>
    </div>
    {error&&<p className="error" role="alert">{error}</p>}{voice.ask}
    {on==='shop'?<>
      <section className="lv-counter panel" data-tour="counter">
        <div className="lv-orb" key={beat} data-on={beat>0} aria-hidden="true"><i/><i/><i/><span><Icon name="speaker"/></span>{beat>0&&[0,1,2,3,4,5].map(k=><em key={k} style={{'--k':k} as CSSProperties}>{currency==='BDT'?'৳':'•'}</em>)}</div>
        <form className="lv-counter-txt" onSubmit={e=>void receive(e)}>
          <span className="muted">{t('Received today')}</span>
          <CountUp className="lv-sum" value={data.counter.total_minor} format={nativeMoney}/>
          <p aria-live="assertive">{last||t('When someone pays, it appears here and the phone says it aloud.')}</p>
          <AmountPad value={amountText} onChange={setAmount} disabled={busy}/>
          <label>{t('Who paid (optional)')}<input value={payer} maxLength={60} autoComplete="off" disabled={busy} onChange={e=>setPayer(e.target.value)}/></label>
          <button className="lv-main" disabled={busy||minor<=0}><Icon name="coins"/>{minor>0?t('Received {amount}',{amount:nativeMoney(minor)}):t('Money received')}</button>
        </form>
      </section>
      {wallet.length>0&&<section className="panel lv-wallet"><div><h2>{t('Wallet payments to check')}</h2><p className="muted">{t('These count as money only after you check them in your wallet.')}</p></div>
        <ul className="lv-list">{wallet.slice(0,4).map(e=><li key={e.id}><span className="lv-ic"><Icon name="down"/></span><div><strong>{e.counterparty||PROVIDER[e.provider]||t('Wallet payment')}</strong><small>{PROVIDER[e.provider]||''}</small></div><b>{nativeMoney(e.amount_minor)}</b></li>)}</ul>
        <button type="button" className="secondary" onClick={()=>open('Invoices','wallet-review')}>{t('Review wallet receipts')}</button></section>}
      <section className="panel"><h2>{t('Today at the counter')}</h2><Entries rows={data.counter.entries} empty={t('Nothing yet today. Tap the notes above when someone pays.')} busy={busy} undo={undo}/></section>
    </>:<>
      <section className="lv-home panel">
        <div className="lv-split" style={{'--v':cap?Math.min(1,taken/cap):0} as CSSProperties}>
          <span className="muted">{t('Taken home this month')}</span>
          <CountUp className="lv-sum" value={taken} format={nativeMoney}/>
          {cap>0&&<div className="lv-meter" role="img" aria-label={t('{n} percent of your limit',{n:percent(taken,cap)})}><i/></div>}
          <p>{!cap?t('Set your own monthly limit, and see how close you are.'):taken>cap?t('You have passed the {amount} you set yourself. The shop’s cash will feel it.',{amount:nativeMoney(cap)}):t('{amount} left before the limit you set yourself.',{amount:nativeMoney(cap-taken)})}</p>
          {limit===null?<button type="button" className="secondary lv-fit" onClick={()=>setLimit(cap?String(cap/10**(nativeDigits(currency))):'')}>{cap?t('Change the limit'):t('Set a limit')}</button>
            :<form className="lv-inline" onSubmit={async e=>{e.preventDefault();try{if(await act('/shop/home-limit',{home_limit_minor:limit.trim()?parseMinor(limit):0},{money:false,id:false}))setLimit(null);}catch(x){setError(problem(x));}}}><label>{t('Monthly limit')} ({currency})<input autoFocus inputMode="decimal" value={limit} onChange={e=>setLimit(e.target.value)}/></label><button disabled={busy}>{t('Save')}</button><button type="button" className="secondary" onClick={()=>setLimit(null)}>{t('Cancel')}</button></form>}
        </div>
        <form className="lv-take" onSubmit={e=>void takeHome(e)}>
          <h2>{t('Taking home now')}</h2>
          <AmountPad value={amountText} onChange={setAmount} disabled={busy}/>
          <button className="lv-main" disabled={busy||minor<=0}><Icon name="home"/>{minor>0?t('Take {amount} home',{amount:nativeMoney(minor)}):t('Take home')}</button>
          <small className="muted">{t('It is not a shop cost, so your profit stays true.')}</small>
        </form>
      </section>
      <section className="panel"><h2>{t('Taken home')}</h2><Entries rows={data.home.entries} empty={t('Nothing taken home yet.')} busy={busy} undo={undo}/></section>
    </>}
  </div>;
}
const nativeDigits=(currency:string)=>new Intl.NumberFormat('en',{style:'currency',currency}).resolvedOptions().maximumFractionDigits??2;

// ---------- goal boxes ----------

export function Goals(props:ShopProps){
  const {nativeMoney,parseMinor,currency}=useCurrency();
  const {data,error,setError,busy,act}=useShop(props);
  const voice=useVoice();
  const [id,setId]=useState('');const [amountText,setAmount]=useState('');
  const [adding,setAdding]=useState(false);const [closing,setClosing]=useState(false);
  const [name,setName]=useState('');const [target,setTarget]=useState('');const [weekly,setWeekly]=useState('');
  if(!data)return <Waiting error={error}/>;
  const goal=data.goals.find(g=>g.id===id)||data.goals[0];
  const m=data.money,spare=m.free_minor-m.reserve_minor,left=goal?goal.target_minor-goal.saved_minor:0;
  let minor=0;try{minor=amountText?parseMinor(amountText):0;}catch{/* still being typed */}
  const move=async(take_out:boolean)=>{if(goal&&minor>0&&await act(`/shop/goals/${goal.id}/move`,{amount_minor:minor,take_out},{money:false}))setAmount('');};
  async function add(e:FormEvent){
    e.preventDefault();
    try{
      const body={name:name.trim(),target_minor:parseMinor(target),weekly_minor:weekly.trim()?parseMinor(weekly):0};
      if(await act('/shop/goals',body,{money:false})){setAdding(false);setName('');setTarget('');setWeekly('');}
    }catch(x){setError(problem(x));}
  }
  return <div className="lv">
    <div className="lv-bar">
      <div><span className="muted">{t('Saved across your boxes')}</span><CountUp className="lv-sum" value={m.set_aside_minor} format={nativeMoney}/></div>
      <div className="lv-bar-act"><Listen voice={voice} text={t('Tap a box, then tap the notes you can spare. The box fills up.')}/><HowItWorks flow="goals"/><button type="button" className={data.goals.length?'secondary':undefined} onClick={()=>setAdding(true)}><Icon name="plus"/>{t('New box')}</button></div>
    </div>
    {error&&!adding&&<p className="error" role="alert">{error}</p>}{voice.ask}
    {m.free_minor<0&&m.set_aside_minor>0&&<p className="notice">{t('Your boxes hold {amount} more than the cash in your books. Take some out until they match.',{amount:nativeMoney(-m.free_minor)})}</p>}
    {goal?<>
      <div className="lv-boxes" role="group" aria-label={t('Goal boxes')}>{data.goals.map(g=>{const f=Math.min(1,g.saved_minor/g.target_minor);return <button key={g.id} type="button" className="lv-box" aria-pressed={g.id===goal.id} onClick={()=>{setId(g.id);setAmount('');}} style={{'--f':f} as CSSProperties}>
        <span className="lv-glass" aria-hidden="true"><i/><b>{percent(g.saved_minor,g.target_minor)}%</b></span><strong>{g.name}</strong><small>{nativeMoney(g.saved_minor)} / {nativeMoney(g.target_minor)}</small></button>;})}</div>
      <section className="lv-put panel">
        <div><h2>{left>0?t('Put into “{name}”',{name:goal.name}):t('“{name}” is full!',{name:goal.name})}</h2>
          <p className="muted">{left<=0?t('Take the money out when you buy it, or close the box.'):goal.full_on?t('At {amount} a week it fills by {date}.',{amount:nativeMoney(goal.weekly_minor),date:formatDate(goal.full_on)}):t('{amount} still to go.',{amount:nativeMoney(left)})}</p>
          <button type="button" className="link" onClick={()=>setClosing(true)}>{t('Close this box')}</button></div>
        <div><AmountPad value={amountText} onChange={setAmount} disabled={busy}/>
          <div className="lv-two"><button type="button" className="secondary" disabled={busy||minor<=0||minor>goal.saved_minor} onClick={()=>void move(true)}>{t('Take out')}</button><button type="button" disabled={busy||minor<=0||left<=0} onClick={()=>void move(false)}>{t('Put in')}</button></div></div>
      </section>
      <p className="lv-foot">{spare>0?t('You have {cash} free in hand, {spare} above your safe limit.',{cash:nativeMoney(m.free_minor),spare:nativeMoney(spare)}):t('Your free cash is at or below your safe limit. Better not to set more aside today.')}{spare>0&&m.first_shortfall_on&&' '+t('Cash runs short on {date}, so keep it small for now.',{date:formatDate(m.first_shortfall_on)})}</p>
    </>:<section className="panel lv-empty"><span className="lv-glass" style={{'--f':.35} as CSSProperties} aria-hidden="true"><i/></span><div><h2>{t('What are you saving for?')}</h2><p className="muted">{t('Eid stock, a new machine, a deposit: give it a box and fill it a few notes at a time.')}</p><button type="button" onClick={()=>setAdding(true)}><Icon name="plus"/>{t('Make the first box')}</button></div></section>}
    <Dialog open={adding} onClose={()=>setAdding(false)} title={t('New box')}><form onSubmit={e=>void add(e)}>
      <label>{t('What is it for?')}<input required autoFocus maxLength={60} value={name} onChange={e=>setName(e.target.value)} placeholder={t('For example: Eid stock')}/></label>
      <label>{t('How much do you need?')} ({currency})<input required inputMode="decimal" value={target} onChange={e=>setTarget(e.target.value)}/></label>
      <label>{t('How much can you put in each week? (optional)')}<input inputMode="decimal" value={weekly} onChange={e=>setWeekly(e.target.value)}/></label>
      {error&&<p className="error" role="alert">{error}</p>}
      <button className="lv-main" disabled={busy}>{t('Make the box')}</button></form></Dialog>
    <Dialog open={closing&&!!goal} onClose={()=>setClosing(false)} title={t('Close this box?')}>{goal&&<><p>{t('“{name}” goes away and its {amount} counts as free cash again. No money moves.',{name:goal.name,amount:nativeMoney(goal.saved_minor)})}</p>
      <div className="lv-two"><button type="button" className="secondary" onClick={()=>setClosing(false)}>{t('Keep it')}</button><button type="button" disabled={busy} onClick={async()=>{if(await act(`/shop/goals/${goal.id}/close`,{},{money:false,id:false})){setClosing(false);setId('');}}}>{t('Close the box')}</button></div></>}</Dialog>
  </div>;
}

// ---------- the shelf ----------

const ROLLS=10;
export function Stock(props:ShopProps){
  const {request,session,open}=props;
  const {nativeMoney,parseMinor,currency}=useCurrency();
  const {data,error,setError,busy,act}=useShop(props);
  const voice=useVoice();
  const [sheet,setSheet]=useState<{kind:'add'|'sell'|'more'|'refill'|'arrive';id:string}|null>(null);
  const [form,setForm]=useState<Record<string,string>>({});
  const [plan,setPlan]=useState<Refill|null>(null);
  const [recorded,setRecorded]=useState(false);
  const set=(key:string)=>(e:{target:{value:string}})=>setForm(f=>({...f,[key]:e.target.value}));
  const close=()=>{setSheet(null);setPlan(null);setError('');};
  const start=(kind:NonNullable<typeof sheet>['kind'],item?:Item)=>{
    setError('');setPlan(null);setRecorded(false);setSheet({kind,id:item?.id||''});
    const fill=item?Math.max(item.full_milli-item.left_milli,1000):0;
    setForm(kind==='sell'&&item?{quantity:'',amount:''}:kind==='more'&&item?{left:String(item.left_milli/1000)}:kind==='refill'?{quantity:String(fill/1000),due:addDays(todayIso(),7)}:kind==='arrive'&&item?.order?{quantity:String(item.order.quantity_milli/1000)}:{});
  };
  const refillId=sheet?.kind==='refill'?sheet.id:'';
  const quantity=form.quantity||'',due=form.due||'';
  // The answer follows the quantity and the day as they are typed.
  useEffect(()=>{
    if(!refillId||!quantity||!due)return;
    let live=true;
    const timer=window.setTimeout(()=>{
      let milli;try{milli=parseMilli(quantity);}catch{return;}
      if(milli>0)void request<Refill>(`/shop/items/${refillId}/refill?quantity_milli=${milli}&due_on=${due}`).then(r=>{if(live){setPlan(r);setError('');}}).catch(e=>{if(live){setPlan(null);setError(problem(e));}});
    },250);
    return()=>{live=false;window.clearTimeout(timer);};
  },[request,refillId,quantity,due,setError]);
  if(!data)return <Waiting error={error}/>;
  const item=data.items.find(x=>x.id===sheet?.id);
  const ordered=data.items.filter(x=>x.days_left!==null).sort((a,b)=>a.days_left!-b.days_left!);
  const worst=ordered[0];
  const save=(work:()=>Promise<boolean>)=>async(e?:FormEvent)=>{e?.preventDefault();try{if(await work())close();}catch(x){setError(problem(x));}};
  const price=(quantityText:string,x:Item)=>{try{return x.price_minor?Math.round(parseMilli(quantityText)*x.price_minor/1000):0;}catch{return 0;}};
  const suggested=item?price(quantity,item):0;
  const unit=(x:Item)=>x.unit||t('pieces');
  async function arrived(paid:boolean){
    if(!item?.order)return false;
    const bill=item.order.cash_id;
    if(!await act(`/shop/items/${item.id}/arrive`,{quantity_milli:parseMilli(quantity)},{money:!paid}))return false;
    if(!paid||!bill)return true;
    const {rows}=await request<{rows:{event_id:string;source_record_id:string;amount_minor:number}[]}>('/workspace/cash-corrections');
    const row=rows.find(r=>r.event_id===bill);
    return row?act('/workspace/cash-corrections',correction(session,bill,row.source_record_id,{amount_minor:row.amount_minor,direction:'outflow',status:'cleared',effective_on:todayIso()})):true;
  }
  return <div className="lv">
    <div className="lv-bar">
      {worst?<div><span className="muted">{t('Runs out first')}</span><b className="lv-sum">{worst.name}</b><span className={worst.days_left!<7?'bad':'muted'}>{t('{time} left',{time:daysLeft(worst.days_left!)})}</span></div>:<div><span className="muted">{t('Your shelf')}</span><b className="lv-sum">{t('Stock')}</b></div>}
      <div className="lv-bar-act"><Listen voice={voice} text={t('These are your shelves. When a shelf runs low, see if you can afford to refill it.')}/><HowItWorks flow="stock"/><button type="button" className={data.items.length?'secondary':undefined} onClick={()=>start('add')}><Icon name="plus"/>{t('Add an item')}</button></div>
    </div>
    {error&&!sheet&&<p className="error" role="alert">{error}</p>}{voice.ask}
    {data.items.length?<div className="lv-shelves">{data.items.map(x=>{const tight=x.days_left!==null&&x.days_left<7,f=x.full_milli?x.left_milli/x.full_milli:0;return <article key={x.id} className={'lv-shelf panel'+(tight?' tight':'')}>
      <header><h2>{x.name}</h2>{x.days_left!==null&&<b className={tight?'bad':undefined}>{daysLeft(x.days_left)}</b>}</header>
      <div className="lv-rolls" aria-hidden="true">{Array.from({length:ROLLS},(_,i)=><i key={i} style={{'--k':Math.max(0,Math.min(1,f*ROLLS-i))} as CSSProperties}/>)}</div>
      <p className="muted">{t('{left} {unit} left',{left:amount(x.left_milli),unit:unit(x)})}{x.pace_milli>0&&' · '+(x.measured?t('about {n} a day, from your sales',{n:amount(x.pace_milli)}):t('about {n} a day, your estimate',{n:amount(x.pace_milli)}))}</p>
      {x.order&&<p className="lv-ok">{t('{quantity} {unit} planned for {date}',{quantity:amount(x.order.quantity_milli),unit:unit(x),date:formatDate(x.order.due_on)})}</p>}
      <div className="lv-shelf-act"><button type="button" className="secondary" disabled={busy||!x.left_milli} onClick={()=>start('sell',x)}>{t('Sold some')}</button>
        {x.order?<button type="button" onClick={()=>start('arrive',x)}>{t('It arrived')}</button>:<button type="button" className={tight?undefined:'secondary'} onClick={()=>start('refill',x)}>{t('Can I refill?')}</button>}</div>
      <button type="button" className="link" onClick={()=>start('more',x)}>{t('Count again or remove')}</button>
    </article>;})}</div>
      :<section className="panel lv-empty"><div className="lv-rolls" aria-hidden="true">{[1,1,.8,.6,.3].map((k,i)=><i key={i} style={{'--k':k} as CSSProperties}/>)}</div><div><h2>{t('Put your first item on the shelf')}</h2><p className="muted">{t('Start with what sells most. You will see how many days it lasts and whether the month can carry a refill.')}</p><button type="button" onClick={()=>start('add')}><Icon name="plus"/>{t('Add an item')}</button></div></section>}

    <Dialog open={sheet?.kind==='add'} onClose={close} title={t('Add an item')}><form onSubmit={save(()=>act('/shop/items',{name:(form.name||'').trim(),unit:(form.unit||'').trim(),full_milli:parseMilli(form.full||''),left_milli:parseMilli(form.left||''),cost_minor:form.cost?.trim()?parseMinor(form.cost):0,price_minor:form.price?.trim()?parseMinor(form.price):0,per_day_milli:form.pace?.trim()?parseMilli(form.pace):0},{money:false}))}>
      <div className="form-grid"><label>{t('Item')}<input required autoFocus maxLength={60} value={form.name||''} onChange={set('name')}/></label><label>{t('Counted in')}<input maxLength={20} value={form.unit||''} onChange={set('unit')} placeholder={t('metres, kg, pieces')}/></label>
        <label>{t('On the shelf now')}<input required inputMode="decimal" value={form.left||''} onChange={set('left')}/></label><label>{t('A full shelf holds')}<input required inputMode="decimal" value={form.full||''} onChange={set('full')}/></label>
        <label>{t('You buy one for')} ({currency})<input inputMode="decimal" value={form.cost||''} onChange={set('cost')}/></label><label>{t('You sell one for')} ({currency})<input inputMode="decimal" value={form.price||''} onChange={set('price')}/></label>
        <label>{t('About how many sell in a day?')}<input inputMode="decimal" value={form.pace||''} onChange={set('pace')}/></label></div>
      <p className="muted small">{t('After a week of sales your real pace replaces your estimate.')}</p>
      {error&&<p className="error" role="alert">{error}</p>}<button className="lv-main" disabled={busy}>{t('Put it on the shelf')}</button></form></Dialog>

    <Dialog open={sheet?.kind==='sell'&&!!item} onClose={close} title={item?t('Sold: {name}',{name:item.name}):''}>{item&&<form onSubmit={save(()=>act(`/shop/items/${item.id}/sell`,{quantity_milli:parseMilli(quantity),amount_minor:recorded?0:form.amount?.trim()?parseMinor(form.amount):suggested},{money:!recorded}))}>
      <label>{t('How many?')} ({unit(item)})<input required autoFocus inputMode="decimal" value={quantity} onChange={set('quantity')}/></label>
      <div className="lv-notes plain">{[1,5,10,20].filter(n=>n*1000<=item.left_milli).map(n=><button key={n} type="button" className="secondary" onClick={()=>setForm(f=>({...f,quantity:String(n)}))}>{n.toLocaleString(locale())}</button>)}</div>
      <label className="check"><input type="checkbox" checked={recorded} onChange={e=>setRecorded(e.target.checked)}/><span>{t('I already recorded this money')}</span></label>
      {!recorded&&<label>{t('Money received')} ({currency})<input required={!suggested} inputMode="decimal" value={form.amount||''} onChange={set('amount')} placeholder={suggested?nativeMoney(suggested):''}/></label>}
      {!recorded&&suggested>0&&!form.amount&&<p className="muted small">{t('From your selling price: {amount}',{amount:nativeMoney(suggested)})}</p>}
      {error&&<p className="error" role="alert">{error}</p>}<button className="lv-main" disabled={busy}>{t('Save the sale')}</button></form>}</Dialog>

    <Dialog open={sheet?.kind==='refill'&&!!item} onClose={close} title={item?t('{name}: can you refill?',{name:item.name}):''}>{item&&<form className="lv-can" onSubmit={save(()=>act(`/shop/items/${item.id}/refill`,{quantity_milli:parseMilli(quantity),due_on:due}))}>
      <div className="form-grid"><label>{t('How many?')} ({unit(item)})<input required inputMode="decimal" value={quantity} onChange={set('quantity')}/></label><label>{t('When do you pay the supplier?')}<input required type="date" min={todayIso()} max={addDays(todayIso(),30)} value={due} onChange={set('due')}/></label></div>
      {!item.cost_minor?<p>{t('Add a buying price to this item first, so the bill can be worked out. Remove it and add it again with the price.')}</p>:plan&&<><dl><div><dt>{t('The bill')}</dt><dd>{nativeMoney(plan.bill_minor)}</dd></div><div><dt>{t('Lowest after that, {date}',{date:formatDate(plan.lowest_on)})}</dt><dd className={plan.fine?'pos':'bad'}>{nativeMoney(plan.lowest_minor)}</dd></div><div><dt>{t('Your safe limit')}</dt><dd>{nativeMoney(plan.reserve_minor)}</dd></div>{plan.set_aside_minor>0&&<div><dt>{t('Kept for your goal boxes')}</dt><dd>{nativeMoney(plan.set_aside_minor)}</dd></div>}</dl>
        <p className={plan.fine?'pos':'bad'} role="status">{plan.fine?t('Yes. No day falls below your safe limit.'):plan.short_before?t('Not yet. Close the cash gap first, then buy.'):t('This bill would take you below your safe limit. Buy less, or later.')}</p>
        {!plan.fine&&<button type="button" className="link" onClick={()=>open('Cash flow')}>{t('See how to close the gap')}</button>}</>}
      {error&&<p className="error" role="alert">{error}</p>}
      <div className="lv-two"><button type="button" className="secondary" onClick={close}>{t('Not now')}</button><button disabled={busy||!plan||!item.cost_minor}>{plan&&!plan.fine?t('Plan it anyway'):t('Plan it')}</button></div>
      <p className="muted small">{t('This adds the bill to your cash outlook. You place the order with your supplier yourself.')}</p></form>}</Dialog>

    <Dialog open={sheet?.kind==='arrive'&&!!item?.order} onClose={close} title={item?t('{name} arrived',{name:item.name}):''}>{item?.order&&<form onSubmit={save(()=>arrived(true))}>
      <label>{t('How many came?')} ({unit(item)})<input required inputMode="decimal" value={quantity} onChange={set('quantity')}/></label>
      <p className="muted">{t('Your supplier’s bill is planned for {date}.',{date:formatDate(item.order.due_on)})}</p>
      {error&&<p className="error" role="alert">{error}</p>}
      <div className="lv-two"><button type="button" className="secondary" disabled={busy} onClick={()=>void save(()=>arrived(false))()}>{t('I will pay later')}</button><button disabled={busy||!item.order.cash_id}>{t('I paid it today')}</button></div></form>}</Dialog>

    <Dialog open={sheet?.kind==='more'&&!!item} onClose={close} title={item?item.name:''}>{item&&<><form onSubmit={save(()=>act(`/shop/items/${item.id}/count`,{left_milli:parseMilli(form.left||'')},{money:false}))}>
      <label>{t('What you count on the shelf now')} ({unit(item)})<input required inputMode="decimal" value={form.left||''} onChange={set('left')}/></label>
      {error&&<p className="error" role="alert">{error}</p>}<button className="lv-main" disabled={busy}>{t('Save the count')}</button></form>
      <hr/><p className="muted">{t('Removing an item keeps its past sales in your books.')}</p><button type="button" className="secondary" disabled={busy} onClick={()=>void save(()=>act(`/shop/items/${item.id}/remove`,{},{money:false,id:false}))()}>{t('Remove from the shelf')}</button></>}</Dialog>
  </div>;
}

// ---------- the month as a story ----------

export function Story({request,revision,session,open}:ShopProps){
  const {nativeMoney}=useCurrency();
  const voice=useVoice();
  const [data,setData]=useState<StoryData|null>(null);const [error,setError]=useState('');
  const [month,setMonth]=useState('');const [i,setI]=useState(0);const [hold,setHold]=useState(false);
  useEffect(()=>{let live=true;void request<StoryData>('/shop/story'+(month?'?month='+month:'')).then(d=>{if(live){setData(d);setError('');}}).catch(e=>{if(live)setError(problem(e));});return()=>{live=false;};},[request,revision,month]);
  const slides=data?storySlides(data,nativeMoney,session.workspace_name||''):[];
  const count=slides.length,last=i>=count-1,playing=voice.playing;
  useEffect(()=>{
    if(!count||hold||last||playing||calm())return;
    const timer=window.setTimeout(()=>setI(x=>x+1),4800);return()=>window.clearTimeout(timer);
  },[i,hold,last,count,playing]);
  if(!data)return <Waiting error={error}/>;
  if(!data.months.length)return <section className="panel lv-empty"><div><h2>{t('Your first month is still being written')}</h2><p className="muted">{t('Add the money that comes in and goes out, and the month tells its own story here.')}</p><button type="button" onClick={()=>open('Data')}>{t('Add records')}</button></div></section>;
  const move=(n:number)=>setI(x=>Math.max(0,Math.min(count-1,x+n)));
  const slide=slides[Math.min(i,count-1)];
  return <div className="lv">
    <div className="lv-bar"><label className="lv-month">{t('Month')}<select value={data.month} onChange={e=>{setMonth(e.target.value);setI(0);}}>{data.months.slice().reverse().map(m=><option key={m} value={m}>{monthName(m)}</option>)}</select></label><div className="lv-bar-act"><Listen voice={voice} text={slides.map(s=>s.title+'. '+s.text).join('\n')}/></div></div>
    {voice.ask}
    <section className={'lv-story st-'+slide.key} aria-roledescription="carousel" aria-label={t('Your month')} tabIndex={0} onKeyDown={e=>{const rtl=document.documentElement.dir==='rtl';if(e.key==='ArrowRight')move(rtl?-1:1);if(e.key==='ArrowLeft')move(rtl?1:-1);}} onPointerDown={()=>setHold(true)} onPointerUp={()=>setHold(false)} onPointerLeave={()=>setHold(false)}>
      <div className="st-prog" aria-hidden="true">{slides.map((s,n)=><i key={s.key} className={n<i?'done':n===i?(hold||last||playing?'now held':'now'):''}/>)}</div>
      <div className="st-slide" key={slide.key+data.month} aria-live="polite"><div className="st-art" aria-hidden="true">{slide.art}</div><h2>{slide.title}</h2><p>{slide.text}</p>
        {last&&<div className="st-end"><button type="button" onClick={()=>open('Cash flow')}>{data.first_shortfall_on?t('See how to cross it'):t('Look ahead')}</button><button type="button" className="secondary" onClick={()=>setI(0)}>{t('Play again')}</button></div>}</div>
      <button type="button" className="st-tap l" onClick={()=>move(-1)} disabled={!i} aria-label={t('Back')}/>{!last&&<button type="button" className="st-tap r" onClick={()=>move(1)} aria-label={t('Next')}/>}
    </section>
  </div>;
}

function storySlides(d:StoryData,money:(n:number)=>string,shop:string):{key:string;title:string;text:string;art:ReactNode}[]{
  const top=Math.max(1,...d.bars.map(b=>b.came_in_minor));
  const change=d.previous_minor>0?Math.round((d.came_in_minor-d.previous_minor)/d.previous_minor*100):null;
  const name=monthName(d.month),named=shop&&shop!=='My workspace';
  const slides=[
    {key:'open',title:named?t('{month} at {shop}',{month:name,shop}):name,text:d.finished?t('Your whole month in a minute.'):t('This month so far, in a minute.'),art:<span className="st-coin">{d.month.slice(5).replace(/^0/,'')}</span>},
    {key:'in',title:t('{amount} came in',{amount:money(d.came_in_minor)}),text:change===null||!d.finished?t('Counted from the money you recorded.'):change>0?t('{n}% more than the month before.',{n:change}):change<0?t('{n}% less than the month before.',{n:-change}):t('The same as the month before.'),art:<span className="st-bars">{d.bars.map((b,n)=><i key={b.month} style={{'--h':b.came_in_minor/top,'--n':n} as CSSProperties}/>)}</span>},
  ];
  if(d.best)slides.push({key:'best',title:d.best.name,text:t('Your best seller: {quantity} {unit}, {amount}.',{quantity:amount(d.best.quantity_milli),unit:d.best.unit||t('pieces'),amount:money(d.best.amount_minor)}),art:<span className="st-roll"><i/><i/><i/></span>});
  if(d.came_in_minor>0)slides.push(d.kept_minor>=0
    ?{key:'kept',title:t('{amount} stayed with the shop',{amount:money(d.kept_minor)}),text:d.home_minor?t('After shop costs. You took {amount} of it home.',{amount:money(d.home_minor)}):t('After every cost you recorded.'),art:<span className="st-ring" style={{'--v':d.kept_minor/d.came_in_minor} as CSSProperties}><b>{percent(d.kept_minor,d.came_in_minor)}%</b></span>}
    :{key:'kept',title:t('{amount} more went out than came in',{amount:money(-d.kept_minor)}),text:t('Look at the biggest costs of the month before the next one.'),art:<span className="st-ring" style={{'--v':1} as CSSProperties}><Icon name="alert"/></span>});
  if(d.bills_paid)slides.push({key:'time',title:t('{n}% of bills on time',{n:percent(d.bills_on_time,d.bills_paid)}),text:t('{good} of {all} supplier bills. This habit is what makes your passport strong.',{good:d.bills_on_time,all:d.bills_paid}),art:<span className="st-ring" style={{'--v':d.bills_on_time/d.bills_paid} as CSSProperties}><Icon name="check"/></span>});
  slides.push(d.first_shortfall_on
    ?{key:'next',title:t('There is a drop ahead'),text:t('{date}. You saw it early, so you can cross it.',{date:formatDate(d.first_shortfall_on)}),art:<span className="st-gap"><i/><i/><em/></span>}
    :{key:'safe',title:t('The next 30 days are covered'),text:t('Cash stays above your safe limit.'),art:<span className="st-gap ok"><i/><i/><em/></span>});
  return slides;
}
