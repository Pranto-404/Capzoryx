import {useEffect,useState,type CSSProperties} from 'react';
import type {Radar} from './CashRadar';
import {useCurrency} from './Currency';
import {formatDate,shortDate} from './format';
import {Icon} from './Icon';
import {t} from './i18n';
import {Listen,useVoice} from './kit';
import './today.css';

type Request=<R,>(path:string,body?:unknown)=>Promise<R>;
type Bill=Radar['receivables'][number];
const FROM=-14,TO=30;
const dayOf=(iso:string)=>Math.round((Date.parse(iso+'T00:00:00')-new Date().setHours(0,0,0,0))/86_400_000);
const at=(day:number)=>`${(Math.max(FROM,Math.min(TO,day))-FROM)/(TO-FROM)*100}%`;

/** Every customer sits on the same stretch of days, so "usually late" is a distance you can see. */
export function CustomerRhythm({request,revision,openBill}:{request:Request;revision:string;openBill:(id:string,remind:boolean)=>void}){
  const {nativeMoney}=useCurrency();
  const voice=useVoice();
  const [bills,setBills]=useState<Bill[]|null>(null);const [error,setError]=useState('');
  useEffect(()=>{let live=true;void request<Radar>('/radar').then(d=>{if(live){setBills(d.receivables);setError('');}}).catch(e=>{if(live)setError(e instanceof Error?e.message:t('Request failed.'));});return()=>{live=false;};},[request,revision]);
  if(error)return <p className="error" role="alert">{error}</p>;
  if(!bills?.length)return null;
  const people=[...new Set(bills.map(b=>b.customer_id))].map(id=>{
    const open=bills.filter(b=>b.customer_id===id).sort((a,b)=>a.due_on.localeCompare(b.due_on));
    return {id,name:open[0].customer||t('Customer'),bill:open[0],count:open.length,owes:open.reduce((n,b)=>n+b.amount_minor,0)};
  }).sort((a,b)=>b.bill.overdue_days-a.bill.overdue_days||b.owes-a.owes);
  const total=bills.reduce((n,b)=>n+b.amount_minor,0),late=people.filter(p=>p.bill.overdue_days>0).length;
  return <section className="panel dues-panel"><div className="dues-total"><div><span className="muted">{t('Customers owe you')}</span><b className="today-sum">{nativeMoney(total)}</b><span className={late?'warn':'positive'}>{late?t('{n} overdue',{n:late}):t('Nobody is late')}</span></div>
      <Listen voice={voice} text={t('Customers owe you {amount}.',{amount:nativeMoney(total)})+' '+(late?t('{name} is {days} days overdue.',{name:people[0].name,days:people[0].bill.overdue_days}):t('Nobody is late'))}/></div>{voice.ask}
    <ul className="dues"><li className="dues-key" aria-hidden="true"><span className="rhythm"><em style={{left:at(0)}}>{t('Today')}</em></span></li>
      {people.map(({id,name,bill,count,owes})=>{
        const due=dayOf(bill.due_on),expected=Math.max(0,dayOf(bill.expected_on)),lag=expected>due,doubtful=bill.status==='doubtful';
        return <li key={id} className={'dues-row is-'+(bill.overdue_days>0?'remind':bill.status==='on_time'?'ok':'watch')}>
          <span className="av" aria-hidden="true">{[...name][0]}</span>
          <div className="who"><b>{name}</b><small>{bill.overdue_days>0?<span className="warn">{t('{days} days overdue',{days:bill.overdue_days})}</span>:bill.basis==='due_date'?t('No payment history yet'):bill.habit_days?t('Usually {days} days late',{days:bill.habit_days}):t('Usually on time')}{count>1&&' · '+t('{n} bills',{n:count})}</small></div>
          <b className="owes">{nativeMoney(owes)}</b>
          <div className="rhythm" dir="ltr" role="img" aria-label={`${t('Due {due}',{due:formatDate(bill.due_on)})}. ${doubtful?t('Not counted: too long overdue'):t('Expected {date}',{date:formatDate(bill.expected_on)})}`}>
            <i className="now" style={{left:at(0)}}/>{lag&&!doubtful&&<i className="lag" style={{left:at(due),width:`calc(${at(expected)} - ${at(due)})`} as CSSProperties}/>}
            {(lag||doubtful)&&<><i className="due" style={{left:at(due)}}/><em className="due-l" style={{left:at(due)}}>{shortDate(bill.due_on)}</em></>}
            {!doubtful&&<><i className={'lands'+(bill.basis==='due_date'?' unsure':'')} style={{left:at(expected)}}/>{expected-due>6||!lag?<em className="lands-l" style={{left:at(expected)}}>{shortDate(bill.expected_on)}</em>:null}</>}</div>
          <div className={count>1?'odds':'odds one-bill'}><small>{t('First bill')}</small><b>{nativeMoney(bill.amount_minor)}</b></div>
          <div className="row-act">{bill.overdue_days>0?<button type="button" onClick={()=>openBill(bill.receivable_id,true)}><Icon name="send"/>{t('Remind')}</button>:<button type="button" className="secondary" onClick={()=>openBill(bill.receivable_id,false)}><Icon name="check"/>{t('Got paid')}</button>}</div>
        </li>;})}</ul>
    <p className="muted small">{t('The notch is the due date. The dot is when this customer usually pays, counted from bills already paid. It is an estimate, not a promise.')}</p>
  </section>;
}
