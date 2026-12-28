import {useEffect,useRef,useState,type FormEvent,type ReactNode} from 'react';
import {apiFetch} from './apiBase';
import {currencyDigits} from './api';
import {plainAmount} from './digits';
import {formatDate,formatTime} from './format';
import {Brand} from './Logo';
import {LanguagePicker,t,T,useI18n} from './i18n';
import {CREDIT_CHECKS as CHECKS,instalment,judge,largestLoan,lastRecordAge,loanResult,sampleShops,STALE_DAYS,toImprove,type Loan,type Report,type Verdict} from './lenderDesk';

/** A typed figure, in English or Bangla digits, with or without commas. */
const num=(v:string)=>{const x=plainAmount(v);return /^\d+(\.\d+)?$/.test(x)?Number(x):NaN;};

/* The page a loan officer opens. Each owner's key sits after the # in the link, so it never reaches a server log; it is taken out
   of the address bar at once and kept only in this tab's memory, unless the officer asks this computer to remember the list. */
type Shop={id:string;name:string;key?:string;report?:Report;error?:string};
const KEY=/^czl_[A-Za-z0-9_-]{43}$/;
const BANDS:Record<string,string>={A:T('Passes every check'),B:T('Passes four of five checks'),C:T('Passes two or three of five checks'),D:T('Passes one check or none'),N:T('Fewer than three full months of records, so no band yet')};

// React may throw a first render away while the language file loads, so the address is only read here and cleared after mounting.
function readKey(){try{const key=decodeURIComponent(location.hash.slice(1));return KEY.test(key)?key:'';}catch{return '';}}

const VERDICTS:Record<Verdict,[string,string]>={
  fits:[T('Fits'),T('The instalment is inside the safe amount, at least four of five checks pass, and nothing warns against it.')],
  look:[T('Look closer'),T('The average month covers the instalment, but there is less room, a failed check, or a warning such as cash running short soon.')],
  no:[T('Too big'),T('What is left in an average month does not cover this instalment.')],
  early:[T('Too early'),T('Fewer than three full months of records. Ask for bank statements, or look again later.')],
  unknown:[T('Not shown'),T('The owner did not share the credit summary, or keeps books in another currency.')]};
const ORDER=Object.keys(VERDICTS) as Verdict[];
const SAVED='capzoryx-lender-desk';
const readSaved=():Shop[]=>{try{const list=JSON.parse(localStorage.getItem(SAVED)||'[]') as {key:string;name:string}[];return list.filter(x=>KEY.test(x.key)).slice(0,MOST).map(x=>({id:x.key,key:x.key,name:String(x.name).slice(0,60)}));}catch{return[];}};
const MOST=50;
const madeUp=():Shop[]=>sampleShops().map((s,i)=>({id:'sample-'+i,...s}));
async function load(key:string):Promise<Report>{
  const r=await apiFetch('/api/lender/v1/profile',{credentials:'omit',cache:'no-store',headers:{Authorization:'Bearer '+key},signal:AbortSignal.timeout(60000)}).catch(()=>null);
  if(r?.status===401)throw Error(t('This key does not work. It may have ended, or the owner stopped it. Ask the owner for a new link.'));
  if(!r?.ok)throw Error(r?.status===429?t('Too many requests. Wait a minute and try again.'):t('The report could not be loaded. Please try again.'));
  return await r.json() as Report;
}
const currencyOf=(r:Report)=>(r.credit_profile||r.monthly_cash_flow||r.obligations||r.verification)?.currency??'BDT';

/** A signed-in organisation's desk: its shops come from the server, so there are no keys to paste or keep. */
export type OrganisationDesk={shops:{id:string;name:string}[];load:(id:string)=>Promise<Report>;label:(id:string)=>string;control:(id:string)=>ReactNode;bar:ReactNode;head:ReactNode;foot:ReactNode};

export default function LenderView({organisation:org}:{organisation?:OrganisationDesk}){
  const {code}=useI18n();
  // /lender#sample opens the made-up desk, for anyone who wants to see it without a key.
  const [demo]=useState(()=>!org&&location.hash==='#sample');const [first]=useState(()=>org?'':readKey());
  useEffect(()=>{if(location.hash)history.replaceState(null,'',location.pathname);},[]);
  const [shops,setShops]=useState<Shop[]>(()=>{if(org)return org.shops.map(({id,name})=>({id,name}));if(demo)return madeUp();const saved=readSaved();return first&&!saved.some(s=>s.key===first)?[{id:first,key:first,name:t('Shop {n}',{n:saved.length+1})},...saved]:saved;});
  const [open,setOpen]=useState(first);const [sample,setSample]=useState(demo);
  const [keep,setKeep]=useState(()=>readSaved().length>0);
  const [typed,setTyped]=useState('');const [name,setName]=useState('');const [error,setError]=useState('');
  const [amount,setAmount]=useState('200000');const [rate,setRate]=useState('14');const [months,setMonths]=useState('12');
  const [only,setOnly]=useState<Verdict|''>('');
  const asked=useRef(new Set<string>()),top=useRef<HTMLHeadingElement>(null);
  useEffect(()=>{
    for(const s of shops)if((s.key||org)&&!asked.current.has(s.id)){
      asked.current.add(s.id);
      (org?org.load(s.id):load(s.key!)).then(report=>setShops(all=>all.map(x=>x.id===s.id?{...x,report,error:undefined}:x)),(e:Error)=>setShops(all=>all.map(x=>x.id===s.id?{...x,error:e.message}:x)));
    }
  },[shops]);
  useEffect(()=>{try{const mine=shops.filter(s=>s.key);if(sample||org)return;if(keep&&mine.length)localStorage.setItem(SAVED,JSON.stringify(mine.map(s=>({key:s.key,name:s.name}))));else localStorage.removeItem(SAVED);}catch{/* the list still works in this tab */}},[keep,shops,sample,org]);
  function add(e:FormEvent){
    e.preventDefault();const key=typed.trim().replace(/^.*#/,'');
    if(!KEY.test(key)){setError(t('That is not a Capzoryx lender key. It starts with czl_.'));return;}
    const mine=sample?[]:shops;
    if(mine.length>=MOST){setError(t('This list holds {n} shops. Remove one first.',{n:MOST}));return;}
    setError('');setTyped('');setName('');setOnly('');
    if(!mine.some(s=>s.key===key))setShops([...mine,{id:key,key,name:name.trim().slice(0,60)||t('Shop {n}',{n:mine.length+1})}]);
    setSample(false);
  }
  const show=(id:string)=>{setOpen(id);requestAnimationFrame(()=>{scrollTo({top:0,behavior:'instant'});top.current?.focus({preventScroll:true});});};
  const forget=(s:Shop)=>{asked.current.delete(s.id);setShops(all=>all.filter(x=>x.id!==s.id));if(open===s.id)setOpen('');};

  const loan:Loan={principal_minor:Math.round(num(amount)*100),rate:num(rate),months:num(months)};
  const valid=loan.principal_minor>=100000&&loan.principal_minor<=100000000000&&loan.rate<=100&&Number.isInteger(loan.months)&&loan.months>=1&&loan.months<=120;
  const each=valid?instalment(loan):0;
  const money=(minor:number|null,currency='BDT')=>minor===null?'—':new Intl.NumberFormat(code==='en'?'en-IN':code,{style:'currency',currency,maximumFractionDigits:0}).format(minor/10**currencyDigits(currency));
  const times=(n:number)=>new Intl.NumberFormat(code,{maximumFractionDigits:1}).format(n);
  const rows=shops.map(shop=>({shop,result:shop.report&&valid?judge(shop.report,each):null})).sort((a,b)=>(a.result?ORDER.indexOf(a.result.verdict):9)-(b.result?ORDER.indexOf(b.result.verdict):9)||(b.result?.cover??0)-(a.result?.cover??0));
  const count=(v:Verdict)=>rows.filter(r=>r.result?.verdict===v).length;
  // A changed loan or removed shop can leave the active filter with no button to clear it.
  const filter=only&&count(only)?only:'';
  useEffect(()=>{if(only&&!filter)setOnly('');},[only,filter]);
  const shown=rows.filter(r=>!filter||r.result?.verdict===filter),current=shops.find(s=>s.id===open);
  const tag=(v:Verdict)=><b className="desk-tag" data-verdict={v}>{t(VERDICTS[v][0])}</b>;

  const loanForm=<form className="desk-loan" onSubmit={e=>e.preventDefault()}>
    <label>{t('Loan amount (BDT)')}<input inputMode="numeric" value={amount} onChange={e=>setAmount(e.target.value)}/></label>
    <label>{t('Yearly interest (%)')}<input inputMode="decimal" value={rate} onChange={e=>setRate(e.target.value)}/></label>
    <label>{t('Months to repay')}<input inputMode="numeric" value={months} onChange={e=>setMonths(e.target.value)}/></label>
    <p role="status">{valid?<><span>{t('Instalment each month')}</span><strong>{money(each)}</strong></>:<span className="negative">{t('Enter an amount from 1,000, a rate up to 100 and 1 to 120 months.')}</span>}</p></form>;
  const addForm=<form className="desk-add" onSubmit={add}>
    <label>{t('Link or key from the owner')}<input value={typed} onChange={e=>setTyped(e.target.value)} placeholder="czl_…" autoComplete="off" spellCheck={false} required/></label>
    <label>{t('Shop name, for your list')}<input value={name} onChange={e=>setName(e.target.value)} maxLength={60} autoComplete="off"/></label>
    <button>{t('Add shop')}</button></form>;

  return <main className={'lender-page'+(current?'':' lender-desk')}>
    <header><Brand/><div className="partner-bar"><LanguagePicker compact id="lender-language"/>{org?.bar??<a className="button secondary small" href="/partner">{t('Organisation sign-in')}</a>}</div></header>
    {current?<>
      <section className="panel"><h1 ref={top} tabIndex={-1}>{current.name}</h1>
        {current.report?<p className="muted">{t('Credit view')} · {t('Access ends {date}',{date:formatTime(current.report.access_expires_at)})}</p>:current.error?<p className="error" role="alert">{current.error}</p>:<p role="status">{t('Opening the report…')}</p>}
        {sample&&<p className="notice">{t('Sample shop with made-up figures.')}</p>}
        <div className="actions lender-print"><button type="button" onClick={()=>show('')}>{t('All shops ({n})',{n:times(shops.length)})}</button>{current.report&&<button type="button" className="secondary" onClick={()=>window.print()}>{t('Print or save PDF')}</button>}{!sample&&!org&&<button type="button" className="secondary" onClick={()=>forget(current)}>{t('Remove from list')}</button>}</div>{org?.control(current.id)}</section>
      {current.report&&<>
        <section className="panel"><h2>{t('Can this shop carry the loan?')}</h2>{loanForm}{valid&&(()=>{const j=judge(current.report!,each),c=current.report!.credit_profile;return <div className="desk-answer">{tag(j.verdict)}<div><p>{t(VERDICTS[j.verdict][1])}</p>
          <dl className="lender-figures">{j.cover!==null&&<div><dt>{t('Monthly surplus against the instalment')}</dt><dd className={j.cover<1?'negative':undefined}>{j.cover?t('{n} times',{n:times(j.cover)}):t('Nothing left over')}</dd></div>}
            {j.seen>0&&<div><dt>{t('Full months whose surplus covered it')}</dt><dd>{t('{n} of {total}',{n:times(j.covered),total:times(j.seen)})}</dd></div>}
            {c?.currency==='BDT'&&c.suggested_max_instalment_minor!==null&&<div><dt>{t('Largest loan inside the safe instalment')}</dt><dd>{money(largestLoan(c.suggested_max_instalment_minor,loan.rate,loan.months))}</dd></div>}</dl></div></div>;})()}</section>
        <ReportPanels report={current.report} code={code}/></>}
    </>:<>
      {org?.head}
      {!org&&<section className="panel"><h1 ref={top} tabIndex={-1}>{t('Lender desk')}</h1>
        <p>{t('Shop owners send you a link to a read-only summary of their cash records. Put the links here to see which shop can carry a loan, side by side.')}</p>
        {addForm}{error&&<p className="error" role="alert">{error}</p>}
        {sample?<p className="notice">{t('These six shops are made up, to show how the desk works. Add a real link to start your own list.')} <button type="button" className="link" onClick={()=>{setSample(false);setShops(readSaved());setOnly('');}}>{t('Close the sample')}</button></p>
          :!shops.length&&<p><button type="button" className="secondary" onClick={()=>{setSample(true);setOnly('');setShops(madeUp());}}>{t('Open a sample desk')}</button></p>}
        {!sample&&!!shops.length&&<label className="check"><input type="checkbox" checked={keep} onChange={e=>setKeep(e.target.checked)}/><span>{t('Remember this list on this computer. Leave it off on a shared computer.')}</span></label>}</section>}
      {org&&!shops.length&&<section className="panel"><h2>{t('No shop has shared its summary yet')}</h2><p className="muted">{t('Send your request link to a shop owner. This page shows the shop once they agree.')}</p></section>}
      {!!shops.length&&<section className="panel"><h2>{t('Which shops can carry this loan?')}</h2>{loanForm}
        <div className="desk-counts" role="group" aria-label={t('Show only')}>{ORDER.filter(v=>count(v)).map(v=><button type="button" key={v} className="secondary" data-verdict={v} aria-pressed={filter===v} title={t(VERDICTS[v][1])} onClick={()=>setOnly(filter===v?'':v)}><strong>{times(count(v))}</strong>{t(VERDICTS[v][0])}</button>)}</div>
        <div className="table-wrap"><table className="phone-cards desk-table"><caption className="sr-only">{t('Shops that shared their summary')}</caption>
          <thead><tr><th>{t('Shop')}</th><th>{t('Answer')}</th><th>{t('Band')}</th><th>{t('Left over a month')}</th><th>{t('Safe instalment')}</th><th>{t('Largest loan')}</th><th><span className="sr-only">{t('Report')}</span></th></tr></thead>
          <tbody>{shown.map(({shop:s,result:j})=>{const c=s.report?.credit_profile,cur=s.report?currencyOf(s.report):'BDT',age=s.report?lastRecordAge(s.report):null,safe=c?.suggested_max_instalment_minor??null;
            return <tr key={s.id}><td><strong>{s.name}</strong>{org&&<small>{org.label(s.id)}</small>}{s.error?<small className="negative">{s.error}</small>:!s.report?<small>{t('Loading…')}</small>:age!==null&&age>STALE_DAYS?<small className="negative">{t('No entry for {n} days',{n:times(age)})}</small>:c?.forecast_30d.first_shortfall_on?<small className="negative">{t('Cash may run short on {date}',{date:formatDate(c.forecast_30d.first_shortfall_on)})}</small>:<small>{t('Records up to {date}',{date:formatDate((c||s.report.monthly_cash_flow||s.report.obligations||s.report.verification)!.as_of)})}</small>}</td>
              <td data-label={t('Answer')}>{j?<>{tag(j.verdict)}{j.cover!==null&&<small>{j.cover?t('{n} times the instalment',{n:times(j.cover)}):t('Nothing left over')}</small>}</>:'—'}</td>
              <td data-label={t('Band')}>{c?<b title={t(BANDS[c.band]??'')}>{c.band}</b>:'—'}</td>
              <td data-label={t('Left over a month')} className={c&&c.average_monthly_surplus_minor<0?'negative':undefined}>{c?.full_months?money(c.average_monthly_surplus_minor,cur):'—'}</td>
              <td data-label={t('Safe instalment')}>{money(safe,cur)}</td>
              <td data-label={t('Largest loan')}>{safe!==null&&cur==='BDT'&&valid?money(largestLoan(safe,loan.rate,loan.months)):'—'}</td>
              <td>{s.report?<button type="button" className="secondary small" onClick={()=>show(s.id)} aria-label={t('Open the report of {name}',{name:s.name})}>{t('Open report')}</button>:!org&&<button type="button" className="secondary small" onClick={()=>forget(s)}>{t('Remove')}</button>}</td></tr>;})}</tbody></table></div>
        <details><summary>{t('How the answers are worked out')}</summary><ul>{ORDER.map(v=><li key={v}><b>{t(VERDICTS[v][0])}:</b> {t(VERDICTS[v][1])}</li>)}</ul>
          <p className="small muted">{t('The safe instalment is 40% of the average monthly surplus over the full months on record. The loan is repaid in equal monthly instalments on a reducing balance.')}</p></details>
        {valid&&<LoanSum loan={loan} fits={count('fits')} money={money}/>}
        <p className="small muted lender-note">{t('This desk sorts shops for a first look. It is not a credit score or a lending decision. Compare with bank statements and your own checks before you lend.')}</p></section>}
      {org?.foot}
    </>}
  </main>;
}

/** Is a loan this small worth making? The lender types its own costs; nothing is filled in for them. */
function LoanSum({loan,fits,money}:{loan:Loan;fits:number;money:(minor:number)=>string}){
  const {code}=useI18n();const [funds,setFunds]=useState('');const [cost,setCost]=useState('');const [loss,setLoss]=useState('');
  const values={funds:num(funds),cost_minor:Math.round(num(cost)*100),loss:num(loss)};
  const ok=values.funds<=100&&values.loss<=100&&values.cost_minor<=1e11,r=ok?loanResult(loan,values):null;
  const row=(label:string,minor:number)=><div><dt>{label}</dt><dd className={minor<0?'negative':undefined}>{money(minor)}</dd></div>;
  return <details className="desk-sum"><summary>{t('What would one such loan leave us?')}</summary><p className="small muted">{t('Type your own figures. Capzoryx does not know them and does not guess.')}</p>
    <div className="desk-loan"><label>{t('Your cost of money (% a year)')}<input inputMode="decimal" value={funds} onChange={e=>setFunds(e.target.value)}/></label>
      <label>{t('Cost to check and serve one loan (BDT)')}<input inputMode="decimal" value={cost} onChange={e=>setCost(e.target.value)}/></label>
      <label>{t('Money you expect to lose (% of the loan)')}<input inputMode="decimal" value={loss} onChange={e=>setLoss(e.target.value)}/></label></div>
    {r&&<><dl className="lender-figures">{row(t('Interest you earn'),r.interest_minor)}{row(t('Cost of the money'),-r.funds_minor)}{row(t('Checking and serving'),-r.cost_minor)}{row(t('Expected loss'),-r.loss_minor)}{row(t('Left from one loan'),r.left_minor)}{fits>0&&row(t('Left from the {n} shops that fit',{n:new Intl.NumberFormat(code).format(fits)}),r.left_minor*fits)}</dl>
      <p>{r.break_even_loss>0?t('It stops paying when more than {pct}% of the loan is lost.',{pct:new Intl.NumberFormat(code,{maximumFractionDigits:1}).format(r.break_even_loss)}):t('It loses money even if every shop repays.')}</p></>}</details>;
}

function ReportPanels({report,code}:{report:Report;code:string}){
  const any=report.credit_profile||report.monthly_cash_flow||report.obligations||report.verification;
  if(!any)return null;
  const money=(minor:number|null)=>minor===null?'—':new Intl.NumberFormat(code==='en'?'en-IN':code,{style:'currency',currency:any.currency,maximumFractionDigits:0}).format(minor/10**currencyDigits(any.currency));
  const c=report.credit_profile,o=report.obligations,v=report.verification,m=report.monthly_cash_flow;
  // With no full month on record, a failed history check means "cannot tell yet", not "no".
  const early=(check:string)=>c?.band==='N'&&['steady_receipts','positive_surplus','few_loss_months'].includes(check);
  const average=(n:number)=>c?.full_months?money(n):t('Not enough history');
  const peak=Math.max(1,...(m?.months??[]).flatMap(x=>[x.receipts_minor??0,x.expenses_minor??0]));
  const month=(id:string)=>new Date(id+'-15T12:00:00').toLocaleDateString(code,{month:'short',year:'2-digit'});
  const pair=(label:string,value:string,bad=false)=><div key={label}><dt>{label}</dt><dd className={bad?'negative':undefined}>{value}</dd></div>;
  return <>
    {c&&<section className="panel"><div className="lender-band"><b aria-hidden="true" data-band={c.band}>{c.band}</b><div><h2>{t('Screening band {band}',{band:c.band})}</h2><p>{t(BANDS[c.band]??'')}</p></div></div>
      <ul className="lender-checks">{c.checks.map(x=><li key={x.check} className={x.passed?'ok':early(x.check)?undefined:'no'}><b>{x.passed?t('Yes'):early(x.check)?t('Not yet'):t('No')}</b><span>{t(CHECKS[x.check]??x.rule)}</span></li>)}</ul>
      <dl className="lender-figures">{pair(t('Average money in per month'),average(c.average_monthly_receipts_minor))}{pair(t('Average money out per month'),average(c.average_monthly_expenses_minor))}{pair(t('Average left over per month'),average(c.average_monthly_surplus_minor),c.average_monthly_surplus_minor<0)}{pair(t('Instalment the cash flow can carry'),c.suggested_max_instalment_minor===null?t('Not enough history'):money(c.suggested_max_instalment_minor))}{pair(t('Balance in the records'),money(c.balance_minor),c.balance_minor<0)}{pair(t('Lowest point in the next 30 days, without customer dues'),money(c.forecast_30d.minimum_balance_minor),c.forecast_30d.minimum_balance_minor<0)}</dl>
      {!!c.to_improve?.length&&<details><summary>{t('What would change the answer')}</summary><ul>{c.to_improve.map(x=><li key={x.check}>{toImprove(x,money)}</li>)}</ul></details>}
      {c.band!=='N'&&<p className="small muted">{t('The instalment figure is 40% of the average monthly surplus over {n} full months.',{n:c.full_months})}</p>}</section>}
    {m&&<section className="panel"><h2>{t('Money in and out by month')}</h2>
      <div className="table-wrap"><table className="lender-months"><thead><tr><th>{t('Month')}</th><th>{t('Money in')}</th><th>{t('Money out')}</th><th>{t('Left over')}</th></tr></thead>
        <tbody>{m.months.map(x=><tr key={x.month}><th scope="row">{month(x.month)}{x.partial&&<small> {t('part month')}</small>}</th>{[x.receipts_minor,x.expenses_minor].map((n,i)=><td key={i}>{money(n)}{n!==null&&<progress max={peak} value={n} className={i?'out':'in'} aria-hidden="true"/>}</td>)}<td className={(x.net_minor??0)<0?'negative':undefined}>{money(x.net_minor)}</td></tr>)}</tbody></table></div>
      <p className="small muted">{t('A dash means fewer than three entries that month, so the amount is hidden to protect single payments.')}</p></section>}
    {o&&<section className="panel"><h2>{t('Bills and dues')}</h2><dl className="lender-figures">{pair(t('Bills still to pay ({n})',{n:o.open_bills_count}),money(o.open_bills_minor))}{pair(t('Overdue bills ({n})',{n:o.overdue_bills_count}),money(o.overdue_bills_minor),!!o.overdue_bills_count)}{pair(t('Oldest overdue bill'),o.overdue_bills_count?t('{n} days',{n:o.oldest_overdue_days}):t('None'))}{pair(t('Customers owe, due in 30 days (owner’s own figure, not checked)'),money(o.owner_claimed_receipts_30d_minor))}</dl></section>}
    {v&&<section className="panel"><h2>{t('How far to trust the records')}</h2><dl className="lender-figures">{pair(t('History unchanged since it was written'),v.audit_chain_verified?t('Yes, checked'):t('No'),!v.audit_chain_verified)}{pair(t('Records start on'),formatDate(v.opening_on))}{pair(t('About this many entries'),String(v.records_about||'< 10'))}{pair(t('Latest entry'),v.freshness.last_record_on?formatDate(v.freshness.last_record_on):t('None'))}</dl></section>}
    {any&&<p className="small muted lender-note">{t('This is a screening aid built from what the owner entered. It is not a credit score or a lending decision. Compare it with bank statements before you lend.')}</p>}
  </>;
}
