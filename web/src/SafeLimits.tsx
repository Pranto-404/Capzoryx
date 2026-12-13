import {useState} from 'react';
import {currencyDigits,parseMinor} from './money';
import {t} from './i18n';

export type Policy={reserve_minor:number;payment_limit_minor:number};

/** The two limits every forecast, warning and approval is checked against. */
export function SafeLimits({policy,currency,request,onSaved}:{policy:Policy;currency:string;request:<T,>(path:string,body?:unknown)=>Promise<T>;onSaved:()=>Promise<unknown>}){
  const whole=(minor:number)=>String(minor/10**currencyDigits(currency));
  const [reserve,setReserve]=useState(whole(policy.reserve_minor));
  const [limit,setLimit]=useState(whole(policy.payment_limit_minor));
  const [busy,setBusy]=useState(false);
  const [done,setDone]=useState('');const [problem,setProblem]=useState('');
  const plain=(text:string)=>text.replace(/[,\s]/g,'').replace(/[\u09e6-\u09ef]/g,d=>String(d.charCodeAt(0)-0x9e6));
  async function save(){
    setBusy(true);setDone('');setProblem('');
    try{
      const payment=parseMinor(plain(limit),currency);
      if(!payment)throw new Error(t('The largest payment must be more than zero.'));
      await request('/workspace/limits',{reserve_minor:parseMinor(plain(reserve)||'0',currency),payment_limit_minor:payment});
      await onSaved();setDone(t('Saved.'));
    }catch(e){setProblem(e instanceof Error?e.message:t('Request failed.'));}
    finally{setBusy(false);}
  }
  return <section className="panel settings-section" id="safe-limits"><h2>{t('Your safe limits')}</h2>
    <p className="muted">{t('Capzoryx warns you when a coming day falls below your safe limit. A bill above your largest payment cannot be approved.')}</p>
    <form onSubmit={e=>{e.preventDefault();void save();}}>
      <label htmlFor="safe-reserve">{t('Cash to always keep in hand')} ({currency})</label>
      <input id="safe-reserve" inputMode="decimal" autoComplete="off" value={reserve} onChange={e=>setReserve(e.target.value)}/>
      <label htmlFor="safe-payment">{t('Largest payment you can approve')} ({currency})</label>
      <input id="safe-payment" required inputMode="decimal" autoComplete="off" value={limit} onChange={e=>setLimit(e.target.value)}/>
      <button disabled={busy}>{t('Save limits')}</button></form>
    {done&&<p className="success" role="status">{done}</p>}{problem&&<p className="error" role="alert">{problem}</p>}
  </section>;
}
