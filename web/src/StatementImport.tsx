import {useState,type FormEvent} from 'react';
import {ApiError} from './api';
import {useCurrency} from './Currency';
import {formatCount,formatDate} from './format';
import {t,T} from './i18n';
import './fin.css';

type Request=<R,>(path:string,body?:unknown)=>Promise<R>;
type Match={receivable_id:string;open_minor:number};
type Debt={customer_name:string|null;number:string|null;due_on:string;open_minor:number};
type State='MATCHED'|'NEEDS_REVIEW'|'UNMATCHED'|'REJECTED';
type Row={line:number;day:string|null;signed:number|null;status:'new'|'duplicate'|'review'|'blocked'|'saved';state:State;reason:string|null;review:{matches?:Match[]}|null;match_basis?:'reference'|'amount'|'many'|null;signature?:string};
type Manifest={rows_total:number;rows_review:number;rows_duplicate:number;currency:string};
type Totals={money_in_minor:number;money_out_minor:number;opening_minor:number|null;closing_minor:number|null;difference_minor:number|null};
type Preview={totals:Totals;states:Record<State,number>;mapping:string;file:Manifest;import_id:string;rows:Row[];suggested_receivables:Record<string,Debt>;imported_count:number};
const STATES:Record<State,string>={UNMATCHED:T('New'),NEEDS_REVIEW:T('Please check'),MATCHED:T('Already in your books'),REJECTED:T('Cannot be used')};
const reasons:Record<string,string>={
  ALREADY_IMPORTED:T('Already imported'), UNREADABLE_ROW:T('Check the date, currency and amount.'),
  BALANCE_DISCONTINUITY:T('The change in running balance differs from this amount.'),
  REPEATED_IDENTITY_IN_FILE:T('Multiple rows have the same transaction identity.'),
  REFERENCE_CONFLICT:T('This reference was previously imported with different details.'),
  DATES_OUT_OF_ORDER:T('Statement dates are out of order.'),
  DATE_OUTSIDE_WORKSPACE:T('Date is outside your workspace period.'),
  SIMILAR_CASH_ENTRY:T('A cash entry has the same date and amount.'),
  JOURNAL_NOT_BALANCED:T('Debit and credit are not equal in this entry.'),
  OPENING_BALANCE:T('This is the opening balance, not a movement.'),
};
const errors:Record<string,string>={
  STATEMENT_RECEIVABLE_CHANGED:T('This customer balance changed. Preview the statement again.'),
  STATEMENT_RECEIVABLE_CONFLICT:T('This row was already recorded with a different receivable decision.'),
  STATEMENT_HEADERS_UNKNOWN:T('The statement needs a date column and an amount, debit or credit column.'),
  STATEMENT_PDF_TEXT_REQUIRED:T('Choose a PDF with selectable table text or use a CSV export.'),
  STATEMENT_USE_ONE_SHEET:T('Export one visible worksheet at a time.'),
  STATEMENT_VERIFY_DISTINCT:T('A matching cash entry appeared. Preview the statement again.'),
  STATEMENT_MAPPING_CHANGED:T('Use the same account label and date format as the original import.'),
  STATEMENT_READER_LIMIT:T('This file exceeds the reader limits. Export a smaller statement.'),
  STATEMENT_SIZE_LIMIT:T('This file exceeds the reader limits. Export a smaller statement.'),
  STATEMENT_PDF_PAGE_LIMIT:T('PDF statements can contain up to 30 pages.'),
};
function errorMessage(error:unknown){
  return error instanceof ApiError&&errors[error.code]?t(errors[error.code]):error instanceof Error?error.message:t('Request failed.');
}

async function readFile(file:File){
  if(file.size>3144000)throw new Error(t('Choose a statement smaller than 3 MiB.'));
  const url=await new Promise<string>((resolve,reject)=>{
    const reader=new FileReader();
    reader.onload=()=>resolve(String(reader.result));reader.onerror=()=>reject(new Error(t('The file could not be read.')));
    reader.readAsDataURL(file);
  });
  return url.slice(url.indexOf(',')+1);
}

export default function StatementImport({request,onSaved,businessId,userId,initiallyOpen=false}:{initiallyOpen?:boolean;request:Request;onSaved:()=>Promise<void>;businessId:string;userId:string}){
  const {currency,nativeMoney}=useCurrency();
  const [bank,setBank]=useState('');
  const [file,setFile]=useState<File|null>(null);
  const [order,setOrder]=useState('DMY');const [kind,setKind]=useState<'statement'|'journal'>('statement');
  const [preview,setPreview]=useState<Preview|null>(null);
  const [selected,setSelected]=useState<Set<number>>(new Set());
  const [choices,setChoices]=useState<Record<number,string>>({});
  const [checked,setChecked]=useState<Record<number,boolean>>({});
  const [page,setPage]=useState(0),[busy,setBusy]=useState(false);
  const [notice,setNotice]=useState(''),[error,setError]=useState('');
  function reset(){setChoices({});setChecked({});setPreview(null);setSelected(new Set());setError('');setNotice('');setPage(0);}
  async function inspect(e:FormEvent){
    e.preventDefault();if(!file||busy)return;
    const layout=file.name.split('.').pop()?.toLowerCase();
    if(!layout||!['csv','pdf','xlsx'].includes(layout)){setError(t('Choose a CSV, XLSX or PDF file.'));return;}
    setBusy(true);reset();
    try{
      const data=await request<Preview>('/statements/preview',{layout,currency,kind,date_order:order,account_label:bank,data:await readFile(file),expected_business_id:businessId,expected_user_id:userId});
      setPreview(data);
    }catch(e){setError(errorMessage(e));}
    finally{setBusy(false);}
  }
  const ready=(row:Row)=>!row.match_basis||choices[row.line]==='cash'||(!!choices[row.line]&&checked[row.line]);
  const unresolved=preview?.rows.some(row=>selected.has(row.line)&&!ready(row))??false;
  async function save(){
    if(!preview||busy||!selected.size||unresolved)return;
    setBusy(true);setError('');
    let imported=0;
    try{
      const rows=preview.rows.filter(r=>selected.has(r.line)).map(row=>{
        const choice=choices[row.line];
        const match=choice&&choice!=='cash'?{receivable_id:choice,checked_receivable:checked[row.line]}:{};
        return {line:row.line,body:{row:row.review,signature:row.signature,verified_distinct:row.status==='review',...match}};
      });
      // A part is written whole or not at all, so a lost connection never leaves half of it behind.
      const parts:(typeof rows)[]=[[]];
      for(const row of rows){
        const part=parts[parts.length-1];
        if(part.length>=500||'receivable_id' in row.body&&part.filter(r=>'receivable_id' in r.body).length>=40)parts.push([row]);else part.push(row);
      }
      for(const part of parts){
        await request('/statements/confirm-all',{file:preview.file,import_id:preview.import_id,rows:part.map(r=>r.body)});
        const done=new Set(part.map(r=>r.line));imported+=part.length;
        setPreview(prior=>prior?{...prior,rows:prior.rows.map(item=>done.has(item.line)?{...item,status:'saved'}:item)}:null);
        setSelected(prior=>new Set([...prior].filter(line=>!done.has(line))));
        setNotice(t('Rows recorded: {count}',{count:imported}));
      }
    }catch(e){setError(errorMessage(e));}
    finally{try{if(imported)await onSaved();}finally{setBusy(false);}}
  }
  const pageSize=25;
  const visible=preview?.rows.slice(page*pageSize,(page+1)*pageSize)||[];
  return <details open={initiallyOpen||undefined} className="panel data-entry"><summary>{t('Import a statement or a journal')}</summary>
    <p className="muted">{t('Preview up to 20,000 transactions. Select the cash entries to add. The original file and its descriptions are discarded after the preview.')}</p>
    <p className="small">{t('Not sure about the layout? Start from a sample:')} <a href="/samples/capzoryx-statement-sample.csv" download>{t('bank statement')}</a> · <a href="/samples/capzoryx-journal-sample.csv" download>{t('accountant’s journal')}</a></p>
    <form onSubmit={inspect}>
      <label>{t('What kind of file is it?')}<select value={kind} disabled={busy} onChange={e=>{reset();setKind(e.target.value as 'statement'|'journal');}}>
        <option value="statement">{t('Bank or wallet statement')}</option><option value="journal">{t('Accountant’s journal')}</option></select></label>
      {kind==='journal'&&<p className="small muted">{t('Needs the columns Date, Entry, Account, Debit and Credit. Only lines of cash and bank accounts change your books.')}</p>}
      <label>{t('Account label')}<input required maxLength={64} value={bank} disabled={busy} onChange={e=>{reset();setBank(e.target.value);}}/></label>
      <p className="small muted">{t('Use the same nickname each time you import this account. Leave out account numbers.')}</p>
      <label>{t('Date format')}<select value={order} disabled={busy} onChange={e=>{reset();setOrder(e.target.value);}}>
        <option value="DMY">{t('Day / month / year')}</option><option value="MDY">{t('Month / day / year')}</option></select></label>
      <label>{t('Statement file')} ({currency})<input type="file" accept=".csv,.xlsx,.pdf" required disabled={busy} onChange={e=>{reset();setFile(e.target.files?.[0]||null);}}/></label>
      <button disabled={busy||!file||!bank.trim()}>{t('Preview statement')}</button>
    </form>
    {preview&&<>
      <h3>{t('{count} rows read',{count:formatCount(preview.file.rows_total)})}</h3>
      <ul className="import-states">{(Object.keys(STATES) as State[]).map(s=><li key={s} data-state={s}><b>{formatCount(preview.states[s])}</b><span>{t(STATES[s])}</span></li>)}</ul>
      <dl className="fin-dl"><div><dt>{t('Money in')}</dt><dd>{nativeMoney(preview.totals.money_in_minor)}</dd></div><div><dt>{t('Money out')}</dt><dd>{nativeMoney(preview.totals.money_out_minor)}</dd></div>
        {preview.totals.closing_minor!==null&&<div><dt>{t('Opening → closing balance')}</dt><dd>{nativeMoney(preview.totals.opening_minor!)} → {nativeMoney(preview.totals.closing_minor)}</dd></div>}</dl>
      {preview.totals.difference_minor===null?<p className="muted">{t('The file has no running balance, so the total cannot be checked against it.')}</p>
        :preview.totals.difference_minor===0?<p className="success">{t('The rows add up exactly to the closing balance.')}</p>:<p className="notice">{t('The rows and the closing balance differ by {amount}. A row is missing or could not be read.',{amount:nativeMoney(Math.abs(preview.totals.difference_minor))})}</p>}
      <div className="actions"><button type="button" className="secondary" disabled={busy} onClick={()=>setSelected(new Set(preview.rows.filter(r=>r.status==='new'&&!r.match_basis).map(r=>r.line)))}>{t('Select all new rows')}</button>
        <button type="button" className="secondary" disabled={busy||!selected.size} onClick={()=>setSelected(new Set())}>{t('Select none')}</button></div>
      <ul className="people">{visible.map(row=><li key={row.line}><label className="check"><input type="checkbox" disabled={busy||!['new','review'].includes(row.status)}
        checked={selected.has(row.line)} onChange={e=>{const checked=e.target.checked;setSelected(prior=>{const next=new Set(prior);if(checked)next.add(row.line);else next.delete(row.line);return next;});}}/>
        <span><strong>{t('Row {line}',{line:row.line})} · {row.signed!==null?nativeMoney(row.signed):t('Check source row')}</strong>
          <small>{row.day&&formatDate(row.day)+' · '}{row.status==='saved'?t('Recorded'):t(STATES[row.state])}{row.status!=='saved'&&row.reason&&row.status!=='duplicate'?' · '+t(reasons[row.reason]||row.reason):''}</small>
          {row.status==='review'&&<small>{t('Select only if you verified that this is a separate transaction.')}</small>}</span></label>
        {row.match_basis&&row.status!=='saved'&&<div>
          <p className="small">{row.match_basis==='many'?t('Several bills could match. Check the customer book before recording this row.'):row.match_basis==='reference'?t('The statement reference matches a customer bill.'):t('The amount matches an open customer balance. Check the payer before linking.')}</p>
          <label>{t('Record row {line} as',{line:row.line})}<select disabled={busy} value={choices[row.line]||''} onChange={e=>{
            setChoices({...choices,[row.line]:e.target.value});setChecked({...checked,[row.line]:false});
          }}>
            <option value="">{t('Choose how to record this row')}</option><option value="cash">{t('Cash only')}</option>
            {row.review?.matches?.map(m=>{const debt=preview.suggested_receivables[m.receivable_id];
              return <option key={m.receivable_id} value={m.receivable_id}>{debt.customer_name} · {debt.number||m.receivable_id.slice(-8)} · {nativeMoney(m.open_minor)} · {formatDate(debt.due_on)} · {m.receivable_id.slice(-6)}</option>;})}
          </select></label>
          {choices[row.line]&&choices[row.line]!=='cash'&&<label className="check"><input type="checkbox" disabled={busy}
            checked={!!checked[row.line]} onChange={e=>setChecked({...checked,[row.line]:e.target.checked})}/>
            {t('I checked the payer and bill for row {line}. Apply this receipt to that bill.',{line:row.line})}</label>}
        </div>}</li>)}</ul>
      {unresolved&&<p role="status">{t('Choose cash only or confirm a bill for each selected row with a possible match.')}</p>}
      <div className="form-row"><button type="button" className="secondary" disabled={busy||!page} onClick={()=>setPage(page-1)}>{t('Previous page')}</button>
        <button type="button" className="secondary" disabled={busy||(page+1)*pageSize>=preview.rows.length} onClick={()=>setPage(page+1)}>{t('Next page')}</button>
        <button type="button" disabled={busy||!selected.size||unresolved} onClick={()=>void save()}>{t('Record {count} selected rows',{count:selected.size})}</button></div>
    </>}
    {notice&&<p role="status">{notice}</p>}{error&&<p className="error" role="alert">{error}</p>}
  </details>;
}
