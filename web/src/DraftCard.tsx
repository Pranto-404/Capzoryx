import {Icon} from './Icon';
import {useRef,useState} from 'react';
import {currencyDigits,fxRate,parseMinor} from './api';
import {convertMinor} from './currencyView';
import {slug} from './recordParser';
import {prettyVendor,todayIso} from './format';
import type {Draft} from './types';
import {T,t} from './i18n';

// What recordParser.ts may ask the owner to check, listed here so that each one is translated.
export const DRAFT_WARNINGS=[
  T('Please confirm the date: kal can mean yesterday or tomorrow.'),T('No due date was given, so 30 days after the bill date was used.'),T('Add the supplier name before saving.'),
  T('No invoice number was given; one was made up from the date. Please check.'),T('Check the direction: it could be money in or money out.'),
  // From the bill photo reader on the server (assist.py).
  T('Two AI readers saw different totals on this photo. Please check the amount against your photo.'),T('Only one AI could read this photo. Please check the amount against your photo.'),
  T('A figure on this bill may be misread. Please check the amount against your photo.'),T('The items on the bill do not add up to the total. Please check the amount against your photo.'),
  T('Part of this bill is already paid, so only what is still due is filled in.'),T('The photo is hard to read. A sharper, well-lit photo gives better results.'),T('Please double-check these details against your photo.'),
  T('Two AI readers saw a different bill number or date. Please check them against your photo.'),T('This bill is more than six months old. Please check the year.'),
  T('The bill date was in the future, so today was used.'),T('No due date was found; 30 days after the bill date was used.'),
  T('No invoice number was found; one was made up from the date. Please check.'),T('The date is in the future, so this is saved as scheduled.'),
  T('This money has not come in yet, so it is saved as expected.'),T('The date is in the future, so this is saved as planned.'),
];

type Props={draft:Draft;revision:string;request:<T>(path:string,body?:unknown)=>Promise<T>;onSaved:()=>Promise<void>|void;onDiscard:()=>void;canTrustVendor:boolean;compact?:boolean};
const major=(minor:number,currency:string)=>{const d=currencyDigits(currency);return (minor/10**d).toFixed(d);};

/** A suggestion read from a photo or a sentence. Nothing is saved until the owner checks it and presses Save. */
export function DraftCard({draft,revision,request,onSaved,onDiscard,canTrustVendor,compact}:Props){
  const currency=draft.workspace_currency;
  const [kind,setKind]=useState(draft.kind);
  // A bill in another currency starts empty: its figure must never be saved as if it were in this one.
  const [amount,setAmount]=useState(draft.currency_mismatch?'':major(draft.amount_minor,currency));const [rate,setRate]=useState('');
  const [date,setDate]=useState(draft.effective_on);const [due,setDue]=useState(draft.due_on??draft.effective_on);
  const [vendor,setVendor]=useState(draft.vendor_name||(draft.vendor_id&&draft.vendor_id!=='unknown-vendor'?prettyVendor(draft.vendor_id):''));
  const [number,setNumber]=useState(draft.invoice_number||'');const [memo,setMemo]=useState(draft.memo);
  const [direction,setDirection]=useState(draft.direction||'outflow');const [status,setStatus]=useState(draft.status||'cleared');
  const [allow,setAllow]=useState(false);
  const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [done,setDone]=useState(false);
  const attempt=useRef<{signature:string;id:string}|null>(null);
  const today=todayIso();
  const billed=major(draft.amount_minor,currency);
  async function convert(){
    setError('');setBusy(true);
    try{
      const live=await fxRate(draft.currency,currency);
      setAmount(major(Number(convertMinor(parseMinor(billed,draft.currency),draft.currency,currency,live.rate)),currency));
      const shown=String(Number(Number(live.rate).toPrecision(5)));setRate(shown);
      setMemo(m=>`${draft.currency} ${billed} @ ${shown}. ${m.replace(/^[A-Z]{3} [\d.]+ @ [\d.]+\. /,'')}`.slice(0,200));
    }catch(e){setError(e instanceof Error?t(e.message):t('Live exchange rates are not reachable right now.'));}
    finally{setBusy(false);}
  }
  async function save(){
    setError('');
    try{
      const minor=parseMinor(amount,currency);if(minor<=0)throw new Error(t('Amount must be greater than zero.'));
      let fields:Record<string,unknown>;
      if(kind==='invoice'){
        const id=slug(vendor);if(!id)throw new Error(t('Enter the supplier name.'));
        if(!number.trim())throw new Error(t('Enter the invoice number.'));
        if(date>today)throw new Error(t('The bill date cannot be in the future.'));
        if(due<date)throw new Error(t('The due date cannot be before the bill date.'));
        fields={kind:'invoice',amount_minor:minor,effective_on:date,vendor_id:id,invoice_number:number.trim(),due_on:due,memo:memo.slice(0,2000),trust_vendor:canTrustVendor&&allow};
      }else{
        const effective=date>today&&status==='cleared'?'scheduled':status;
        fields={kind:'cash',amount_minor:minor,effective_on:date,direction,status:effective,memo:memo.slice(0,2000)};
      }
      const body={expected_revision:revision,...fields};
      const signature=JSON.stringify(body);
      if(attempt.current?.signature!==signature)attempt.current={signature,id:crypto.randomUUID()};
      setBusy(true);
      await request('/workspace/records',{...body,request_id:attempt.current.id});
      setDone(true);await onSaved();
    }catch(e){setError(e instanceof Error?e.message:t('Could not save. Please check the details.'));}
    finally{setBusy(false);}
  }
  if(done)return <div className="draft-card saved" role="status"><strong><Icon name="check"/> {t('Added to your records.')}</strong><p className="small muted">{t('It now appears in your balance, forecast and activity.')}</p></div>;
  return <div className={'draft-card'+(compact?' compact':'')}>
    <div className="draft-head"><strong>{t('Check and add this')}</strong>{draft.confidence!==null&&<span className="badge">{draft.confidence>=0.8?t('Looks clear'):t('Please double-check')}</span>}</div>
    {draft.warnings.map((w,i)=><p className="notice small" key={i}>{t(w)}</p>)}
    {draft.currency_mismatch&&<div className="notice small" role="status"><p>{t('This bill is for {a} {amount}. Your books are in {b}, so type the {b} amount or use today’s rate.',{a:draft.currency,b:currency,amount:billed})}</p>
      {rate?<p className="muted">{t('1 {a} = {rate} {b}. The bank or the supplier may use another rate.',{a:draft.currency,b:currency,rate})}</p>
        :<div className="actions"><button className="secondary" disabled={busy} onClick={()=>void convert()}>{t('Use today’s rate')}</button></div>}</div>}
    <div className="form-grid">
      <label>{t('What is it')}
        <select value={kind} onChange={e=>setKind(e.target.value as 'cash'|'invoice')}><option value="cash">{t('Money paid or received')}</option><option value="invoice">{t('A bill I still have to pay')}</option></select></label>
      <label>{t('Amount ({currency})',{currency})}<input inputMode="decimal" value={amount} onChange={e=>setAmount(e.target.value)}/></label>
      {kind==='cash'?<>
        <label>{t('Money')}<select value={direction} onChange={e=>setDirection(e.target.value as 'inflow'|'outflow')}><option value="outflow">{t('Paid out')}</option><option value="inflow">{t('Received')}</option></select></label>
        <label>{t('Date')}<input type="date" value={date} onChange={e=>setDate(e.target.value)}/></label>
        <label>{t('Status')}<select value={status} onChange={e=>setStatus(e.target.value as 'cleared'|'scheduled')}><option value="cleared">{t('Already happened')}</option><option value="scheduled">{t('Planned')}</option></select></label>
      </>:<>
        <label>{t('Supplier')}<input value={vendor} onChange={e=>setVendor(e.target.value)} maxLength={80}/></label>
        <label>{t('Invoice number')}<input value={number} onChange={e=>setNumber(e.target.value)} maxLength={80}/></label>
        <label>{t('Bill date')}<input type="date" max={today} value={date} onChange={e=>setDate(e.target.value)}/></label>
        <label>{t('Due date')}<input type="date" min={date} value={due} onChange={e=>setDue(e.target.value)}/></label>
      </>}
    </div>
    <label>{t('Note')}<input value={memo} maxLength={200} onChange={e=>setMemo(e.target.value)}/></label>
    {kind==='invoice'&&canTrustVendor&&<label className="check"><input type="checkbox" checked={allow} onChange={e=>setAllow(e.target.checked)}/>{t('Allow payments to this supplier (a second person must still approve each one).')}</label>}
    {error&&<p className="error" role="alert">{error}</p>}
    <div className="actions"><button disabled={busy} onClick={()=>void save()}>{busy?t('Saving…'):t('Add to my records')}</button><button className="secondary" disabled={busy} onClick={onDiscard}>{t('Discard')}</button></div>
  </div>;
}
