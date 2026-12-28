import {useEffect,useRef,useState,type FormEvent} from 'react';
import {useCurrency} from './Currency';
import {savedQuotes,statuses,warnings} from './Financing';
import {formatCount,formatDate,prettyVendor} from './format';
import {Icon} from './Icon';
import {t,T} from './i18n';
import {problem,type Request} from './MoneyChecks';
import type {LenderQuote,Session} from './types';
import './fin.css';

type Wait={source_id:string;pay_on:string;cost_minor:number|null};
type Buy={label:string;amount_minor:number;planned_on:string;can_wait_until:string|null};
type Ask={waits:Wait[];purchases:Buy[];quotes:LenderQuote[]};
type Kind='EARLY_COLLECTION'|'RESCHEDULE_PAYMENT'|'DEFER_STOCK'|'LENDER_QUOTE';
type Action={source_id:string;name?:string;note?:string;scheduled_on:string;move_to?:string;collect_by?:string;amount_minor:number};
type Option={needed?:boolean;id:string;type:Kind;label?:string;required_by:string|null;expected_effect_minor:number;cost_minor:number|null;residual_gap_minor:number;risk_notes:string[];actions:Action[];effective_annual_rate_bps?:number;fits?:boolean};
type View={kind:string;first_breach_on:string|null;peak_gap_minor:number;lowest_minor:number;supporting_record_ids:string[]};
type Found={as_of:string;reserve_minor:number;horizon_days:number;status:'READY'|'LIMITED_DATA'|'NO_NEED';gap_minor:number;first_breach_on:string|null;scenarios:View[];options:Option[];
  steps:{id:string;residual_gap_minor:number}[];gap_after_steps_minor:number;needed_from_lender_minor:number;usual_sales_may_cover_it:boolean;days_recorded:number;
  upcoming:{source_id:string;on:string;amount_minor:number;vendor_id:string|null;note:string}[];evidence_snapshot_id:string};
type Task={id:string;kind:string;due_on:string;name:string|null;note:string|null;amount_minor:number|null;move_to:string|null};

const VIEWS:Record<string,[string,string]>={
  ON_TIME:[T('If everyone pays on time'),T('Every customer pays on the day written in your books.')],
  REALISTIC:[T('When customers really pay'),T('Each customer pays as late as they usually do. This view decides the plan below.')],
  STRESS:[T('Only the sure payers'),T('Counts only customers who always pay on time.')],
  USUAL_TRADE:[T('With your usual sales'),T('Adds the sales and costs you usually have.')],
};
const TITLES:Record<Kind,string>={EARLY_COLLECTION:T('Ask customers to pay earlier'),RESCHEDULE_PAYMENT:T('Pay some bills later'),DEFER_STOCK:T('Buy it later'),LENDER_QUOTE:T('Borrow from {name}')};
const NOTES:Record<string,string>={...warnings,...statuses,
  CUSTOMER_MAY_REFUSE:T('A customer may say no. Ask before you count on it.'),COST_NOT_KNOWN:T('The cost is not known. Ask about a discount or a late fee.'),
  ASK_THE_SUPPLIER_FIRST:T('Ask the supplier first.'),STOCK_MAY_RUN_OUT:T('You may run out of stock while you wait.'),STILL_DUE_AFTER_30_DAYS:T('This money is still due after these 30 days.'),
  QUOTE_NOT_VERIFIED:T('You typed this offer in. Capzoryx has not checked it with the lender.'),OTHER_OPTIONS_ALREADY_CLOSE_THE_GAP:T('The other ways already close the gap.'),
  USUAL_SALES_MAY_COVER_IT:T('Your usual sales may cover this. If you can wait, wait before you borrow.'),NO_GAP_FOUND:T('No gap is written down for these 30 days.')};
const NAMELESS:Record<string,string>={collect_early:T('Collect {amount} early'),pay_later:T('Pay {amount} later')};
const TASKS:Record<string,string>={collect_early:T('Ask {name} for {amount}'),pay_later:T('Ask {name} to take {amount} later'),buy_later:T('Hold back the order: {name}, {amount}'),ask_lender:T('Talk to {name} about the loan')};
const plus=(day:string,n:number)=>{const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};

/** One gap, every way to close it, and only then a lender. It reads the books; the one thing it writes is the follow-up list the owner asks for. */
export function CashGap({request,session,openLoans,openSharing}:{request:Request;session:Session;openLoans:()=>void;openSharing:()=>void}){
  const {nativeMoney:money,parseMinor,currency}=useCurrency();
  const [ask,setAsk]=useState<Ask>(()=>({waits:[],purchases:[],quotes:savedQuotes(session).filter(q=>q.currency===currency)}));
  const [costs,setCosts]=useState<Record<string,string>>({});
  const [found,setFound]=useState<Found|null>(null);const sent=useRef<Ask>(ask);
  const [chosen,setChosen]=useState<Set<string>>(new Set());const [tasks,setTasks]=useState<Task[]>([]);
  const [buy,setBuy]=useState({label:'',amount:'',on:'',until:''});
  const [dirty,setDirty]=useState(false);const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [said,setSaid]=useState('');
  const change=(next:Partial<Ask>)=>{setAsk({...ask,...next});setDirty(true);setSaid('');};
  async function run(fn:()=>Promise<void>){if(busy)return;setBusy(true);setError('');setSaid('');try{await fn();}catch(e){setError(problem(e));}finally{setBusy(false);}}
  async function work(){
    const body={...ask,waits:ask.waits.map(w=>({...w,cost_minor:costs[w.source_id]?.trim()?parseMinor(costs[w.source_id]):null}))};
    const seen=await request<Found>('/capital/assess',body);
    sent.current=body;setFound(seen);setChosen(new Set(seen.steps.map(s=>s.id)));setDirty(false);
  }
  const reload=async()=>setTasks((await request<{tasks:Task[]}>('/capital/tasks')).tasks);
  useEffect(()=>{void run(async()=>{await Promise.all([work(),reload()]);});},[]);// eslint-disable-line react-hooks/exhaustive-deps
  function addBuy(e:FormEvent){
    e.preventDefault();setError('');
    try{const amount_minor=parseMinor(buy.amount);if(amount_minor<=0)throw new Error(t('Amount must be greater than zero.'));
      change({purchases:[...ask.purchases,{label:buy.label.trim(),amount_minor,planned_on:buy.on,can_wait_until:buy.until||null}]});setBuy({label:'',amount:'',on:'',until:''});}
    catch(x){setError(problem(x));}
  }
  const accept=()=>run(async()=>{
    if(!found)return;
    const done=await request<{tasks:Task[]}>('/capital/accept',{request:sent.current,evidence_snapshot_id:found.evidence_snapshot_id,options:[...chosen]});
    await reload();setSaid(t('Added to your follow-ups: {n}. Nothing was sent, paid or borrowed.',{n:formatCount(done.tasks.length)}));
  });
  const close=(id:string,status:'done'|'dismissed')=>run(async()=>{await request('/copilot/tasks/'+id,{status});await reload();});
  // A supplier is stored as an id; customers and the owner's own words are shown as they were written.
  const named=(name:string|null|undefined,supplier:boolean,note?:string|null)=>name?(supplier?prettyVendor(name):name):note||t(supplier?T('Planned payment'):T('Expected money'));
  const taskText=(x:Task)=>t((!x.name&&NAMELESS[x.kind])||(TASKS[x.kind]??x.kind),{name:named(x.name,x.kind==='pay_later'),amount:x.amount_minor===null?'':money(x.amount_minor)});
  if(!found)return <section className="panel" id="cash-gap"><h2>{t('Close a cash gap')}</h2>{error?<p className="error" role="alert">{error}</p>:<p role="status">{t('Loading…')}</p>}</section>;
  const last=plus(found.as_of,365),none=!found.gap_minor;
  const step=(id:string)=>found.steps.findIndex(s=>s.id===id);
  return <section className="panel cash-gap" id="cash-gap" aria-labelledby="cash-gap-title" aria-busy={busy}>
    <h2 id="cash-gap-title">{t('Close a cash gap')}</h2>
    <p className="muted fin-note">{t('See what is missing, by when, and every way to cover it. The ways that need no loan come first.')}</p>
    <p className={none&&found.status!=='LIMITED_DATA'?'success':'notice'}><strong>{none?t('Nothing is missing in the next {n} days.',{n:formatCount(found.horizon_days)}):t('You could be {amount} short, first on {date}.',{amount:money(found.gap_minor),date:formatDate(found.first_breach_on!)})}</strong>{' '}
      {none?found.status==='LIMITED_DATA'?t('You have only {n} days of records, so there may be costs that are not written down yet.',{n:formatCount(found.days_recorded)}):found.reserve_minor?t('What is written down keeps you above your reserve of {amount}.',{amount:money(found.reserve_minor)}):t('What is written down keeps your cash above zero.')
        :found.usual_sales_may_cover_it?t('This counts only what is written down. Your usual sales may cover it.'):found.reserve_minor?t('This is below your reserve of {amount}.',{amount:money(found.reserve_minor)}):t('Your cash would run out.')}</p>
    <dl className="fin-dl gap-views">{found.scenarios.map(v=>{const [name,why]=VIEWS[v.kind]??[v.kind,''];return <div key={v.kind}><dt><b>{t(name)}</b><small>{t(why)}</small></dt><dd className={v.peak_gap_minor?'negative':undefined}>{v.peak_gap_minor?t('{amount} short',{amount:money(v.peak_gap_minor)}):t('No gap')}{v.first_breach_on&&<small>{formatDate(v.first_breach_on)}</small>}</dd></div>;})}</dl>

    <h3>{t('What could wait?')}</h3>
    {found.upcoming.length?<details className="how-it-works"><summary>{t('Payments in the next 30 days')} ({formatCount(found.upcoming.length)}){!!ask.waits.length&&' · '+t('{n} can wait',{n:formatCount(ask.waits.length)})}</summary>
      <ul className="gap-waits">{found.upcoming.map(p=>{const w=ask.waits.find(x=>x.source_id===p.source_id);
        return <li key={p.source_id}><label className="check"><input type="checkbox" disabled={busy||!w&&ask.waits.length>=20} checked={!!w} onChange={e=>change({waits:e.target.checked?[...ask.waits,{source_id:p.source_id,pay_on:plus(p.on,30),cost_minor:null}]:ask.waits.filter(x=>x!==w)})}/>
          <span><strong>{named(p.vendor_id,true,p.note)} · {money(p.amount_minor)}</strong><small>{formatDate(p.on)}</small></span></label>
          {w&&<div className="fin-three"><label>{t('Pay it on')}<input type="date" required min={plus(p.on,1)} max={last} value={w.pay_on} onChange={e=>change({waits:ask.waits.map(x=>x===w?{...x,pay_on:e.target.value}:x)})}/></label>
            <label>{t('Extra cost ({currency})',{currency})}<input inputMode="decimal" placeholder={t('If known')} value={costs[p.source_id]??''} onChange={e=>{setCosts({...costs,[p.source_id]:e.target.value});setDirty(true);}}/></label></div>}</li>;})}</ul></details>
      :<p className="muted">{t('No payment is written down for the next 30 days.')}</p>}
    <details className="how-it-works"><summary>{t('Something you plan to buy')}{!!ask.purchases.length&&` (${formatCount(ask.purchases.length)})`}</summary>
      {!!ask.purchases.length&&<ul className="people">{ask.purchases.map((p,n)=><li key={n}><div><strong>{p.label} · {money(p.amount_minor)}</strong><small>{formatDate(p.planned_on)}{p.can_wait_until&&' → '+formatDate(p.can_wait_until)}</small></div><button type="button" className="secondary small" onClick={()=>change({purchases:ask.purchases.filter((_,i)=>i!==n)})}>{t('Remove')}</button></li>)}</ul>}
      <form onSubmit={addBuy}><div className="form-grid"><label>{t('What will you buy?')}<input required maxLength={80} value={buy.label} onChange={e=>setBuy({...buy,label:e.target.value})}/></label>
        <label>{t('Amount ({currency})',{currency})}<input required inputMode="decimal" value={buy.amount} onChange={e=>setBuy({...buy,amount:e.target.value})}/></label>
        <label>{t('Planned for')}<input type="date" required min={found.as_of} max={last} value={buy.on} onChange={e=>setBuy({...buy,on:e.target.value})}/></label>
        <label>{t('Could wait until (optional)')}<input type="date" min={buy.on?plus(buy.on,1):plus(found.as_of,1)} max={last} value={buy.until} onChange={e=>setBuy({...buy,until:e.target.value})}/></label></div>
        <button className="secondary" disabled={ask.purchases.length>=10}>{t('Add')}</button></form></details>
    <p className="muted">{ask.quotes.length?t('Loan offers compared here from the Loans page: {n}.',{n:formatCount(ask.quotes.length)}):t('No loan offers yet. Add one on the Loans page to compare it here.')} <button type="button" className="link" onClick={openLoans}>{t('Open Loans')}</button></p>
    <div className="actions"><button type="button" className={dirty?undefined:'secondary'} disabled={busy} onClick={()=>void run(work)}>{busy?t('Working it out…'):t('Compare again')}</button>{dirty&&<small role="status">{t('You changed something. Compare again to see the new answer.')}</small>}</div>

    {!!found.options.length&&<><h3>{t('Ways to cover it')}</h3>
      <ul className="fin-cards">{found.options.map(o=>{const at=step(o.id),free=o.type!=='LENDER_QUOTE';
        return <li className="fin-card" key={o.id} data-best={at===0}>
          <h4>{t(TITLES[o.type],{name:o.label??''})} {at>=0&&<span className="pill">{t('Step {n}',{n:formatCount(at+1)})}</span>}</h4>
          {!none&&<strong>{o.needed===false?t('Not needed'):t('Covers {amount}',{amount:money(o.expected_effect_minor)})}</strong>}
          <dl className="fin-dl">{!none&&o.needed!==false&&<div><dt>{free?t('Still missing with this alone'):t('Still missing after this loan')}</dt><dd>{money(o.residual_gap_minor)}</dd></div>}
            <div><dt>{t('What it costs')}</dt><dd>{o.cost_minor===null?t('Not known'):money(o.cost_minor)}</dd></div>
            {o.effective_annual_rate_bps!==undefined&&<div><dt>{t('True yearly cost')}</dt><dd>{(o.effective_annual_rate_bps/100).toFixed(1)}%</dd></div>}
            {o.required_by&&<div><dt>{t('Needed by')}</dt><dd>{formatDate(o.required_by)}</dd></div>}</dl>
          {!!o.actions.length&&<ul>{o.actions.map(a=><li key={a.source_id}>{named(a.name,o.type==='RESCHEDULE_PAYMENT',a.note)} · {money(a.amount_minor)} <small className="muted">{formatDate(a.scheduled_on)} → {formatDate(a.move_to??a.collect_by??a.scheduled_on)}</small></li>)}</ul>}
          <ul className="gap-notes">{o.risk_notes.filter(n=>n!=='FITS_CASH_FLOW').map(n=><li key={n}>{t(NOTES[n]??n)}</li>)}</ul>
          {!none&&o.needed!==false&&<label className="check"><input type="checkbox" disabled={busy||dirty} checked={chosen.has(o.id)} onChange={e=>{const next=new Set(chosen);if(e.target.checked)next.add(o.id);else next.delete(o.id);setChosen(next);}}/>{t('Put this on my list')}</label>}</li>;})}</ul></>}
    {!none&&!!found.steps.length&&<><h3>{t('In this order')}</h3><ol className="fin-list">{found.steps.map(s=>{const o=found.options.find(x=>x.id===s.id)!;return <li key={s.id}>{t(TITLES[o.type],{name:o.label??''})}: {s.residual_gap_minor?t('{amount} still missing',{amount:money(s.residual_gap_minor)}):t('nothing missing after this')}</li>;})}</ol></>}
    {!none&&!found.options.length&&<p className="notice">{t('No customer owes money that would arrive in time. Mark a payment that can wait, or add a loan offer.')}</p>}
    {!none&&!!found.gap_after_steps_minor&&!!found.options.length&&<p className="notice">{t('Even with all of these, {amount} is still missing. Mark another payment that can wait, or add a loan offer.',{amount:money(found.gap_after_steps_minor)})}</p>}
    {!none&&!!found.options.length&&<div className="actions"><button type="button" disabled={busy||dirty||!chosen.size} onClick={()=>void accept()}>{t('Add to my follow-ups ({n})',{n:formatCount(chosen.size)})}</button>
      {!!found.needed_from_lender_minor&&<button type="button" className="secondary" onClick={openSharing}><Icon name="send"/>{t('Share my books with a lender')}</button>}</div>}
    <div role="status">{said&&<p className="success">{said}</p>}</div>{error&&<p className="error" role="alert">{error}</p>}
    {!!tasks.length&&<><h3 id="gap-tasks">{t('Your follow-ups')}</h3><ul className="people">{tasks.map(x=><li key={x.id}><div><strong>{taskText(x)}</strong><small>{x.note&&x.note+' · '}{t('By {date}',{date:formatDate(x.due_on)})}{x.move_to&&' · '+t('new date {date}',{date:formatDate(x.move_to)})}</small></div>
      <div className="actions"><button type="button" className="small" disabled={busy} onClick={()=>void close(x.id,'done')}>{t('Done')}</button><button type="button" className="secondary small" disabled={busy} onClick={()=>void close(x.id,'dismissed')}>{t('Remove')}</button></div></li>)}</ul></>}
    <details className="how-it-works"><summary>{t('Where these figures come from')}</summary>
      <p>{t('Cash today, plus money customers owe on the day they usually pay, less every payment written down. The gap is the lowest day against your reserve.')}</p>
      <dl className="fin-dl"><div><dt>{t('Books as of')}</dt><dd>{formatDate(found.as_of)}</dd></div><div><dt>{t('Your reserve')}</dt><dd>{money(found.reserve_minor)}</dd></div>
        <div><dt>{t('Records behind the gap')}</dt><dd>{formatCount(found.scenarios.find(s=>s.kind==='REALISTIC')?.supporting_record_ids.length??0)}</dd></div><div><dt>{t('Evidence number')}</dt><dd><code>{found.evidence_snapshot_id.slice(0,12)}</code></dd></div></dl>
      <p className="muted small">{t('The same books and the same answers always give the same evidence number. No AI works out these figures. Capzoryx sends no message, moves no money and applies for no loan.')}</p></details>
  </section>;
}
