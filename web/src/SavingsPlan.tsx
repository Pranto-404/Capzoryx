import {useEffect,useRef,useState,type FormEvent} from 'react';
import {asciiDigits} from './digits';
import {useCurrency} from './Currency';
import {formatCount} from './format';
import {t,T} from './i18n';
import {problem,type Request} from './MoneyChecks';
import './fin.css';

type Year={year:number;inflation_bps:number;deposit_bps:number;shares_bps:number};
type Basis={full_months:number;expenses_minor:number;surplus_minor:number;spare_minor:number;history:Year[];source:string|null};
type End={end_minor:number;real_minor:number;reached:boolean};
type Mix={name:string;risky_share_pct:number;scenarios:Record<'low'|'mid'|'high',End>;not_for_you:string[];monthly_needed_minor:number;bad_year_minor:number;past:{first:number;last:number;end_minor:number;reached:boolean}[]};
type Step={step:'cushion'|'loan'|'too_much';missing_minor?:number;target_minor?:number;loan_bps?:number;deposit_bps?:number;surplus_minor?:number;monthly_minor?:number};
type Plan={paid_in_minor:number;goal_minor:number;first:Step[];mixes:Mix[];full_months:number};

/** "12.5" to 1250. A minus sign is allowed, because a bad year is below zero. */
export function parseBps(text:string):number{
  const m=/^([-−]?)(\d{1,3})(?:\.(\d{1,2}))?$/.exec(asciiDigits(text).trim().replace('%',''));
  if(!m)throw new Error(t('Write each yearly rate as a number such as 8 or 8.5.'));
  return (m[1]?-1:1)*(Number(m[2])*100+Number((m[3]??'').padEnd(2,'0')));
}
const mean=(a:number[])=>Math.round(a.reduce((x,y)=>x+y,0)/a.length),shown=(bps:number)=>String(bps/100);
const MIX:Record<string,[string,string]>={deposit:[T('All in a deposit'),T('Bank deposit or savings certificate')],some:[T('A little at risk'),T('{n}% in something that can fall, the rest in a deposit')],more:[T('More at risk'),T('{n}% in something that can fall, the rest in a deposit')]};
const WHY:Record<string,string>={needed_soon:T('You may need this money early.'),too_short:T('Less than three years is too short to wait out a fall.'),would_stop:T('You said you would stop if it fell. That turns a fall into a loss.'),too_short_for_more:T('This much risk needs five years or more.')};

export default function SavingsPlan({request,openGoals}:{request:Request;openGoals:()=>void}){
  const {currency,nativeMoney:money,parseMinor}=useCurrency();
  const [basis,setBasis]=useState<Basis|null>(null);const [plan,setPlan]=useState<Plan|null>(null);const [error,setError]=useState('');const [busy,setBusy]=useState(false);
  const [f,setF]=useState({goal:'',start:'0',monthly:'',years:'5',cushion:'3',soon:'no',fell:'stop',loan:'',deposit:'',low:'',mid:'',high:'',inflation:''});
  const result=useRef<HTMLHeadingElement>(null);
  const set=(key:keyof typeof f)=>(e:{target:{value:string}})=>{setF(x=>({...x,[key]:e.target.value}));setPlan(null);};
  useEffect(()=>{void request<Basis>('/plan/basis').then(b=>{
    setBasis(b);const last=b.history.at(-1),shares=b.history.map(y=>y.shares_bps).sort((x,y)=>x-y),half=Math.floor(shares.length/2);
    if(last)setF(x=>({...x,deposit:shown(last.deposit_bps),inflation:shown(last.inflation_bps),low:shown(mean(shares.slice(0,half))),mid:shown(mean(shares)),high:shown(mean(shares.slice(-half)))}));
  }).catch(e=>setError(problem(e)));},[]);// eslint-disable-line react-hooks/exhaustive-deps
  async function work(e:FormEvent){
    e.preventDefault();setBusy(true);setError('');
    try{
      const years=Number(asciiDigits(f.years));if(!(years>=.5&&years<=20))throw new Error(t('Choose a time between half a year and 20 years.'));
      const goal=parseMinor(f.goal);if(goal<=0)throw new Error(t('Amount must be greater than zero.'));
      setPlan(await request<Plan>('/plan/savings',{goal_minor:goal,start_minor:parseMinor(f.start||'0'),monthly_minor:parseMinor(f.monthly||'0'),months:Math.round(years*12),cushion_months:Number(f.cushion),
        needed_soon:f.soon==='yes',if_it_fell:f.fell,loan_rate_bps:f.loan.trim()?parseBps(f.loan):0,deposit_bps:parseBps(f.deposit),risky_low_bps:parseBps(f.low),risky_mid_bps:parseBps(f.mid),risky_high_bps:parseBps(f.high),inflation_bps:parseBps(f.inflation||'0')}));
      requestAnimationFrame(()=>result.current?.focus());
    }catch(x){setError(problem(x));}finally{setBusy(false);}
  }
  const pct=(bps:number)=>formatCount(bps/100)+'%';
  const step=(s:Step)=>s.step==='cushion'?t('Keep a cushion first: {target} for bad months. You are {missing} short of it.',{target:money(s.target_minor!),missing:money(s.missing_minor!)})
    :s.step==='loan'?t('Pay down the loan first. It costs {loan} a year and a deposit earns {deposit}.',{loan:pct(s.loan_bps!),deposit:pct(s.deposit_bps!)})
    :t('Your books leave about {surplus} in an average month. Saving {monthly} would come out of the shop’s cash.',{surplus:money(s.surplus_minor!),monthly:money(s.monthly_minor!)});
  const rate=(key:'deposit'|'low'|'mid'|'high'|'inflation',label:string)=><label>{t(label)}<input required inputMode="text" value={f[key]} onChange={set(key)}/></label>;
  return <div className="fin">
    <section className="panel" aria-labelledby="plan-title"><h2 id="plan-title">{t('Plan a savings goal')}</h2>
      <p className="muted fin-note">{t('For the profit you take home, not the money the shop runs on. Capzoryx does the sums. It does not sell anything, name a product or tell you what to buy.')}</p>
      {basis&&basis.full_months>0&&<p className="notice">{t('From your books: about {surplus} is left in an average month, and {spare} is free above your safety reserve.',{surplus:money(basis.surplus_minor),spare:money(basis.spare_minor)})}</p>}
      <form onSubmit={e=>void work(e)}>
        <div className="form-grid">
          <label>{t('How much do you need?')} ({currency})<input required inputMode="decimal" value={f.goal} onChange={set('goal')}/></label>
          <label>{t('In how many years?')}<input required inputMode="decimal" value={f.years} onChange={set('years')}/></label>
          <label>{t('Already saved')} ({currency})<input inputMode="decimal" value={f.start} onChange={set('start')}/></label>
          <label>{t('You can put in each month')} ({currency})<input required inputMode="decimal" value={f.monthly} onChange={set('monthly')}/></label>
          <label>{t('Yearly interest on a loan you have, in % (leave empty if none)')}<input inputMode="decimal" value={f.loan} onChange={set('loan')}/></label>
          <label>{t('Months of costs to keep untouched')}<select value={f.cushion} onChange={set('cushion')}>{[0,1,2,3,6,12].map(n=><option key={n} value={n}>{formatCount(n)}</option>)}</select></label>
          <label>{t('Could you need this money early?')}<select value={f.soon} onChange={set('soon')}><option value="no">{t('No')}</option><option value="yes">{t('Yes')}</option></select></label>
          <label>{t('If it lost a quarter of its value, you would')}<select value={f.fell} onChange={set('fell')}><option value="stop">{t('Take it out')}</option><option value="wait">{t('Wait')}</option><option value="more">{t('Put in more')}</option></select></label>
        </div>
        <details className="how-it-works" open={!!basis&&!basis.history.length}><summary>{t('Yearly rates used, in % (change them)')}</summary>
          {!!basis?.history.length&&<p className="muted small">{t('Deposit and prices start from the last year in the table below. The risky figures are the average of the three worst years, of all six, and of the three best. They are the past, not a promise.')}</p>}
          <div className="fin-three">{rate('deposit',T('Deposit'))}{rate('inflation',T('Prices rise by'))}<span/>{rate('low',T('Risky part, bad'))}{rate('mid',T('Risky part, middle'))}{rate('high',T('Risky part, good'))}</div></details>
        {error&&<p className="error" role="alert">{error}</p>}
        <button disabled={busy}>{busy?t('Working…'):t('Work it out')}</button></form></section>
    {plan&&<section className="panel" aria-labelledby="plan-result"><h2 id="plan-result" ref={result} tabIndex={-1}>{t('Three ways to do it')}</h2>
      {!!plan.first.length&&<div className="notice"><strong>{t('Before you start')}</strong><ul className="fin-list">{plan.first.map(s=><li key={s.step}>{step(s)}</li>)}</ul></div>}
      <p>{t('You would put in {amount} of your own money in all.',{amount:money(plan.paid_in_minor)})}</p>
      <ul className="fin-cards">{plan.mixes.map(m=><li key={m.name} className="fin-card"><h3>{t(MIX[m.name][0])}</h3><small className="muted">{t(MIX[m.name][1],{n:formatCount(m.risky_share_pct)})}</small>
        <strong className={m.scenarios.mid.reached?'positive':undefined}>{money(m.scenarios.mid.end_minor)}</strong>
        <small>{m.scenarios.mid.reached?t('Reaches your goal in the middle case'):t('Misses your goal in the middle case')} · {t('worth {amount} at today’s prices',{amount:money(m.scenarios.mid.real_minor)})}</small>
        <dl className="fin-dl">{m.risky_share_pct>0&&<><div><dt>{t('If things go badly')}</dt><dd>{money(m.scenarios.low.end_minor)}</dd></div><div><dt>{t('If things go well')}</dt><dd>{money(m.scenarios.high.end_minor)}</dd></div></>}
          <div><dt>{t('Needed each month for the goal')}</dt><dd>{money(m.monthly_needed_minor)}</dd></div>
          <div><dt>{t('One very bad year could take')}</dt><dd className={m.bad_year_minor<0?'negative':undefined}>{m.bad_year_minor?money(-m.bad_year_minor):t('Nothing')}</dd></div></dl>
        {m.not_for_you.length?<><b className="negative">{t('Does not suit your answers')}</b><ul>{m.not_for_you.map(w=><li key={w}>{t(WHY[w]??w)}</li>)}</ul></>:<p className="muted">{t('Nothing in your answers speaks against it. That is not advice to do it.')}</p>}
        {!!m.past.length&&<details><summary>{t('In real past years')}</summary><dl className="fin-dl">{m.past.map(p=><div key={p.first}><dt>{p.first===p.last?p.first:p.first+'–'+p.last}</dt><dd>{money(p.end_minor)}</dd></div>)}</dl></details>}</li>)}</ul>
      <p className="muted small fin-note">{t('Tax and fees are left out, and money in a bank or in shares is not always safe. You choose, and you can walk away: nothing is bought or saved here. For buying shares or funds, speak to a licensed adviser.')}</p>
      <div className="actions"><button type="button" className="secondary" onClick={openGoals}>{t('Start a goal box for it')}</button></div></section>}
    {!!basis?.history.length&&<section className="panel"><details className="how-it-works"><summary>{t('Six real years in Bangladesh')}</summary>
      <div className="table-wrap"><table className="fin-years"><thead><tr><th>{t('Year')}</th><th>{t('Prices rose')}</th><th>{t('Deposits paid')}</th><th>{t('Dhaka share index')}</th></tr></thead><tbody>{basis.history.map(y=><tr key={y.year}><th scope="row">{y.year}</th><td>{pct(y.inflation_bps)}</td><td>{pct(y.deposit_bps)}</td><td className={y.shares_bps<0?'negative':undefined}>{pct(y.shares_bps)}</td></tr>)}</tbody></table></div>
      <p className="muted small">{t('Sources: World Bank for prices and deposit rates. Year-end DSEX index from BRAC EPL Research and Dhaka Stock Exchange, without dividends, tax or fees.')}</p></details></section>}
  </div>;
}
