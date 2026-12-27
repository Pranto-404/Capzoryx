import {useEffect,useState} from 'react';
import {formatTime} from './format';
import {nativeBuild} from './apiBase';
import {DECLINE_REASONS,ORGANISATION_KINDS} from './lenderDesk';
import {forgetShareCode,SHARE_CODE,storedShareCode} from './shareCode';
import {t, T} from './i18n';

type Request=<T,>(path:string,body?:unknown)=>Promise<T>;
type Grant={id:string;lender_name:string;purpose:string;scopes:string[];created_at:number;expires_at:number;
  revoked_at:number|null;last_read_at:number|null;reads:number;status:string|null;reasons:string[];decided_at:number|null;asked_again:boolean};
type Organisation={code:string;name:string;kind:string;created_at:number};
const PROGRESS:Record<string,string>={new:T('Not looked at yet'),reviewing:T('They are looking at it'),agreed:T('They marked it as agreed'),declined:T('They marked it as declined')};
const SCOPES=[
  ['credit_profile',T('Credit summary'),T('Your balance, monthly averages, five checks, a screening band and a safe instalment ceiling')],
  ['monthly_cash_flow',T('Monthly cash flow'),T('Money in and out for each of the last 12 months')],
  ['obligations',T('Bills and dues'),T('Totals of open and overdue supplier bills. No supplier names')],
  ['verification',T('Proof of records'),T('Audit chain check and how fresh the records are')],
] as const;

/** Owner shares a read-only credit view with one bank or SME foundation, for a set time, and can stop it. */
export function LenderAccess({request}:{request:Request}){
  const [grants,setGrants]=useState<Grant[]|null>(null);
  const [name,setName]=useState('');
  const [purpose,setPurpose]=useState('');
  const [days,setDays]=useState(30);
  const [scopes,setScopes]=useState<string[]>(SCOPES.map(s=>s[0]));
  const [token,setToken]=useState('');const [copied,setCopied]=useState(false);
  const site=nativeBuild?'https://capzoryx.vercel.app':location.origin,link=site+'/lender#'+token;
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  // An organisation that signed in sends a link or a code instead of taking a key. The owner sees who it is before agreeing.
  const [asked]=useState(storedShareCode);const [code,setCode]=useState(asked);const [org,setOrg]=useState<Organisation|null>(null);const [shop,setShop]=useState('');
  const plain=code.trim().replace(/^.*share=/i,'').replace(/[\s-]/g,'').toUpperCase();
  const find=()=>run(async()=>{setOrg(null);setOrg({...await request<Omit<Organisation,'code'>>('/workspace/organisation-preview',{code:plain}),code:plain});});
  useEffect(()=>{if(!asked)return;forgetShareCode();void find();document.getElementById('lender-access')?.scrollIntoView();},[]);
  async function load(){setGrants((await request<{grants:Grant[]}>('/workspace/lender-grants')).grants);}
  async function run(action:()=>Promise<void>){
    setBusy(true);setMessage('');
    try{await action();}catch(e){setMessage(e instanceof Error?e.message:t('Request failed.'));}
    finally{setBusy(false);}
  }
  const live=(g:Grant)=>!g.revoked_at&&g.expires_at>Date.now()/1000;
  return <section id="lender-access" className="panel lender-access"><h2>{t('Share with a lender')}</h2>
    <p>{t('Give a bank or SME foundation a read-only credit view for a loan check. They see totals and checks, never your customers, suppliers or single entries. You can stop it any time.')}</p>
    <form onSubmit={e=>{e.preventDefault();void run(async()=>{
      if(org){
        await request('/workspace/organisation-grants',{code:org.code,shop_name:shop.trim(),scopes,days});
        setMessage(t('{name} can now see your summary. You can stop it below.',{name:org.name}));setOrg(null);setCode('');await load();return;
      }
      const made=await request<{token:string}>('/workspace/lender-grants',{lender_name:name.trim(),purpose:purpose.trim(),scopes,days});
      setToken(made.token);setCopied(false);setName('');setPurpose('');await load();
    });}}>
      {org?<div className="invite-card lender-asking"><div><strong>{t('{name} asks to see your shop’s summary',{name:org.name})}</strong>
        <small>{t(ORGANISATION_KINDS[org.kind]??'Other')} · {t('on Capzoryx since {date}',{date:formatTime(org.created_at)})}</small>
        <small className="negative">{t('Capzoryx has not checked who they are. Agree only if you know them and asked for this.')}</small></div>
        <button type="button" className="secondary small" onClick={()=>setOrg(null)}>{t('Not them')}</button></div>
      :<div className="lender-code"><label>{t('Code or link from an organisation (if they sent one)')}<input value={code} onChange={e=>setCode(e.target.value)} autoComplete="off" spellCheck={false} maxLength={200}/></label>
        <button type="button" className="secondary" disabled={busy||!SHARE_CODE.test(plain)} onClick={()=>void find()}>{t('See who it is')}</button></div>}
      {org?<label>{t('Your shop’s name, as they know it')}<input value={shop} onChange={e=>setShop(e.target.value)} required minLength={2} maxLength={80} autoComplete="organization"/></label>:<><label>{t('Lender name')}<input value={name} onChange={e=>setName(e.target.value)} required minLength={2} maxLength={80} placeholder={t('e.g. SME Foundation loan desk')}/></label>
      <label>{t('Why they need it (optional)')}<input value={purpose} onChange={e=>setPurpose(e.target.value)} maxLength={160} placeholder={t('e.g. Working capital loan')}/></label></>}
      <fieldset className="lender-scopes"><legend>{t('What they can see')}</legend>
        {SCOPES.map(([id,label,help])=><label key={id} className="check"><input type="checkbox" checked={scopes.includes(id)}
          onChange={e=>setScopes(e.target.checked?[...scopes,id]:scopes.filter(s=>s!==id))}/><span>{t(label)}<small>{t(help)}</small></span></label>)}
      </fieldset>
      <label>{t('Access lasts')}<select value={days} onChange={e=>setDays(Number(e.target.value))}>
        {[7,14,30,60,90].map(d=><option key={d} value={d}>{t('{n} days',{n:d})}</option>)}</select></label>
      <div className="actions"><button type="submit" disabled={busy||!scopes.length||(org?shop:name).trim().length<2}>{org?t('Agree and share'):t('Create lender access')}</button>
        <button type="button" className="secondary" disabled={busy} onClick={()=>void run(load)}>{t('See who has access')}</button></div>
    </form>
    {token&&<div className="lender-token">
      <label>{t('Send this link to the lender privately. It opens the report and is shown only once.')}<input type="text" readOnly value={link} spellCheck={false} autoComplete="off" onFocus={e=>e.target.select()}/></label>
      <div className="actions"><button type="button" onClick={()=>void navigator.clipboard?.writeText(link).then(()=>setCopied(true))}>{copied?t('Copied'):t('Copy link')}</button><a className="button secondary" href={link} target="_blank" rel="noopener noreferrer">{t('See what they see')}</a></div>
      <details><summary>{t('For bank software')}</summary><label>{t('Key')}<input type="text" readOnly value={token} spellCheck={false} autoComplete="off" onFocus={e=>e.target.select()}/></label>
        <p><small>{t('MCP clients connect to {url}. Other systems can call {rest} with the key as a Bearer token.',{url:site+'/api/mcp',rest:site+'/api/lender/v1/profile'})}</small></p></details>
      <button type="button" className="secondary" onClick={()=>setToken('')}>{t('Hide key')}</button></div>}
    {grants&&(grants.length?<ul className="people">{grants.map(g=><li key={g.id}><div><strong>{g.lender_name}</strong>
      <small>{g.scopes.map(s=>t(SCOPES.find(x=>x[0]===s)?.[1]??s)).join(' · ')}</small>
      <small>{live(g)?t('Until {date}',{date:formatTime(g.expires_at)}):t('Stopped')}{' · '}
        {g.reads?t('Last looked {date}',{date:formatTime(g.last_read_at!)}):t('Not opened yet')}{live(g)&&g.status&&<>{' · '}{t(PROGRESS[g.status]??g.status)}</>}</small>
      {live(g)&&g.status==='declined'&&!!g.reasons.length&&<small>{t('Their reasons:')} {g.reasons.map(r=>t(DECLINE_REASONS[r]??r)).join(' · ')}. {t('The Loans page shows what would change the answer.')}</small>}
      {live(g)&&g.asked_again&&g.status!=='agreed'&&<small>{t('You asked them to look again once.')}</small>}
      {live(g)&&g.status==='declined'&&!g.asked_again&&<button type="button" className="link" disabled={busy} onClick={()=>void run(async()=>{await request('/workspace/organisation-grants/'+g.id+'/ask-again',{});setMessage(t('Sent. They will see that you asked a person to look again.'));await load();})}>{t('Ask a person to look again')}</button>}</div>
      {live(g)&&<button className="secondary" disabled={busy} onClick={()=>void run(async()=>{await request('/workspace/lender-grants/'+g.id+'/revoke',{});setToken('');await load();})}>{t('Stop access')}</button>}
    </li>)}</ul>:<p>{t('No lender has access.')}</p>)}
    {message&&<p role="status">{message}</p>}
  </section>;
}
