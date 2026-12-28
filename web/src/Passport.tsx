import {apiFetch,nativeBuild} from './apiBase';
import {useEffect, useRef, useState, type PointerEvent} from 'react';
import {Icon} from './Icon';
import {Logo} from './Logo';
import {t, useI18n} from './i18n';
import {currencyDigits} from './api';
import {formatCount, formatDate, formatTime} from './format';
import {anySignal} from './signals';

type Send = <T>(path: string, body?: unknown) => Promise<T>;
type Summary = {id:string; key_id:string; format:string; start:string; as_of:string; issued_at:number; expires_at:number;
  currency:string; balance_minor:number; receipts_minor:number; expenses_minor:number};

function verifierOrigin(origin:string):string {
  if(nativeBuild)return 'https://capzoryx.vercel.app';
  const host=new URL(origin);
  if (host.protocol==='http:' && ['127.0.0.1','localhost','[::1]'].includes(host.hostname)) return host.origin;
  return 'https://capzoryx.vercel.app';
}
export function passportUrl(id:string,origin=location.origin):string {
  if(!/^[a-f0-9]{32}$/.test(id))throw new Error('Invalid passport ID');
  return new URL('/verify/'+id,verifierOrigin(origin)).href;
}

const amount=(minor:number,currency:string)=>new Intl.NumberFormat(document.documentElement.lang,{style:'currency',currency}).format(minor/10**currencyDigits(currency));

/** Fine engraved lines, as on real identity papers. */
const WAVES=Array.from({length:24},(_,k)=>{
  let d='';
  for(let x=-10;x<=610;x+=12)d+=`${d?'L':'M'}${x} ${(200+(k-12)*14+Math.sin(x/62+k*.42)*(26+k*1.4)+Math.sin(x/23-k*.3)*7).toFixed(1)}`;
  return d;
});
/** The day on the reader's own calendar, so the card and the line under it agree. */
const localDay=(seconds:number)=>{const d=new Date(seconds*1000),two=(n:number)=>String(n).padStart(2,'0');return `${d.getFullYear()}-${two(d.getMonth()+1)}-${two(d.getDate())}`;};
function Guilloche(){return <svg className="pp-waves" viewBox="0 0 600 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">{WAVES.map((d,k)=><path key={k} d={d}/>)}</svg>;}

function useQr(id:string|undefined){
  const [qr,setQr]=useState<{id:string;image:string}|null>(null);
  useEffect(()=>{
    if(!id)return;
    let live=true;
    void import('qrcode').then(lib=>lib.toDataURL(passportUrl(id),{margin:1,width:320,color:{dark:'#052015',light:'#f1fff7'}}))
      .then(image=>{if(live)setQr({id,image});}).catch(()=>{/* the link still works without the picture */});
    return()=>{live=false;};
  },[id]);
  return qr&&qr.id===id?qr.image:'';
}

/** The passport as a card: the totals on the front, how to check them on the back. It leans towards the pointer. */
export function PassportCard({report,verified=false}:{report:Summary|null;verified?:boolean}){
  const [turned,setTurned]=useState(false);
  const card=useRef<HTMLDivElement>(null);
  const qr=useQr(report?.id);
  const lean=(e:PointerEvent<HTMLDivElement>)=>{
    if(e.pointerType==='touch')return;
    const r=e.currentTarget.getBoundingClientRect();
    card.current?.style.setProperty('--lx',((e.clientX-r.left)/r.width).toFixed(3));
    card.current?.style.setProperty('--ly',((e.clientY-r.top)/r.height).toFixed(3));
  };
  const rest=()=>{card.current?.style.removeProperty('--lx');card.current?.style.removeProperty('--ly');};
  const days=report?Math.max(0,Math.ceil((report.expires_at*1000-Date.now())/86400000)):0;
  const life=report?Math.min(100,Math.max(0,(report.expires_at*1000-Date.now())/((report.expires_at-report.issued_at)*10))):0;
  const until=report?formatDate(localDay(report.expires_at)):'';
  const number=report?report.id.slice(0,12).toUpperCase().replace(/(.{4})(?=.)/g,'$1 '):'';
  const value=(minor:number|undefined)=>report&&minor!==undefined?amount(minor,report.currency):'—';
  return <div className="pp">
    <div className="pp-scene" onPointerMove={lean} onPointerLeave={rest} onPointerCancel={rest}>
      <div ref={card} className={'pp-card'+(turned?' turned':'')+(report?'':' blank')}>
        <section className="pp-face" inert={turned} aria-label={t('Cash-flow passport')}><Guilloche/><span className="pp-foil" aria-hidden="true"/>
          <div className="pp-head"><Logo size={40}/><div><b>{t('Cash-flow passport')}</b><small>{report?`${formatDate(report.start)} — ${formatDate(report.as_of)}`:'Capzoryx Copilot'}</small></div></div>
          <div className="pp-main"><small>{t('Cash balance')}</small><strong>{value(report?.balance_minor)}</strong></div>
          <dl className="pp-facts"><div><dt>{t('Money received')}</dt><dd>{value(report?.receipts_minor)}</dd></div><div><dt>{t('Money spent')}</dt><dd>{value(report?.expenses_minor)}</dd></div></dl>
          <div className="pp-foot">{qr?<img className="pp-qr" src={qr} width="104" height="104" alt={t('QR code to check the current passport')}/>:<span className="pp-qr" aria-hidden="true"/>}
            <div>{report?<><span className="pp-seal"><Icon name="check"/>{verified?t('Signature verified'):t('Signed')}</span>
              <p>{t('Valid until {date}',{date:until})}</p><span className="pp-life" aria-hidden="true"><i style={{width:`${life}%`}}/></span><small>{t('{count} days left',{count:formatCount(days)})}</small></>
              :<p>{t('Create your passport and it appears here, ready to share.')}</p>}</div></div>
          <p className="pp-lines" aria-hidden="true">{`CZ<CASHFLOW<PASSPORT${'<'.repeat(30)}`}<br/>{report?`${report.id.slice(0,16).toUpperCase()}<${report.currency}<${report.as_of.replaceAll('-','')}${'<'.repeat(20)}`:'<'.repeat(50)}</p>
        </section>
        <section className="pp-face pp-back" inert={!turned} aria-label={t('How it is checked')}><Guilloche/>
          <div className="pp-head"><span className="pp-tick"><Icon name="Passport"/></span><div><b>{t('How it is checked')}</b><small>{t('Passport number')} <span className="pp-mono">{number||'—'}</span></small></div></div>
          <ol className="pp-steps"><li>{t('Scan the code or open the link.')}</li><li>{t('The browser checks the signature against our public key.')}</li><li>{t('An expired or revoked passport does not open.')}</li></ol>
          <dl className="pp-facts"><div><dt>{t('Issued')}</dt><dd>{report?formatDate(localDay(report.issued_at)):'—'}</dd></div><div><dt>{t('Signing key')}</dt><dd className="pp-mono">{report?.key_id||'—'}</dd></div></dl>
          <p className="pp-note"><Icon name="Passport"/>{t('Only totals are shown. No customer names, phone numbers or single payments.')}</p>
        </section>
      </div>
    </div>
    <button type="button" className="secondary small pp-turn" onClick={()=>setTurned(v=>!v)}><Icon name="refresh"/>{turned?t('Show the front'):t('Turn the card')}</button>
  </div>;
}

export function PassportManager({request}: {request: Send}) {
  const [cards, setCards] = useState<Summary[]>([]);
  const [picked,setPicked]=useState('');
  const [asking,setAsking]=useState<'create'|'revoke'|null>(null);
  const [copied,setCopied]=useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    let current = true;
    request<{passports:Summary[]}>('/passport/list').then(result => {if (current) setCards(result.passports);})
      .catch(() => {if (current) setError(t('Could not load passport links.'));}).finally(() => {if (current) setLoading(false);});
    return () => {current = false;};
  }, []); // WorkspaceContent remounts when the workspace or member changes.
  const card=cards.find(c=>c.id===picked)||cards[0]||null;

  async function change(action:'create'|'revoke') {
    setBusy(true);setError('');
    try {
      if (action==='revoke'&&card) {
        await request('/passport/revoke', {id:card.id});
        setCards(rows => rows.filter(row => row.id !== card.id));
      } else if(action==='create') {
        const made = await request<Summary>('/passport/create', {});
        setCards(rows => [made, ...rows]);setPicked(made.id);
      }
      setAsking(null);
    } catch {setError(t('Could not update the passport. Check your connection and signing configuration.'));}
    finally {setBusy(false);}
  }
  async function copy(id:string){
    try{await navigator.clipboard.writeText(passportUrl(id));setCopied(true);window.setTimeout(()=>setCopied(false),2000);}
    catch{setError(t('Could not copy. Open the passport and copy its address.'));}
  }
  return <section className="panel pp-page"><div className="pp-left"><PassportCard key={card?.id||'none'} report={card}/></div>
    <div className="pp-right"><h2>{t('Show a lender how your shop is doing')}</h2>
      <p>{t('Anyone with the link can see the cash balance and recent receipt and expense totals. Links expire after 90 days and can be revoked here.')}</p>
      {error && <p role="alert" className="error">{error}</p>}
      {asking?<div className="pp-ask" role="group" aria-label={t('Please confirm')}><p>{asking==='revoke'?t('Revoke this passport? Its link and printed QR code will stop verifying.')
          :t('Create a public passport? Anyone with its link can read the balance and recent totals until expiry or revocation.')}</p>
        <div className="actions"><button className={asking==='revoke'?'danger':undefined} disabled={busy} onClick={()=>void change(asking)}>{busy?t('Working…'):asking==='revoke'?t('Yes, revoke'):t('Yes, create')}</button>
          <button className="secondary" disabled={busy} onClick={()=>setAsking(null)}>{t('Cancel')}</button></div></div>
      :card?<><div className="actions pp-actions"><button onClick={()=>void copy(card.id)}>{copied?t('Copied'):t('Copy link')}</button>
          <a className="button secondary" href={passportUrl(card.id)} target="_blank" rel="noopener noreferrer">{t('View passport')}</a></div>
        <div className="actions pp-more"><button className="secondary small" onClick={()=>setAsking('create')}>{t('Create a new one')}</button><button className="secondary small" onClick={()=>setAsking('revoke')}>{t('Revoke link')}</button></div></>
      :<div className="actions"><button disabled={busy||loading} onClick={()=>setAsking('create')}>{t('Create a signed passport')}</button></div>}
      {cards.length>1&&<><h3>{t('Your passports')}</h3><ul className="pp-list">{cards.map(c=><li key={c.id}><button type="button" aria-pressed={c.id===card?.id} onClick={()=>{setPicked(c.id);setAsking(null);}}>
        <span>{formatDate(c.start)} — {formatDate(c.as_of)}</span><small>{t('Expires {time}',{time:formatTime(c.expires_at)})}</small></button></li>)}</ul></>}
    </div>
  </section>;
}

const bytes = (value:string) => Uint8Array.from(atob(value), char => char.charCodeAt(0));

async function readVerified(id:string, signal:AbortSignal):Promise<Summary> {
  const [data, keys] = await Promise.all([
    apiFetch('/api/public/passport/' + id, {credentials:'omit', cache:'no-store', signal}),
    fetch(nativeBuild?'/passport-keys.json':'/.well-known/capzoryx-passport-key.json', {credentials:'omit', cache:'no-store', signal})
  ]);
  if (!data.ok || !keys.ok) throw Error();
  const {canonical, signature} = await data.json();
  if(typeof canonical!=='string'||canonical.length>4096||typeof signature!=='string')throw Error();
  const summary = JSON.parse(canonical) as Summary;
  if(summary.id!==id||summary.format!=='capzoryx-passport-v1'||typeof summary.key_id!=='string'
     ||!/^\d{4}-\d{2}-\d{2}$/.test(summary.start)||!/^\d{4}-\d{2}-\d{2}$/.test(summary.as_of)
     ||summary.start>summary.as_of||!/^[A-Z]{3}$/.test(summary.currency)
     ||![summary.balance_minor,summary.receipts_minor,summary.expenses_minor,summary.issued_at,summary.expires_at].every(Number.isSafeInteger)
     ||summary.receipts_minor<0||summary.expenses_minor<0||summary.expires_at<=summary.issued_at)throw Error();
  const registry=await keys.json();
  if(!registry||!Object.hasOwn(registry,summary.key_id)||typeof registry[summary.key_id]!=='string')throw Error();
  const raw=registry[summary.key_id];
  const key = await crypto.subtle.importKey('raw', bytes(raw), {name:'Ed25519'}, false, ['verify']);
  if (!await crypto.subtle.verify('Ed25519', key, bytes(signature), new TextEncoder().encode(canonical))
    || summary.expires_at * 1000 <= Date.now()) throw Error();
  return summary;
}

export function VerifyPassport({id}: {id:string}) {
  useI18n();
  const [summary, setSummary] = useState<Summary|null>(null);
  const [failed, setFailed] = useState(false);
  const [printing,setPrinting]=useState(false);
  const [retry,setRetry]=useState(0);
  const printRequested=useRef(false);
  const report=summary?.id===id?summary:null;
  useEffect(() => {
    let live=true, revision=0, controller:AbortController|undefined, timer:number|undefined;
    let printFrame=0;
    function conceal(){
      revision++;controller?.abort();clearTimeout(timer);cancelAnimationFrame(printFrame);
      printRequested.current=false;setPrinting(false);setSummary(null);
    }
    async function check(){
      controller?.abort();clearTimeout(timer);
      const attempt=++revision;
      controller=new AbortController();
      setSummary(null);setFailed(false);
      try{
        const signal=anySignal([controller.signal,AbortSignal.timeout(15000)]);
        const current=await readVerified(id,signal);
        if(!live||attempt!==revision)return;
        if(current.expires_at*1000<=Date.now())throw Error();
        setSummary(current);
        // Recheck active tabs periodically and always at expiration, on focus and before printing.
        timer=window.setTimeout(check,Math.min(60000,current.expires_at*1000-Date.now()));
        if(printRequested.current){
          printRequested.current=false;
          printFrame=requestAnimationFrame(()=>{if(live&&attempt===revision)window.print();});
        }
      }catch{
        if(live&&attempt===revision){setSummary(null);setFailed(true);printRequested.current=false;}
      }finally{if(live&&attempt===revision)setPrinting(false);}
    }
    const changed=()=>{if(document.hidden)conceal();else void check();};
    const disconnected=()=>{conceal();setFailed(true);};
    changed();
    window.addEventListener('pagehide',conceal);window.addEventListener('focus',changed);
    window.addEventListener('pageshow',changed);document.addEventListener('visibilitychange',changed);
    window.addEventListener('online',changed);window.addEventListener('offline',disconnected);
    return ()=>{live=false;revision++;controller?.abort();clearTimeout(timer);cancelAnimationFrame(printFrame);
      window.removeEventListener('pagehide',conceal);window.removeEventListener('focus',changed);
      window.removeEventListener('pageshow',changed);document.removeEventListener('visibilitychange',changed);
      window.removeEventListener('online',changed);window.removeEventListener('offline',disconnected);};
  }, [id,retry]);
  return <main className="passport-page">
    {report ? <><h1 className="sr-only">{t('Cash-flow passport')}</h1><p className="pp-ok" role="status"><Icon name="check"/>{t('Signature verified')}</p>
      <PassportCard report={report} verified/>
      <p className="muted">{t('Based on records entered in the workspace. This document does not verify bank balances or creditworthiness.')}</p>
      <p className="muted">{t('Expires {time}', {time:formatTime(report.expires_at)})}</p>
      <button className="secondary passport-print" disabled={printing} onClick={()=>{printRequested.current=true;setPrinting(true);setRetry(n=>n+1);}}>{t('Print or save PDF')}</button>
    </> : <article className="panel"><p className="eyebrow">Capzoryx</p><h1>{t('Cash-flow passport')}</h1><p role="status">{failed ? t('This passport could not be verified. It may have expired or been revoked.') : t('Verifying signature…')}</p>{failed&&<button type="button" className="secondary" onClick={()=>setRetry(n=>n+1)}>{t('Try again')}</button>}</article>}
  </main>;
}
