import {useCallback,useEffect,useMemo,useRef,useState,type FormEvent} from 'react';
import {fxRate} from './api';
import {useCurrency} from './Currency';
import {currencies} from './currencies';
import {asciiDigits} from './digits';
import {formatCount,formatDate,todayIso} from './format';
import {Icon} from './Icon';
import {t,T} from './i18n';
import {money as cash,parseMinor as parse} from './money';
import {problem,type Request} from './MoneyChecks';
import {parseBps} from './SavingsPlan';
import './fin.css';

type Match={reference:string;kind:string;regime:string;name:string;matched:string;score:number};
type Screen={state:'stop'|'unread'|'papers'|'ask_bank';why:string[];papers:{paper:string;have:boolean}[];name_check:{list_date:string;list_entries:number;matches:Match[];readable:boolean};country_check:{listed:boolean;list_date:string}};
type Route={label:string;total_minor:number;odd_rate:boolean;exchanged_minor:number;fees_minor:number;cut_home_minor:number|null;rate_margin_minor:number|null;extra_minor:number|null;extra_bps:number|null;lands_from:string;lands_by:string;on_time:boolean|null;lowest_minor:number;keeps_reserve:boolean;short_on:string|null;if_dearer:{move_bps:number;total_minor:number}[]};
type Answer={routes:Route[];best:string|null;saved_minor:number|null;screen:Screen;rate:{value:string;source:string|null;as_of:string|null;stale:boolean}|null;currency:string;arrive_minor:number;kept_count:number;kept_minor:number};
type Saved={id:string;payee:string;country:string;currency:string;arrive_minor:number;pay_on:string;route:string;total_minor:number;lands_by:string;screen:string;created_at:number;done:null|{paid_minor:number;arrived_minor:number;paid_gap_minor:number;arrived_gap_minor:number;matches:boolean}};
type Quote={label:string;rate:string;fee:string;percent:string;cut:string;from:string;to:string};
const blank=():Quote=>({label:'',rate:'',fee:'0',percent:'0',cut:'0',from:'1',to:'3'});
const COUNTRIES='CN IN AE SG HK MY TH VN ID TR US GB DE IT FR ES NL BE PL SE DK CH JP KR TW PK LK NP BT MM KH LA PH AU NZ CA MX BR AR CL CO PE ZA EG KE NG GH ET MA TN DZ SA QA KW OM BH JO LB IQ IR IL KP RU UA BY KZ UZ KG TJ TM AZ AM GE AF MN MO BN MV MU PT IE AT CZ SK HU RO BG GR HR SI RS BA AL MK LT LV EE FI NO IS LU MT CY'.split(' ');
const PURPOSE:Record<string,string>={goods:T('Goods for the shop'),service:T('A service'),software:T('Software or online tools'),other:T('Something else')};
const PAPERS:Record<string,string>={contract:T('Invoice or contract'),import_licence:T('Import registration certificate (IRC)'),tax_id:T('Tax number (TIN or BIN)'),payee_bank:T('The payee’s bank details, with SWIFT code'),shipping_papers:T('Shipping papers'),goods_code:T('Customs code of the goods (HS code)'),work_proof:T('Proof that the work was done'),reason_letter:T('A letter saying what the payment is for')};
const NEEDED:Record<string,string[]>={goods:['contract','import_licence','tax_id','payee_bank','shipping_papers','goods_code'],service:['contract','tax_id','payee_bank','work_proof'],software:['contract','tax_id','payee_bank'],other:['contract','tax_id','payee_bank','reason_letter']};
const addDays=(iso:string,n:number)=>{const d=new Date(iso+'T12:00:00');d.setDate(d.getDate()+n);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;};

/** What each way of paying a supplier abroad really costs, whether the shop can carry it, and what a person must check first. */
export default function PayAbroad({request}:{request:Request}){
  const {currency:home,nativeMoney,parseMinor}=useCurrency();
  const [f,setF]=useState({payee:'',country:'CN',currency:'CNY',amount:'',pay_on:addDays(todayIso(),1),needed_by:'',purpose:'goods'});
  const [papers,setPapers]=useState<string[]>([]);const [quotes,setQuotes]=useState<Quote[]>([blank(),blank()]);
  const [answer,setAnswer]=useState<Answer|null>(null);const [saved,setSaved]=useState<Saved[]>([]);const [error,setError]=useState('');const [said,setSaid]=useState('');const [busy,setBusy]=useState(false);const [cleared,setCleared]=useState(false);const [example,setExample]=useState(false);
  const result=useRef<HTMLHeadingElement>(null);
  const names=useMemo(()=>{try{return new Intl.DisplayNames([document.documentElement.lang||'en','en'],{type:'region'});}catch{return null;}},[]);
  const country=(code:string)=>names?.of(code)??code;
  const load=useCallback(async()=>{setSaved((await request<{payments:Saved[]}>('/abroad/payments')).payments);},[]);// eslint-disable-line react-hooks/exhaustive-deps
  useEffect(()=>{void load().catch(e=>setError(problem(e)));},[load]);
  const stale=()=>{setAnswer(null);setCleared(false);setSaid('');};
  const set=(key:keyof typeof f)=>(e:{target:{value:string}})=>{setF(x=>({...x,[key]:e.target.value}));stale();};
  const setQuote=(i:number,key:keyof Quote)=>(e:{target:{value:string}})=>{setQuotes(all=>all.map((q,n)=>n===i?{...q,[key]:e.target.value}:q));stale();};
  const foreign=(minor:number,code=answer?.currency??f.currency)=>cash(minor,code);
  function body(){
    const whole=(v:string)=>{const n=Number(asciiDigits(v));if(!Number.isInteger(n)||n<0||n>60)throw new Error(t('Write the days as whole numbers up to 60.'));return n;};
    const used=quotes.filter(q=>q.label.trim()||q.rate.trim());if(!used.length)throw new Error(t('Add at least one quote with its rate.'));
    const arrive=parse(f.amount,f.currency);if(arrive<=0)throw new Error(t('Amount must be greater than zero.'));
    return {payee:f.payee.trim(),country:f.country,currency:f.currency,arrive_minor:arrive,pay_on:f.pay_on,...(f.needed_by?{needed_by:f.needed_by}:{}),purpose:f.purpose,papers:papers.filter(p=>NEEDED[f.purpose].includes(p)),
      quotes:used.map(q=>{const rate=asciiDigits(q.rate).trim();if(!/^\d{1,9}(\.\d{1,8})?$/.test(rate)||!Number(rate))throw new Error(t('Write the rate as {home} for one {foreign}, for example 16.80.',{home,foreign:f.currency}));
        const from=whole(q.from),to=whole(q.to);if(to<from)throw new Error(t('The longest time cannot be shorter than the shortest.'));
        return {label:q.label.trim()||t('Quote'),rate,fee_minor:parseMinor(q.fee||'0'),fee_bps:parseBps(q.percent||'0'),cut_minor:parse(q.cut||'0',f.currency),days_min:from,days_max:to};})};
  }
  async function run(task:()=>Promise<void>){setBusy(true);setError('');setSaid('');try{await task();}catch(e){setError(problem(e));}finally{setBusy(false);}}
  const compare=(e:FormEvent)=>{e.preventDefault();void run(async()=>{setCleared(false);setAnswer(await request<Answer>('/abroad/compare',body()));requestAnimationFrame(()=>result.current?.focus());});};
  const keep=(route:string)=>run(async()=>{await request('/abroad/payments',{...body(),route,checked_by_person:cleared});await load();setAnswer(null);setSaid(t('Kept below. After the bank has sent it, write what really happened.'));});
  async function fill(){
    // Made-up offers a little above today's market, so the hidden part of a rate looks the way it does in life.
    const middle=await fxRate('CNY',home).then(x=>Number(x.rate)).catch(()=>16.67),near=(times:number)=>String(Number((middle*times).toPrecision(4)));
    setF(x=>({...x,payee:'Shenzhen Bright Textile Co Ltd',country:'CN',currency:'CNY',amount:'12000',purpose:'goods',needed_by:addDays(todayIso(),6)}));setPapers(['contract','payee_bank','tax_id']);
    setQuotes([{label:t('Bank transfer'),rate:near(1.026),fee:'1500',percent:'0.1',cut:'150',from:'2',to:'4'},{label:t('“No fee” app'),rate:near(1.077),fee:'0',percent:'0',cut:'0',from:'0',to:'1'},{label:t('Letter of credit'),rate:near(1.017),fee:'4000',percent:'0.6',cut:'0',from:'7',to:'12'}]);
    setExample(true);stale();
  }
  const s=answer?.screen,must=s?.state==='stop'||s?.state==='unread';
  return <div className="fin">
    <section className="panel" aria-labelledby="abroad-title"><div className="fin-head"><h2 id="abroad-title">{t('Compare ways to pay abroad')}</h2><button type="button" className="secondary small" onClick={()=>void run(fill)} disabled={busy}>{t('Fill in an example')}</button></div>
      <p className="muted fin-note">{t('Type the quotes you were given. Capzoryx shows what each one really costs. It does not send money: a licensed bank does that, and the bank decides what is allowed.')}</p>
      {example&&<p className="notice">{t('This example is made up. The rates are not today’s offers.')}</p>}
      <form onSubmit={compare}>
        <div className="form-grid">
          <label>{t('Who gets the money?')}<input required minLength={2} maxLength={120} value={f.payee} onChange={set('payee')} autoComplete="off"/></label>
          <label>{t('Country')}<select value={f.country} onChange={set('country')}>{COUNTRIES.map(c=>({c,name:country(c)})).sort((a,b)=>a.name.localeCompare(b.name)).map(x=><option key={x.c} value={x.c}>{x.name}</option>)}</select></label>
          <label>{t('Amount that must arrive')}<input required inputMode="decimal" value={f.amount} onChange={set('amount')}/></label>
          <label>{t('Currency')}<select value={f.currency} onChange={set('currency')}>{currencies.map(c=><option key={c.code} value={c.code}>{c.code} · {c.name}</option>)}</select></label>
          <label>{t('Day you pay')}<input type="date" required min={todayIso()} max={addDays(todayIso(),30)} value={f.pay_on} onChange={set('pay_on')}/></label>
          <label>{t('Must arrive by (optional)')}<input type="date" min={f.pay_on} value={f.needed_by} onChange={set('needed_by')}/></label>
          <label>{t('What is it for?')}<select value={f.purpose} onChange={set('purpose')}>{Object.entries(PURPOSE).map(([k,v])=><option key={k} value={k}>{t(v)}</option>)}</select></label>
        </div>
        <fieldset className="fin-papers"><legend>{t('Papers you already have. Banks usually ask for these.')}</legend>{NEEDED[f.purpose].map(p=><label className="check" key={p}><input type="checkbox" checked={papers.includes(p)} onChange={e=>{setPapers(e.target.checked?[...papers,p]:papers.filter(x=>x!==p));stale();}}/><span>{t(PAPERS[p])}</span></label>)}</fieldset>
        {quotes.map((q,i)=><fieldset className="fin-quote" key={i}><legend>{t('Quote {n}',{n:formatCount(i+1)})}</legend><div className="fin-three">
          <label>{t('Bank or service')}<input maxLength={60} value={q.label} onChange={setQuote(i,'label')} required={i===0}/></label>
          <label>{t('{home} for 1 {foreign}',{home,foreign:f.currency})}<input inputMode="decimal" value={q.rate} onChange={setQuote(i,'rate')} required={i===0}/></label>
          <label>{t('Fixed fee ({currency})',{currency:home})}<input inputMode="decimal" value={q.fee} onChange={setQuote(i,'fee')}/></label>
          <label>{t('Fee in % of the amount')}<input inputMode="decimal" value={q.percent} onChange={setQuote(i,'percent')}/></label>
          <label>{t('Cut on the way ({currency})',{currency:f.currency})}<input inputMode="decimal" value={q.cut} onChange={setQuote(i,'cut')}/></label>
          <label>{t('Days, shortest to longest')}<span className="inline-fields"><input inputMode="numeric" aria-label={t('Shortest, in days')} value={q.from} onChange={setQuote(i,'from')}/><input inputMode="numeric" aria-label={t('Longest, in days')} value={q.to} onChange={setQuote(i,'to')}/></span></label></div>
          {i>0&&<button type="button" className="link" onClick={()=>{setQuotes(all=>all.filter((_,n)=>n!==i));stale();}}>{t('Remove')}</button>}</fieldset>)}
        {error&&<p className="error" role="alert">{error}</p>}
        <div className="actions"><button disabled={busy}>{busy?t('Working…'):t('Compare')}</button>{quotes.length<6&&<button type="button" className="secondary" onClick={()=>setQuotes([...quotes,blank()])}><Icon name="plus"/>{t('Another quote')}</button>}</div></form></section>
    <div role="status">{said&&<p className="success">{said}</p>}</div>
    {answer&&s&&<>
      <section className="panel" aria-labelledby="abroad-check"><h2 id="abroad-check" ref={result} tabIndex={-1}>{s.state==='stop'?t('Stop. A person must check this first'):s.state==='unread'?t('We could not check this name'):s.state==='papers'?t('Some papers are still missing'):t('Ready to ask the bank')}</h2>
        {s.name_check.matches.length>0?<><p className="negative">{t('This name is close to a name on the United Nations sanctions list. It may be someone else with a similar name. Do not pay until your bank has cleared it.')}</p>
          <ul className="fin-list">{s.name_check.matches.map(m=><li key={m.reference}><b>{m.matched}</b>{m.matched!==m.name&&<> ({m.name})</>} · {m.reference}</li>)}</ul></>
        :!s.name_check.readable?<p>{t('The list uses English letters. Write the name as it is on the invoice or the bank papers, in English letters.')}</p>
        :<p>{t('No close match among {n} entries on the United Nations list of {date}. That is not a clearance: your bank checks more lists than this.',{n:formatCount(s.name_check.list_entries),date:formatDate(s.name_check.list_date)})}</p>}
        {s.country_check.listed&&<p className="negative">{t('{country} is on the FATF call-for-action list of {date}. Many banks will refuse this payment.',{country:country(f.country),date:formatDate(s.country_check.list_date)})}</p>}
        {s.papers.some(p=>!p.have)&&<><p>{t('Get these before you go to the bank:')}</p><ul className="fin-list">{s.papers.filter(p=>!p.have).map(p=><li key={p.paper}>{t(PAPERS[p.paper]??p.paper)}</li>)}</ul></>}
        {must&&<label className="check"><input type="checkbox" checked={cleared} onChange={e=>setCleared(e.target.checked)}/><span>{t('My bank, or someone who knows these rules, has checked this payee.')}</span></label>}</section>
      <section className="panel"><h2>{answer.best?t('{route} costs the least of those that work',{route:answer.best}):t('None of these works as it is')}</h2>
        <p>{answer.best&&!!answer.saved_minor?t('It costs {amount} less than the dearest quote.',{amount:nativeMoney(answer.saved_minor)}):!answer.best&&t('Each one arrives too late, takes your cash below your safety reserve, or has a rate that looks wrong. Try another day, or a smaller amount.')} {answer.rate?.source&&t('Middle market rate: {rate} ({source}).',{rate:Number(answer.rate.value).toFixed(4),source:answer.rate.source})}{!answer.rate&&t('Today’s market rate could not be loaded, so the hidden part of the rate is not shown.')}</p>
        {answer.kept_count>0&&<p>{t('Your cash below already leaves out {amount} for payments abroad you kept and have not finished.',{amount:nativeMoney(answer.kept_minor)})}</p>}
        <ul className="fin-cards">{answer.routes.map(r=><li key={r.label} className="fin-card" data-best={r.label===answer.best}><h3>{r.label} {r.label===answer.best&&<span className="pill paid">{t('Best')}</span>}</h3><strong>{nativeMoney(r.total_minor)}</strong>
          <dl className="fin-dl"><div><dt>{t('Fees you can see')}</dt><dd>{nativeMoney(r.fees_minor)}</dd></div>
            {r.rate_margin_minor!==null&&<div><dt>{t('Hidden in the rate')}</dt><dd>{nativeMoney(r.rate_margin_minor)}</dd></div>}
            {!!r.cut_home_minor&&<div><dt>{t('Cut on the way')}</dt><dd>{nativeMoney(r.cut_home_minor)}</dd></div>}
            {r.extra_minor!==null&&<div><dt>{t('Real cost of sending')}</dt><dd>{nativeMoney(r.extra_minor)}{r.extra_bps!==null&&` (${formatCount(r.extra_bps/100)}%)`}</dd></div>}
            <div><dt>{t('Arrives')}</dt><dd className={r.on_time===false?'negative':undefined}>{r.lands_from===r.lands_by?formatDate(r.lands_by):formatDate(r.lands_from)+' – '+formatDate(r.lands_by)}</dd></div>
            <div><dt>{t('Your lowest cash in 30 days')}</dt><dd className={r.keeps_reserve?undefined:'negative'}>{nativeMoney(r.lowest_minor)}</dd></div>
            {r.if_dearer.filter(x=>x.move_bps).map(x=><div key={x.move_bps}><dt>{t('If {currency} gets {n}% dearer first',{currency:answer.currency,n:formatCount(x.move_bps/100)})}</dt><dd>{nativeMoney(x.total_minor)}</dd></div>)}</dl>
          {r.odd_rate&&<p className="negative">{t('This rate is far from the market rate of about {rate}. Check that you typed {home} for one {foreign}.',{rate:Number(answer.rate?.value).toFixed(4),home,foreign:answer.currency})}</p>}
          {r.on_time===false&&<p className="negative">{t('Too late for the day you need it.')}</p>}{!r.keeps_reserve&&<p className="negative">{t('Takes your cash below your safety reserve.')}</p>}
          <button type="button" className={r.label===answer.best?undefined:'secondary'} disabled={busy||must&&!cleared} onClick={()=>void keep(r.label)}>{t('Keep this plan')}</button></li>)}</ul>
        <p className="muted small">{t('Rates move and banks add conditions. Ask for the final figure in writing before you pay.')}</p></section></>}
    {!!saved.length&&<section className="panel"><h2>{t('Your payments abroad')}</h2><p className="muted">{t('Names are kept locked. Nothing here has been paid by Capzoryx.')}</p><ul className="fin-cards">{saved.map(p=><SavedPayment key={p.id} p={p} busy={busy} country={country} finish={(paid,arrived)=>run(async()=>{
      await request('/abroad/payments/'+p.id+'/done',{paid_minor:parseMinor(paid),arrived_minor:parse(arrived,p.currency)});await load();})}/>)}</ul></section>}
  </div>;
}

function SavedPayment({p,busy,country,finish}:{p:Saved;busy:boolean;country:(code:string)=>string;finish:(paid:string,arrived:string)=>Promise<void>}){
  const {currency,nativeMoney}=useCurrency();const [paid,setPaid]=useState('');const [arrived,setArrived]=useState('');
  const gap=(minor:number,show:(n:number)=>string,less:string,more:string)=>minor===0?t('as planned'):t(minor<0?less:more,{amount:show(Math.abs(minor))});
  return <li className="fin-card"><h3>{p.payee}</h3><small className="muted">{country(p.country)} · {p.route} · {formatDate(p.pay_on)}</small>
    <dl className="fin-dl"><div><dt>{t('Should arrive')}</dt><dd>{cash(p.arrive_minor,p.currency)}</dd></div><div><dt>{t('Should cost')}</dt><dd>{nativeMoney(p.total_minor)}</dd></div>
      {p.done&&<><div><dt>{t('You paid')}</dt><dd>{nativeMoney(p.done.paid_minor)}</dd></div><div><dt>{t('Arrived')}</dt><dd>{cash(p.done.arrived_minor,p.currency)}</dd></div></>}</dl>
    {p.done?<p className={p.done.matches?'positive':'negative'}>{p.done.matches?t('Everything matched the plan.'):t('Cost: {cost}. Arrived: {arrived}. Ask the bank why.',{cost:gap(p.done.paid_gap_minor,nativeMoney,T('{amount} less than planned'),T('{amount} more than planned')),arrived:gap(p.done.arrived_gap_minor,n=>cash(n,p.currency),T('{amount} less than planned'),T('{amount} more than planned'))})}</p>
      :<details><summary>{t('It is done. Write what happened')}</summary><form onSubmit={e=>{e.preventDefault();void finish(paid,arrived);}}><label>{t('What left your account')} ({currency})<input required inputMode="decimal" value={paid} onChange={e=>setPaid(e.target.value)}/></label>
        <label>{t('What the payee received')} ({p.currency})<input required inputMode="decimal" value={arrived} onChange={e=>setArrived(e.target.value)}/></label><button disabled={busy}>{t('Compare with the plan')}</button></form></details>}</li>;
}
