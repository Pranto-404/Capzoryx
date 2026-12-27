import {useCallback,useEffect,useRef,useState,type FormEvent} from 'react';
import {accountRequest,AuthError} from './api';
import {Auth} from './Auth';
import {RecoveryNotice} from './App';
import {formatDate,formatTime} from './format';
import {Icon} from './Icon';
import {Brand} from './Logo';
import {LanguagePicker,t,T,useI18n} from './i18n';
import {DECLINE_REASONS,ORGANISATION_KINDS} from './lenderDesk';
import LenderView from './LenderView';
import {forgetAll} from './offlineCache';
import {noteSignedIn} from './warm';
import type {Report} from './lenderDesk';
import type {Session} from './types';
import './fin.css';

/* The door for banks and SME foundations. Signing in here opens no shop's books: the desk lists only shops whose owner agreed. */
type Shop={id:string;name:string;status:Status;reasons:string[];asked_again:boolean;shared_at:number;expires_at:number};
type Organisation={name:string;kind:string;role:'admin'|'officer';two_step_required:boolean;two_step_on:boolean;shop_limit:number;share_code?:string;shops?:Shop[];
  members?:{username:string;role:string;two_step:boolean}[];log?:{at:number;username:string;action:string;detail:string}[]};
type Status='new'|'reviewing'|'agreed'|'declined';
const STATUS:Record<Status,string>={new:T('New'),reviewing:T('Looking at it'),agreed:T('Agreed'),declined:T('Declined')};
const ACTIONS:Record<string,string>={created:T('opened the organisation'),opened:T('opened the report of {shop}'),new:T('set {shop} back to new'),reviewing:T('started looking at {shop}'),
  agreed:T('marked {shop} as agreed'),declined:T('marked {shop} as declined'),new_link:T('made a new request link'),two_step_on:T('made two-step sign-in a must'),two_step_off:T('made two-step sign-in optional'),
  invited:T('made a team invitation'),joined:T('joined the team'),removed:T('removed {shop} from the team'),left:T('left the team')};
const IDLE_MINUTES=20;
const TEAM_KEY='capzoryx-team-code';

function takeTeamCode(){
  try{
    const code=decodeURIComponent(location.hash.slice(1));
    if(/^[A-Za-z0-9_-]{20,100}$/.test(code))sessionStorage.setItem(TEAM_KEY,code);
    return sessionStorage.getItem(TEAM_KEY)||'';
  }catch{return '';}
}
const dropTeamCode=()=>{try{sessionStorage.removeItem(TEAM_KEY);}catch{/* optional */}};

export default function PartnerPage(){
  useI18n();
  const [session,setSession]=useState<Session|null>(null);const [ready,setReady]=useState(false);
  const [org,setOrg]=useState<Organisation|null>();const [recovery,setRecovery]=useState('');
  const [error,setError]=useState('');const [notice,setNotice]=useState('');
  const [team,setTeam]=useState(takeTeamCode);
  useEffect(()=>{if(location.hash)history.replaceState(null,'',location.pathname);void accountRequest<Session>('/session').then(setSession,()=>{}).finally(()=>setReady(true));},[]);
  const signOut=useCallback(async(message='')=>{
    try{await accountRequest('/auth/logout',{});}catch{setError(t('Could not sign out. Please retry.'));return;}
    noteSignedIn(false);forgetAll();setSession(null);setOrg(undefined);setError('');setNotice(message);
  },[]);
  const load=useCallback(async()=>{
    try{setOrg((await accountRequest<{organisation:Organisation|null}>('/organisation')).organisation);setError('');}
    catch(e){if(e instanceof AuthError&&e.status===401){setSession(null);setOrg(undefined);}else setError(e instanceof Error?e.message:t('Request failed.'));}
  },[]);
  useEffect(()=>{if(session)void load();},[session,load]);
  // Loan desks share computers, so a desk nobody touches signs itself out.
  useEffect(()=>{
    if(!session)return;
    let timer=0;const rest=()=>{clearTimeout(timer);timer=window.setTimeout(()=>void signOut(t('You were signed out because nobody used this page for {n} minutes.',{n:IDLE_MINUTES})),IDLE_MINUTES*60000);};
    const events=['pointerdown','keydown','scroll'] as const;
    rest();events.forEach(x=>addEventListener(x,rest,{passive:true}));
    return()=>{clearTimeout(timer);events.forEach(x=>removeEventListener(x,rest));};
  },[session,signOut]);
  async function act(path:string,body:unknown):Promise<boolean>{
    try{await accountRequest('/organisation'+path,body);await load();return true;}
    catch(e){setError(e instanceof Error?e.message:t('Request failed.'));return false;}
  }
  if(!ready)return <main className="lender-page"><p role="status">{t('Loading…')}</p></main>;
  if(!session)return <Auth onAuthStart={()=>setNotice('')} joinCode="" notice={notice} onSession={s=>{noteSignedIn(true);setRecovery(s.recovery_code||'');setSession({...s,recovery_code:undefined});}} door={<PartnerStory team={!!team}/>}/>;
  const bar=<><span className="partner-who">{session.username}</span><a className="button secondary small" href="/">{t('My own shop')}</a><button type="button" className="secondary small" onClick={()=>void signOut()}>{t('Sign out')}</button></>;
  const top=<>{recovery&&<RecoveryNotice code={recovery} done={()=>setRecovery('')}/>}{error&&<p className="error banner" role="alert">{error}</p>}</>;
  if(org?.shops)return <>{top}<LenderView organisation={{shops:org.shops,bar,
    load:id=>accountRequest<Report>('/organisation/shops/'+id),
    label:id=>{const s=org.shops!.find(x=>x.id===id);return s?t(STATUS[s.status])+(s.asked_again&&s.status==='new'?' · '+t('asked to look again'):''):'';},
    control:id=>{const s=org.shops!.find(x=>x.id===id);return s&&<Decision key={s.id+s.status} shop={s} act={act}/>;},
    head:<OrganisationHead org={org} act={act}/>,foot:org.role==='admin'?<Team org={org} act={act} reload={load}/>:<Leave org={org} act={act}/>}}/></>;
  return <main className="lender-page"><header><Brand/><div className="partner-bar"><LanguagePicker compact id="partner-language"/>{bar}</div></header>{top}
    {org===undefined?!error&&<p role="status">{t('Loading…')}</p>
      :org?<section className="panel"><h1>{org.name}</h1><p className="notice">{t('Your organisation asks everyone to use two-step sign-in. Turn it on in your account, then come back to this page.')}</p>
        <a className="button" href="/" onClick={()=>{try{sessionStorage.setItem('capzoryx-settings-tab','Security');}catch{/* optional */}}}>{t('Open my account')}</a></section>
      :team?<section className="panel"><h1>{t('Join your team')}</h1><p>{t('You were invited to an organisation’s desk. You will see the shops that shared their summary with it.')}</p>
        <div className="actions"><button type="button" onClick={()=>void act('/join',{code:team}).then(()=>{dropTeamCode();setTeam('');})}>{t('Join the team')}</button><button type="button" className="secondary" onClick={()=>{dropTeamCode();setTeam('');}}>{t('Not now')}</button></div></section>
      :<NewOrganisation act={act}/>}
  </main>;
}

/** The program sorts; a person decides. A yes or a no needs that said out loud, and a no needs reasons the owner can read. */
function Decision({shop,act}:{shop:Shop;act:(path:string,body:unknown)=>Promise<boolean>}){
  const [status,setStatus]=useState<Status>(shop.status);const [reasons,setReasons]=useState<string[]>(shop.reasons);const [person,setPerson]=useState(false);const [busy,setBusy]=useState(false);
  const final=status==='agreed'||status==='declined',changed=status!==shop.status;
  const save=(e:FormEvent)=>{e.preventDefault();setBusy(true);void act('/shops/'+shop.id+'/status',{status,...(final?{decided_by_person:person}:{}),...(status==='declined'?{reasons}:{})}).finally(()=>setBusy(false));};
  return <form className="partner-status" onSubmit={save}>
    {shop.asked_again&&shop.status!=='agreed'&&<p className="notice">{t('The owner asked you to look again. Please let a second person read it if you can.')}</p>}
    <label>{t('Where this request stands. The owner sees this.')}<select value={status} onChange={e=>{setStatus(e.target.value as Status);setPerson(false);}}>{(Object.keys(STATUS) as Status[]).map(x=><option key={x} value={x}>{t(STATUS[x])}</option>)}</select></label>
    {status==='declined'&&(changed?<fieldset className="fin-reasons"><legend>{t('Why? Choose up to four. The owner sees these words.')}</legend>{Object.entries(DECLINE_REASONS).map(([id,label])=><label className="check" key={id}><input type="checkbox" checked={reasons.includes(id)} disabled={!reasons.includes(id)&&reasons.length>3} onChange={e=>setReasons(e.target.checked?[...reasons,id]:reasons.filter(x=>x!==id))}/><span>{t(label)}</span></label>)}</fieldset>
      :<ul className="fin-list">{shop.reasons.map(x=><li key={x}>{t(DECLINE_REASONS[x]??x)}</li>)}</ul>)}
    {final&&changed&&<label className="check"><input type="checkbox" checked={person} onChange={e=>setPerson(e.target.checked)}/><span>{t('A person read this report and decided. The band alone did not.')}</span></label>}
    {changed&&<button disabled={busy||final&&!person||status==='declined'&&!reasons.length}>{t('Save and tell the owner')}</button>}</form>;
}

function PartnerStory({team}:{team:boolean}){
  return <section className="welcome-story partner-story"><Brand/><p className="eyebrow">{t('FOR BANKS, FINANCE COMPANIES AND SME FOUNDATIONS')}</p>
    <h1>{t('See a shop’s cash flow.')} <em>{t('With its owner’s yes.')}</em></h1>
    <p className="welcome-copy">{team?t('Sign in or create an account to join your team’s desk.'):t('Small shops often have no papers a loan desk can read. Their owners keep daily records in Capzoryx and choose to show you a summary.')}</p>
    <ol className="partner-steps"><li><b>{t('Send your request link')}</b><span>{t('One link for your organisation. Send it to any shop that asks you for a loan or a programme place.')}</span></li>
      <li><b>{t('The owner decides')}</b><span>{t('They see your name, choose what to show and for how many days, and can stop it any time.')}</span></li>
      <li><b>{t('Compare on one desk')}</b><span>{t('Average cash left over, months in loss, overdue bills, a safe instalment, and a warning before cash runs short.')}</span></li></ol>
    <ul className="partner-facts"><li><Icon name="check"/>{t('You never see customer names, supplier names or single entries')}</li><li><Icon name="check"/>{t('Shops use Capzoryx free. Organisations pay for the desk after the pilot')}</li><li><Icon name="check"/>{t('It is a screening aid, not a credit score')}</li></ul>
    <a className="button secondary" href="/lender#sample">{t('See a sample desk')}</a></section>;
}

function NewOrganisation({act}:{act:(path:string,body:unknown)=>Promise<boolean>}){
  const [name,setName]=useState('');const [kind,setKind]=useState('bank');const [busy,setBusy]=useState(false);
  const save=(e:FormEvent)=>{e.preventDefault();setBusy(true);void act('',{name:name.trim(),kind}).finally(()=>setBusy(false));};
  return <section className="panel"><h1>{t('Open your organisation’s desk')}</h1><p>{t('Shop owners see this name when you ask them for a summary, together with a note that Capzoryx has not checked it. Use the name they know.')}</p>
    <form className="partner-new" onSubmit={save}><label>{t('Name of the organisation')}<input value={name} onChange={e=>setName(e.target.value)} required minLength={2} maxLength={80} autoComplete="organization"/></label>
      <label>{t('Kind of organisation')}<select value={kind} onChange={e=>setKind(e.target.value)}>{Object.entries(ORGANISATION_KINDS).map(([id,label])=><option key={id} value={id}>{t(label)}</option>)}</select></label>
      <button disabled={busy||name.trim().length<2}>{t('Open the desk')}</button></form>
    <p className="small muted">{t('Joining a team that is already here? Ask its admin for an invitation link instead.')}</p></section>;
}

function OrganisationHead({org,act}:{org:Organisation;act:(path:string,body:unknown)=>Promise<boolean>}){
  const [copied,setCopied]=useState(false);const link=location.origin+'/?share='+org.share_code;
  return <section className="panel"><h1>{org.name}</h1>
    <p>{t('Send this link to a shop owner. When they agree, the shop appears below. Until then you see nothing about it.')}</p>
    <div className="partner-link"><input type="text" readOnly value={link} aria-label={t('Your request link')} spellCheck={false} onFocus={e=>e.target.select()}/>
      <button type="button" onClick={()=>void navigator.clipboard?.writeText(link).then(()=>setCopied(true))}>{copied?t('Copied'):t('Copy link')}</button></div>
    <p className="small muted">{t('Code for the phone: {code}',{code:org.share_code!.replace(/(.{4})(?=.)/g,'$1 ')})}{org.role==='admin'&&<> · <button type="button" className="link" onClick={()=>{setCopied(false);void act('/code',{});}}>{t('Make a new link')}</button></>}</p>
    <p className="small muted">{t('Free during the pilot: {n} of {total} shops in use.',{n:org.shops!.length,total:org.shop_limit})}</p></section>;
}

function Team({org,act,reload}:{org:Organisation;reload:()=>Promise<void>;act:(path:string,body:unknown)=>Promise<boolean>}){
  const [link,setLink]=useState('');const [error,setError]=useState('');
  async function invite(){
    try{setLink(location.origin+'/partner#'+(await accountRequest<{code:string}>('/organisation/invites',{})).code);setError('');await reload();}
    catch(e){setError(e instanceof Error?e.message:t('Request failed.'));}
  }
  return <><section className="panel"><h2>{t('Your team')}</h2>
    <ul className="people">{org.members!.map(m=><li key={m.username}><div><strong>{m.username}</strong><small>{m.role==='admin'?t('Admin'):t('Officer')} · {m.two_step?t('Two-step sign-in is on'):t('Two-step sign-in is off')}</small></div>
      {m.role!=='admin'&&<button type="button" className="secondary small" onClick={()=>void act('/members/remove',{username:m.username})}>{t('Remove')}</button>}</li>)}</ul>
    <div className="actions"><button type="button" onClick={()=>void invite()}>{t('Invite a colleague')}</button></div>{error&&<p className="error" role="alert">{error}</p>}
    {link&&<label>{t('Send this to one colleague. It works once, for 7 days.')}<input type="text" readOnly value={link} spellCheck={false} onFocus={e=>e.target.select()}/></label>}
    <label className="check"><input type="checkbox" checked={org.two_step_required} onChange={e=>void act('/two-step',{required:e.target.checked})}/><span>{t('Everyone must use two-step sign-in')}<small>{t('Turn it on in your own account first. Colleagues without it are locked out of the desk until they add it.')}</small></span></label></section>
    <section className="panel"><h2>{t('Who looked at what')}</h2><ul className="partner-log">{org.log!.map((x,i)=><li key={i}><time>{formatTime(x.at)}</time><span><b>{x.username}</b> {t(ACTIONS[x.action]??x.action,{shop:x.detail})}</span></li>)}</ul></section>
    <Leave org={org} act={act}/></>;
}

function Leave({org,act}:{org:Organisation;act:(path:string,body:unknown)=>Promise<boolean>}){
  const dialog=useRef<HTMLDialogElement>(null),admin=org.role==='admin';
  return <p className="partner-leave"><button type="button" className="link" onClick={()=>dialog.current?.showModal()}>{admin?t('Close this organisation'):t('Leave this organisation')}</button>
    <dialog ref={dialog} className="panel"><h2>{admin?t('Close {name}?',{name:org.name}):t('Leave {name}?',{name:org.name})}</h2>
      <p>{admin?t('Every shop’s access ends at once and your team loses the desk. This cannot be undone.'):t('You will no longer see the shops on this desk.')}</p>
      <div className="actions"><button type="button" className="danger" onClick={()=>{dialog.current?.close();void act('/leave',{});}}>{admin?t('Close it'):t('Leave')}</button><button type="button" className="secondary" onClick={()=>dialog.current?.close()}>{t('Cancel')}</button></div></dialog></p>;
}
