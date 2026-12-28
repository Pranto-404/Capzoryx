import {useCallback,useEffect,useState,type CSSProperties} from 'react';
import {useCurrency} from './Currency';
import {formatCount,formatDate,prettyVendor} from './format';
import {Icon} from './Icon';
import {t,T} from './i18n';
import {calm} from './kit';
import {CREDIT_CHECKS,toImprove,type Improve} from './lenderDesk';
import './fin.css';

export type Request=<R,>(path:string,body?:unknown)=>Promise<R>;
export const problem=(e:unknown)=>e instanceof Error?e.message:t('Request failed.');

// ---------- if trade goes on as usual ----------

type Guess={expected_minor:number;low_minor:number|null;high_minor:number|null;weeks_tested:number;error_pct:number|null;baselines:{average:number|null;repeat:number|null};range_tests:number;range_held:number;range_checked:boolean;bias_pct:number|null};
type Ahead={days:number;due_minor:number;lowest_minor:number;lowest_on:string;need_minor:number};
type Horizon={days:number;methods:{in:string;out:string};in:Guess;out:Guess;net:Guess;due_minor:number;lowest_minor:number;lowest_on:string;need_minor:number};
type OutlookData={ready:boolean;days_recorded:number;days_needed:number;horizons:Horizon[];waiting:{days:number;days_needed:number}[];confirmed:Ahead[];reserve_minor:number;
  records:{closed_days:number;blank_days:number;longest_gap_days:number;days_since_last:number;large_days:number}|null};
const METHOD:Record<string,string>={blend:T('Your average day, with recent weeks counting more'),average:T('Your average day'),repeat:T('What happened in the days just before'),typical:T('Your usual day, with very large days left out')};

/** The forecast above it counts only what is already written down. This one adds the trade that usually comes, and shows how wrong it has been. */
export function Outlook({request}:{request:Request}){
  const {nativeMoney:money}=useCurrency();
  const [data,setData]=useState<OutlookData|null>(null);const [error,setError]=useState('');const [days,setDays]=useState(30);
  useEffect(()=>{void request<OutlookData>('/cashflow/outlook').then(setData).catch(e=>setError(problem(e)));},[]);// eslint-disable-line react-hooks/exhaustive-deps
  if(!data)return error?<section className="panel"><p className="error" role="alert">{error}</p></section>:null;
  const h=data.horizons.find(x=>x.days===days)??data.horizons[0];
  const range=(g:Guess)=>g.low_minor===null||g.high_minor===null?t('Not enough past weeks for a range yet.'):t(g.range_checked?T('Likely between {low} and {high}'):T('Roughly between {low} and {high}'),{low:money(g.low_minor),high:money(g.high_minor)});
  const bar=(g:Guess)=>{
    if(g.low_minor===null||g.high_minor===null)return null;
    const from=Math.min(0,g.low_minor),to=Math.max(0,g.high_minor),at=(n:number)=>to>from?`${(n-from)/(to-from)*100}%`:'0%';
    return <div className="fin-range" aria-hidden="true" style={{'--a':at(g.low_minor),'--b':at(g.high_minor),'--m':at(g.expected_minor),'--z':at(0)} as CSSProperties}><i/>{from<0&&to>0&&<s/>}<b/></div>;
  };
  return <section className="panel" id="usual-trade" aria-labelledby="usual-trade-title">
    <div className="fin-head"><h2 id="usual-trade-title">{t('If trade goes on as usual')}</h2>
      {data.ready&&<div className="fin-tabs" role="group" aria-label={t('How far ahead')}>{data.horizons.map(x=><button type="button" key={x.days} aria-pressed={h.days===x.days} onClick={()=>setDays(x.days)}>{t('{n} days',{n:formatCount(x.days)})}</button>)}</div>}</div>
    <p className="muted fin-note">{t('The forecast above counts only money already written down. This one also expects the sales and costs you usually have, from your own past weeks.')}</p>
    {!data.ready?<><p className="notice">{t('This needs {need} days of records. You have {have}.',{need:formatCount(data.days_needed),have:formatCount(data.days_recorded)})}</p>
      <h3>{t('What is already written down')}</h3><dl className="fin-dl">{data.confirmed.map(c=><div key={c.days}><dt>{t('Lowest cash in the next {n} days',{n:formatCount(c.days)})}</dt><dd className={c.lowest_minor<0?'negative':undefined}>{money(c.lowest_minor)}</dd></div>)}</dl></>:<>
      {data.waiting.map(w=><p className="notice" key={w.days}>{t('The {n}-day view opens after {need} days of records. You have {have}.',{n:formatCount(w.days),need:formatCount(w.days_needed),have:formatCount(data.days_recorded)})}</p>)}
      <div className="metrics">{([['in',T('Money coming in')],['out',T('Money going out')],['net',T('Left over')]] as const).map(([key,label])=><article className="metric" key={key}><p>{t(label)}</p><strong className={h[key].expected_minor<0?'negative':undefined}>{money(h[key].expected_minor)}</strong>{bar(h[key])}<small>{range(h[key])}</small></article>)}</div>
      <p className={h.need_minor>0?'notice':'success'}>{h.need_minor>0?t('With your usual trade and what is already written down, you could be {amount} short of your safety reserve around {date}. That is about what you would need to find.',{amount:money(h.need_minor),date:formatDate(h.lowest_on)})
        :h.net.low_minor===null?t('With your usual trade and what is already written down, your cash would go no lower than about {amount}.',{amount:money(h.lowest_minor)}):t('Even in a weak {n} days, after the bills already written down, your cash would stay near {amount} or more. No loan is needed for this.',{n:formatCount(h.days),amount:money(h.lowest_minor)})}{h.need_minor>0&&<> <button type="button" className="link" onClick={()=>document.getElementById('cash-gap')?.scrollIntoView({block:'start',behavior:calm()?'auto':'smooth'})}>{t('See the ways to cover it')}</button></>}</p>
      <details className="how-it-works"><summary>{t('How often has this been right?')}</summary>
        {h.in.error_pct===null?<p>{t('There are not enough finished weeks to check it yet.')}</p>:<>
          <p>{t('We went back through your records and made the same guess {n} times, each time using only what was known that day. On average the guess for money coming in missed by this much:',{n:formatCount(h.in.weeks_tested)})}</p>
          <dl className="fin-dl">{([[T('This forecast'),h.in.error_pct],[T('Just using your daily average'),h.in.baselines.average],[T('Repeating the last {n} days'),h.in.baselines.repeat]] as [string,number|null][]).map(([label,v])=><div key={label}><dt>{t(label,{n:formatCount(h.days)})}</dt><dd>{v===null?'—':formatCount(v)+'%'}</dd></div>)}</dl>
          {h.in.range_tests>0&&<p>{t('What really came in was inside the likely range {n} of {total} times.',{n:formatCount(h.in.range_held),total:formatCount(h.in.range_tests)})}</p>}
          {!h.in.range_checked&&h.in.low_minor!==null&&<p>{t('The range has not held often enough yet, so read it as a rough idea.')}</p>}
          {h.in.bias_pct!==null&&Math.abs(h.in.bias_pct)>=5&&<p>{h.in.bias_pct>0?t('It has usually guessed too high, by about {n}%.',{n:formatCount(h.in.bias_pct)}):t('It has usually guessed too low, by about {n}%.',{n:formatCount(-h.in.bias_pct)})}</p>}</>}
        <p>{t('How it guesses now:')} {t(METHOD[h.methods.in]??h.methods.in)}.</p>
        {!!data.records?.blank_days&&<p>{t('{n} days have no entry at all. If you traded on those days, the guess is too low.',{n:formatCount(data.records.blank_days)})}</p>}
        <p className="muted small">{t('It knows only your past weeks. It does not know about Eid, a strike or a new shop next door.')} {t('One day counts for at most ten usual days, so that a wrong zero does not bend the guess.')} {t('A planned cost that is also part of your usual spending may be counted twice, to be on the safe side.')} {t('For the money you may need, each day takes the larger of your usual sales and the money written down to arrive by then.')}</p></details></>}
  </section>;
}

// ---------- money watch ----------

type State='open'|'fine'|'checking'|'wrong';
type Case={id:string;kind:string;level:'high'|'look';amount_minor:number;source_ids:string[];invoice_ids:string[];on:string;kept?:boolean;state:State;decided_at:number|null;
  facts:{name?:string;like?:string;usual_minor?:number;limit_minor?:number;count?:number}};
type WatchData={cases:Case[];answers:Record<'fine'|'checking'|'wrong',number>;by_kind:Record<string,{steps:number}>;records:number;window_days:number;spending:{usual_now_minor:number;usual_before_minor:number;moved:boolean}|null};
const KINDS:Record<string,[string,string,string]>={
  DUPLICATE_BILL:[T('The same bill twice'),T('{name} has {count} bills that look like the same one. Their numbers are the same, or nearly the same.'),T('Look at both papers before you pay. If they are two real bills with different numbers, say it is fine.')],
  LOOKALIKE_NAME:[T('A name that looks like another'),T('“{name}” is almost the same as your supplier “{like}”.'),T('Thieves copy a supplier’s name and change one letter. Call the supplier on the number you already have, not the one on the bill.')],
  SPLIT_BILLS:[T('Bills just under your limit'),T('{name} sent {count} bills within three days. Together they pass your payment limit of {limit}.'),T('Ask why it was split. One large bill would have needed a closer look.')],
  BILL_JUMP:[T('A much bigger bill than usual'),T('{name} usually bills about {usual}.'),T('Check the order and the goods that came before you pay.')],
  NEW_SUPPLIER_BIG:[T('A first bill, and a big one'),T('You have not paid {name} before. Nine of ten bills you get are below {usual}.'),T('Check that the goods came, and that the account belongs to this business.')],
  UNUSUAL_AMOUNT:[T('An amount far from your usual'),T('Money going out is usually about {usual}.'),T('Look for a wrong zero, or ask who made the entry.')],
  PAID_TWICE:[T('Perhaps paid twice'),T('The same amount went out twice within a day. A usual payment is about {usual}.'),T('Look at the two receipts. If one is a mistake, correct it on the Add records page.')],
};

type Complete={passed:number;total:number;checks:{check:string;ok:boolean;count?:number|null;need?:number;amount_minor?:number;longest?:number|null;on?:string|null}[]};
const WHOLE:Record<string,[string,string]>={
  KEPT_LONG_ENOUGH:[T('You have {n} days of records, enough for a 30-day view.'),T('You have {n} days of records. A 30-day view needs {need}.')],
  RECENT:[T('Your last entry is recent.'),T('No entry since {date}.')],
  NO_BLANK_DAYS:[T('Every open day has an entry.'),T('{n} open days have no entry. The longest gap is {longest} days.')],
  CASH_NEVER_BELOW_ZERO:[T('Your recorded cash never falls below zero.'),T('On {date} your recorded cash is {amount} below zero. An income or the opening balance is missing.')],
  NO_DOUBLE_ENTRIES:[T('No bill or payment looks entered twice.'),T('{n} entries may be there twice, worth {amount}.')],
  NOTHING_ON_HOLD:[T('No entry is waiting for your check.'),T('{n} entries are waiting for your check.')],
  NO_DRAFTS_WAITING:[T('No payment message is waiting.'),T('{n} payment messages are waiting to be read.')],
  BILLS_NOT_OVERDUE:[T('No supplier bill is late.'),T('{n} supplier bills are late, worth {amount}.')],
  DUES_NOT_OVERDUE:[T('No customer is late.'),T('{n} customer bills are late, worth {amount}.')],
};

/** Entries that do not look like the rest. The owner decides; "checking" and "wrong" hold the bill until that changes. */
export function MoneyWatch({request,onChanged}:{request:Request;onChanged:()=>Promise<void>}){
  const {nativeMoney:money}=useCurrency();
  const [data,setData]=useState<WatchData|null>(null);const [whole,setWhole]=useState<Complete|null>(null);const [error,setError]=useState('');const [busy,setBusy]=useState('');const [said,setSaid]=useState('');const [settled,setSettled]=useState(false);
  const load=useCallback(async()=>{setData(await request<WatchData>('/watch'));void request<Complete>('/watch/completeness').then(setWhole).catch(()=>{/* the list above still works */});},[]);// eslint-disable-line react-hooks/exhaustive-deps
  useEffect(()=>{void load().catch(e=>setError(problem(e)));},[load]);
  async function answer(c:Case,state:State){
    setBusy(c.id);setError('');setSaid('');
    try{await request('/watch/'+c.id,{state});await load();setSaid(state==='fine'?t(['DUPLICATE_BILL','LOOKALIKE_NAME','SPLIT_BILLS'].includes(c.kind)?T('Noted as fine.'):T('Noted as fine. Similar entries will be flagged less often.')):c.invoice_ids.length?t('Noted. This bill cannot be paid from Capzoryx until you say it is fine.'):t('Noted. It stays on this page until you say it is fine.'));void onChanged();}
    catch(e){setError(problem(e));}finally{setBusy('');}
  }
  if(!data)return <section className="panel">{error?<p className="error" role="alert">{error}</p>:<p role="status">{t('Loading…')}</p>}</section>;
  const open=data.cases.filter(c=>c.state!=='fine'),done=data.cases.filter(c=>c.state==='fine');
  const card=(c:Case)=>{const [title,why,next]=KINDS[c.kind]??[c.kind,'',''],f=c.facts;
    return <li key={c.id} className="fin-case" data-state={c.state}>
      <div><h3>{t(title)} {c.level==='high'&&<span className="pill level-3">{t('Look first')}</span>}{c.state==='checking'&&<span className="pill level-2">{t('You are checking')}</span>}{c.state==='wrong'&&<span className="pill level-3">{t('Marked wrong')}</span>}</h3>
        <p>{c.kept?t('{name}: you put this on hold. The rule no longer flags it, but the bill stays on hold until you say it is fine.',{name:prettyVendor(f.name??'')}):t(why,{name:prettyVendor(f.name??''),like:prettyVendor(f.like??''),count:formatCount(f.count??0),usual:money(f.usual_minor??0),limit:money(f.limit_minor??0)})}</p>
        <p className="muted">{!c.kept&&t(next)}</p><small className="muted">{formatDate(c.on)}</small></div>
      <strong>{money(c.amount_minor)}</strong>
      <div className="fin-do" role="group" aria-label={t(title)}>{([['fine',T('It is fine')],['checking',T('I will check')],['wrong',T('Something is wrong')]] as [State,string][]).map(([s,label])=><button type="button" key={s} className="secondary small" disabled={!!busy} aria-pressed={c.state===s} onClick={()=>void answer(c,s)}>{t(label)}</button>)}</div></li>;};
  return <div className="fin">
    <section className="panel" aria-labelledby="watch-title"><div className="fin-head"><h2 id="watch-title">{open.length?open.length===1?t('1 entry to look at'):t('{n} entries to look at',{n:formatCount(open.length)}):data.records?t('Nothing looks out of place'):t('Nothing to check yet')}</h2>
        <small className="muted">{t('Checked {n} records. Showing the last {days} days.',{n:formatCount(data.records),days:formatCount(data.window_days)})}</small></div>
      {!!data.cases.length&&<p className="muted fin-note">{t('These entries do not look like the rest of your books. Most have an honest reason. You decide; Capzoryx never blocks or accuses anyone by itself.')}</p>}
      <div role="status">{said&&<p className="success">{said}</p>}</div>{error&&<p className="error" role="alert">{error}</p>}
      <ul className="fin-cases">{open.map(card)}</ul>
      {!!done.length&&<p><button type="button" className="link" aria-expanded={settled} onClick={()=>setSettled(!settled)}>{settled?t('Hide the ones you said are fine'):t('Show the {n} you said are fine',{n:formatCount(done.length)})}</button></p>}
      {settled&&<ul className="fin-cases">{done.map(card)}</ul>}
    </section>
    {data.spending?.moved&&<p className="notice">{t('Your usual payment has moved from about {before} to {now} in the last month. Expect a few more flags until the new level settles.',{before:money(data.spending.usual_before_minor),now:money(data.spending.usual_now_minor)})}</p>}
    {whole&&<section className="panel" aria-labelledby="complete-title"><div className="fin-head"><h2 id="complete-title">{t('How complete are your books?')}</h2><strong>{t('{n} of {total} are fine',{n:formatCount(whole.passed),total:formatCount(whole.total)})}</strong></div>
      <p className="muted fin-note">{t('This counts what is missing or unclear. It does not say how likely a figure is to be right.')}</p>
      <ul className="fin-checks">{whole.checks.slice().sort((a,b)=>Number(a.ok)-Number(b.ok)).map(c=>{const [good,bad]=WHOLE[c.check]??[c.check,c.check];
        return <li key={c.check} className={c.ok?'ok':'no'}><Icon name={c.ok?'check':'alert'}/><p>{t(c.ok?good:c.count===null&&c.check==='RECENT'?T('Nothing is written down yet.'):bad,{n:formatCount(c.count??0),need:formatCount(c.need??0),amount:money(c.amount_minor??0),longest:formatCount(c.longest??0),date:c.on?formatDate(c.on):''})}</p></li>;})}</ul></section>}
    <section className="panel"><details className="how-it-works"><summary>{t('What it looks for, and what it misses')}</summary>
      <ul className="fin-list">{Object.values(KINDS).map(([title])=><li key={title}>{t(title)}</li>)}</ul>
      <p>{t('We hid trouble in 270 made-up shops to measure this. It found 98 of every 100 planted cases. About one flag in three was honest trade.')}</p>
      <p>{t('It cannot find someone who takes small, ordinary-looking sums. For that, count the cash box and compare it with the books.')}</p></details></section>
  </div>;
}

// ---------- how a lender would read these books ----------

type Credit={currency:string;band:string;checks_passed:number;checks:{check:string;passed:boolean;rule:string}[];full_months:number;average_monthly_surplus_minor:number;suggested_max_instalment_minor:number|null;to_improve:Improve[]};
export function CreditView({request,openSharing}:{request:Request;openSharing:()=>void}){
  const {nativeMoney:money}=useCurrency();
  const [data,setData]=useState<Credit|null>(null);const [error,setError]=useState('');
  useEffect(()=>{void request<Credit>('/workspace/credit-view').then(setData).catch(e=>setError(problem(e)));},[]);// eslint-disable-line react-hooks/exhaustive-deps
  if(!data)return error?<section className="panel"><p className="error" role="alert">{error}</p></section>:null;
  const early=(check:string)=>data.band==='N'&&['steady_receipts','positive_surplus','few_loss_months'].includes(check);
  return <section className="panel" aria-labelledby="credit-view-title"><h2 id="credit-view-title">{t('How a lender would read your books')}</h2>
    <p className="muted fin-note">{t('Only you see this. A lender sees it only if you share it. It is a first look, not a credit score, and it never uses your name, area, age or religion.')}</p>
    <div className="lender-band"><b aria-hidden="true" data-band={data.band}>{data.band}</b><div><h3>{data.band==='N'?t('Too early to say'):t('{n} of {total} checks pass',{n:formatCount(data.checks_passed),total:formatCount(data.checks.length)})}</h3>
      <p>{data.suggested_max_instalment_minor===null?t('This needs three full months of records.'):t('Your books can carry an instalment of about {amount} a month.',{amount:money(data.suggested_max_instalment_minor)})}</p></div></div>
    <ul className="lender-checks">{data.checks.map(x=><li key={x.check} className={x.passed?'ok':early(x.check)?undefined:'no'}><b>{x.passed?t('Yes'):early(x.check)?t('Not yet'):t('No')}</b><span>{t(CREDIT_CHECKS[x.check]??x.rule)}</span></li>)}</ul>
    {!!data.to_improve.length&&<><h3>{t('What would change the answer')}</h3><ul className="fin-list">{data.to_improve.map(x=><li key={x.check}>{toImprove(x,money)}</li>)}</ul></>}
    <div className="actions"><button type="button" className="secondary" onClick={openSharing}><Icon name="send"/>{t('Share with a lender')}</button></div>
  </section>;
}
