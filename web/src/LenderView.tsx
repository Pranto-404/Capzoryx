import {useEffect,useState,type FormEvent} from 'react';
import {apiFetch} from './apiBase';
import {currencyDigits} from './api';
import {formatDate,formatTime} from './format';
import {Brand} from './Logo';
import {LanguagePicker,t,T,useI18n} from './i18n';

/* The page a loan officer opens. The key sits after the # in the link, so it never reaches a server log; it is taken out of
   the address bar at once and kept only in this tab's memory. */
type Check={check:string;passed:boolean;rule:string};
type Month={month:string;receipts_minor:number|null;expenses_minor:number|null;net_minor:number|null;partial:boolean};
type Report={scopes:string[];access_expires_at:number;
  credit_profile?:{currency:string;as_of:string;band:string;checks_passed:number;checks:Check[];full_months:number;average_monthly_receipts_minor:number;
    average_monthly_expenses_minor:number;average_monthly_surplus_minor:number;suggested_max_instalment_minor:number|null;balance_minor:number;
    forecast_30d:{minimum_balance_minor:number;first_shortfall_on:string|null}};
  monthly_cash_flow?:{currency:string;as_of:string;months:Month[]};
  obligations?:{currency:string;as_of:string;open_bills_count:number;open_bills_minor:number;overdue_bills_count:number;overdue_bills_minor:number;oldest_overdue_days:number;owner_claimed_receipts_30d_minor:number};
  verification?:{currency:string;as_of:string;audit_chain_verified:boolean;records_about:number;opening_on:string;freshness:{last_record_on:string|null;days_since_last_record:number|null}}};
const KEY=/^czl_[A-Za-z0-9_-]{43}$/;
const CHECKS:Record<string,string>={steady_receipts:T('Money coming in is steady from month to month'),positive_surplus:T('An average month brings in more than it spends'),
  few_loss_months:T('At most one full month spent more than it took in'),no_shortfall_30d:T('Cash stays above the owner’s reserve for the next 30 days'),bills_paid_on_time:T('Overdue supplier bills are small')};
const BANDS:Record<string,string>={A:T('Passes every check'),B:T('Passes four of five checks'),C:T('Passes two or three of five checks'),D:T('Passes one check or none'),N:T('Fewer than three full months of records, so no band yet')};

function takeKey(){
  const key=decodeURIComponent(location.hash.slice(1));
  if(location.hash)history.replaceState(null,'',location.pathname);
  return KEY.test(key)?key:'';
}

export default function LenderView(){
  const {code}=useI18n();
  const [key,setKey]=useState(takeKey);const [typed,setTyped]=useState('');
  const [report,setReport]=useState<Report|null>(null);const [error,setError]=useState('');
  useEffect(()=>{
    if(!key)return;
    const gone=new AbortController();
    setError('');setReport(null);
    apiFetch('/api/lender/v1/profile',{credentials:'omit',cache:'no-store',headers:{Authorization:'Bearer '+key},signal:AbortSignal.any([gone.signal,AbortSignal.timeout(60000)])})
      .then(async r=>{
        if(r.status===401){setKey('');throw Error(t('This key does not work. It may have ended, or the owner stopped it. Ask the owner for a new link.'));}
        if(!r.ok)throw Error(r.status===429?t('Too many requests. Wait a minute and try again.'):t('The report could not be loaded. Please try again.'));
        setReport(await r.json() as Report);
      }).catch(e=>{if(!gone.signal.aborted)setError(e instanceof Error&&e.name==='Error'?e.message:t('The report could not be loaded. Please try again.'));});
    return()=>gone.abort();
  },[key]);
  function open(e:FormEvent){e.preventDefault();const v=typed.trim().replace(/^.*#/,'');if(KEY.test(v)){setTyped('');setKey(v);}else setError(t('That is not a Capzoryx lender key. It starts with czl_.'));}

  const any=report&&(report.credit_profile||report.monthly_cash_flow||report.obligations||report.verification);
  const money=(minor:number|null)=>minor===null?'—':new Intl.NumberFormat(code==='en'?'en-IN':code,{style:'currency',currency:any!.currency,maximumFractionDigits:0}).format(minor/10**currencyDigits(any!.currency));
  const c=report?.credit_profile,o=report?.obligations,v=report?.verification,m=report?.monthly_cash_flow;
  // With no full month on record, a failed history check means "cannot tell yet", not "no".
  const early=(check:string)=>c?.band==='N'&&['steady_receipts','positive_surplus','few_loss_months'].includes(check);
  const average=(n:number)=>c?.full_months?money(n):t('Not enough history');
  const peak=Math.max(1,...(m?.months??[]).flatMap(x=>[x.receipts_minor??0,x.expenses_minor??0]));
  const month=(id:string)=>new Date(id+'-15T12:00:00').toLocaleDateString(code,{month:'short',year:'2-digit'});
  const pair=(label:string,value:string,bad=false)=><div key={label}><dt>{label}</dt><dd className={bad?'negative':undefined}>{value}</dd></div>;
  return <main className="lender-page">
    <header><Brand/><LanguagePicker compact id="lender-language"/></header>
    <section className="panel"><h1>{t('Credit view')}</h1>
      {!any?<>
        <p>{t('A business owner shared a read-only summary of their cash records with you.')}</p>
        {key&&!error?<p role="status">{t('Opening the report…')}</p>:<form onSubmit={open}><label>{t('Key from the owner')}<input value={typed} onChange={e=>setTyped(e.target.value)} placeholder="czl_…" autoComplete="off" spellCheck={false} required/></label><button>{t('Open the report')}</button></form>}
      </>:<p className="muted">{t('Records up to {date}',{date:formatDate(any.as_of)})} · {t('Access ends {date}',{date:formatTime(report!.access_expires_at)})}</p>}
      {error&&<p className="error" role="alert">{error}</p>}
      {any&&<div className="actions lender-print"><button type="button" onClick={()=>window.print()}>{t('Print or save PDF')}</button><button type="button" className="secondary" onClick={()=>{setReport(null);setKey('');}}>{t('Close report')}</button></div>}
    </section>
    {c&&<section className="panel"><div className="lender-band"><b aria-hidden="true" data-band={c.band}>{c.band}</b><div><h2>{t('Screening band {band}',{band:c.band})}</h2><p>{t(BANDS[c.band]??'')}</p></div></div>
      <ul className="lender-checks">{c.checks.map(x=><li key={x.check} className={x.passed?'ok':early(x.check)?undefined:'no'}><b>{x.passed?t('Yes'):early(x.check)?t('Not yet'):t('No')}</b><span>{t(CHECKS[x.check]??x.rule)}</span></li>)}</ul>
      <dl className="lender-figures">{pair(t('Average money in per month'),average(c.average_monthly_receipts_minor))}{pair(t('Average money out per month'),average(c.average_monthly_expenses_minor))}{pair(t('Average left over per month'),average(c.average_monthly_surplus_minor),c.average_monthly_surplus_minor<0)}{pair(t('Instalment the cash flow can carry'),c.suggested_max_instalment_minor===null?t('Not enough history'):money(c.suggested_max_instalment_minor))}{pair(t('Balance in the records'),money(c.balance_minor),c.balance_minor<0)}{pair(t('Lowest point in the next 30 days'),money(c.forecast_30d.minimum_balance_minor),c.forecast_30d.minimum_balance_minor<0)}</dl>
      {c.band!=='N'&&<p className="small muted">{t('The instalment figure is 40% of the average monthly surplus over {n} full months.',{n:c.full_months})}</p>}</section>}
    {m&&<section className="panel"><h2>{t('Money in and out by month')}</h2>
      <div className="table-wrap"><table className="lender-months"><thead><tr><th>{t('Month')}</th><th>{t('Money in')}</th><th>{t('Money out')}</th><th>{t('Left over')}</th></tr></thead>
        <tbody>{m.months.map(x=><tr key={x.month}><th scope="row">{month(x.month)}{x.partial&&<small> {t('part month')}</small>}</th>{[x.receipts_minor,x.expenses_minor].map((n,i)=><td key={i}>{money(n)}{n!==null&&<progress max={peak} value={n} className={i?'out':'in'} aria-hidden="true"/>}</td>)}<td className={(x.net_minor??0)<0?'negative':undefined}>{money(x.net_minor)}</td></tr>)}</tbody></table></div>
      <p className="small muted">{t('A dash means fewer than three entries that month, so the amount is hidden to protect single payments.')}</p></section>}
    {o&&<section className="panel"><h2>{t('Bills and dues')}</h2><dl className="lender-figures">{pair(t('Bills still to pay ({n})',{n:o.open_bills_count}),money(o.open_bills_minor))}{pair(t('Overdue bills ({n})',{n:o.overdue_bills_count}),money(o.overdue_bills_minor),!!o.overdue_bills_count)}{pair(t('Oldest overdue bill'),o.overdue_bills_count?t('{n} days',{n:o.oldest_overdue_days}):t('None'))}{pair(t('Customers owe, due in 30 days (owner’s own figure, not checked)'),money(o.owner_claimed_receipts_30d_minor))}</dl></section>}
    {v&&<section className="panel"><h2>{t('How far to trust the records')}</h2><dl className="lender-figures">{pair(t('History unchanged since it was written'),v.audit_chain_verified?t('Yes, checked'):t('No'),!v.audit_chain_verified)}{pair(t('Records start on'),formatDate(v.opening_on))}{pair(t('About this many entries'),String(v.records_about||'< 10'))}{pair(t('Latest entry'),v.freshness.last_record_on?formatDate(v.freshness.last_record_on):t('None'))}</dl></section>}
    {any&&<p className="small muted lender-note">{t('This is a screening aid built from what the owner entered. It is not a credit score or a lending decision. Compare it with bank statements before you lend.')}</p>}
  </main>;
}
