import {lazy,Suspense,useEffect,useRef,useState,type FormEvent} from 'react';
import {ApiError} from './api';
import {Icon} from './Icon';
import {useCurrency} from './Currency';
import {DraftCard} from './DraftCard';
import {formatDate,prettyVendor} from './format';
import {Markdown} from './Markdown';
import {speak,stopSpeaking} from './speech';
import {localAnswer,type AssistantAction} from './localAssistant';
import {looksLikeTransaction,parseRecordForDraft} from './recordParser';
import {hisabDraftMessage,hisabPrivacyNote,type HisabDraftResult} from './hisabDraft';
import type {AgentResult,CashEvent,Draft,Forecast,Invoice,Profile,Session,Snapshot} from './types';
import {t,T} from './i18n';

type Props={snapshot:Snapshot|null;forecast:Forecast|null;week:Forecast|null;events:CashEvent[];invoices:Invoice[];session:Session;profile:Profile|null;cloudAvailable:boolean;hisabAvailable:boolean;revision:string;request:<T>(path:string,body?:unknown)=>Promise<T>;onSaved:()=>Promise<void>;onProposal:()=>Promise<void>;onNavigate:(action:AssistantAction)=>void;onClose?:()=>void;visible:boolean};
type BrainButton={label:string;payload:string};
type BrainReply={understood:boolean;text:string;buttons:BrainButton[]};
type Source={kind:'books'|'guide'|'web';title:string;url:string};
type Research={text:string;sources:Source[];web:'used'|'off'|'unavailable'|'empty'};
type Message={id:number;asked?:string;sources?:Source[];web?:Research['web'];role:'user'|'assistant';text:string;quick?:BrainButton[];kind?:'device'|'smart'|'hisab';actions?:AssistantAction[];draft?:Draft;agent?:AgentResult;offTopic?:string;retry?:string};
type AskMode='default'|'off-topic'|'hisab'|'voice'|'research';
const RATES=[0.85,1,1.2];
const saved=(key:string)=>{try{return localStorage.getItem(key);}catch{return null;}};
const save=(key:string,value:string)=>{try{localStorage.setItem(key,value);}catch{/* private window: the choice lasts until the page closes */}};
const VoiceNote=lazy(()=>import('./VoiceNote').then(m=>({default:m.VoiceNote})));
const hints=[T('What is my balance?'),T('I paid Rahman 5000 for freight yesterday'),T('Which loan fits my cash flow?'),T('Which bills are overdue?')];

export default function Assistant({snapshot,forecast,week,events,invoices,session,profile,cloudAvailable,hisabAvailable,revision,request,onSaved,onProposal,onNavigate,onClose,visible}:Props){
  const {currency,digits,nativeMoney:money}=useCurrency();
  const [messages,setMessages]=useState<Message[]>([]);const [task,setTask]=useState('');const [busy,setBusy]=useState(false);
  const [picking,setPicking]=useState(false);const [target,setTarget]=useState('');
  const [voiceOpen,setVoiceOpen]=useState(false);
  const [speakReplies,setSpeakReplies]=useState(false);
  const [readNotice,setReadNotice]=useState('');
  const [reading,setReading]=useState<number|null>(null);const [copied,setCopied]=useState<number|null>(null);
  const [online,setOnline]=useState(()=>saved('capzoryx-online-voice')==='1');const [rate,setRate]=useState(()=>RATES.includes(Number(saved('capzoryx-voice-rate')))?Number(saved('capzoryx-voice-rate')):1);
  const [offerOnline,setOfferOnline]=useState<{id:number;text:string}|null>(null);
  const [deep,setDeep]=useState(false);const [searching,setSearching]=useState(false);const run=useRef(0);const canSpeak='speechSynthesis' in window;
  const lastIntent=useRef('');const nextId=useRef(0);const mounted=useRef(true);const pending=useRef(false);
  const log=useRef<HTMLDivElement>(null);const input=useRef<HTMLTextAreaElement>(null);
  const owner=session.role==='owner';const canAddRecords=owner||session.role==='bookkeeper';const smart=!!profile?.smart_assist&&cloudAvailable;
  const canUseHisab=owner&&hisabAvailable&&currency==='BDT';
  const allowHisabBackup=!!profile?.smart_assist&&!!profile.record_api_fallback;
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;stopSpeaking();};},[]);
  useEffect(()=>{if(visible)input.current?.focus();else{stopSpeaking();setReading(null);}},[visible]);
  useEffect(()=>{
    // A long answer is read from its top, so show the question and the start of the reply, not its last line.
    const box=log.current,last=box?.querySelector<HTMLElement>('.chat-message:last-of-type');
    if(!box)return;
    box.scrollTop=!busy&&last&&last.offsetHeight>box.clientHeight-80?last.offsetTop-box.offsetTop-12:box.scrollHeight;
  },[messages,busy]);
  const add=(...m:Omit<Message,'id'>[])=>setMessages(cur=>[...cur,...m.map(x=>({...x,id:nextId.current++}))].slice(-40));
  const openBills=invoices.filter(i=>i.status==='open');

  async function readAnswer(text:string,id:number,useOnline=online,speed=rate){
    setReadNotice('');setOfferOnline(null);setReading(id);
    const result=await speak(text,{online:useOnline,rate:speed,onEnd:()=>setReading(null)});
    if(result==='speaking')return;
    setReading(null);
    if(result==='online-only')setOfferOnline({id,text});
    else setReadNotice(t('This device has no voice for the reply language. The answer is shown above.'));
  }
  function stopReading(){stopSpeaking();setReading(null);}
  function changeRate(){
    const next=RATES[(RATES.indexOf(rate)+1)%RATES.length];
    setRate(next);save('capzoryx-voice-rate',String(next));
    const current=messages.find(m=>m.id===reading);
    if(current)void readAnswer(current.text,current.id,online,next);
  }
  async function copy(m:Message){
    try{await navigator.clipboard.writeText(m.text.replace(/\*\*/g,'').replace(/^#+ /gm,''));setCopied(m.id);window.setTimeout(()=>setCopied(null),1800);}
    catch{setReadNotice(t('Copying is blocked in this browser. Select the text and copy it.'));}
  }
  /** Stop waiting. The server may still finish, but its late answer is ignored. */
  function stopWaiting(){run.current++;pending.current=false;setBusy(false);setSearching(false);add({role:'assistant',kind:'device',text:t('Stopped.')});input.current?.focus();}
  function newChat(){
    run.current++;pending.current=false;stopReading();setBusy(false);setSearching(false);setMessages([]);setTask('');setReadNotice('');setOfferOnline(null);lastIntent.current='';
    void request('/chat/forget',{}).catch(()=>undefined);
    input.current?.focus();
  }
  async function quick(button:BrainButton){
    const page=/^__open:(.+)__$/.exec(button.payload);
    if(page){onNavigate(page[1] as AssistantAction);return;}
    if(pending.current)return;
    pending.current=true;setBusy(true);add({role:'user',text:button.label});const mine=++run.current;
    try{
      const brain=await request<BrainReply>('/chat/message',{text:button.payload});
      if(mounted.current&&mine===run.current)add({role:'assistant',kind:'device',text:brain.text,quick:brain.buttons});
    }catch(e){if(mounted.current&&mine===run.current)add({role:'assistant',kind:'device',text:e instanceof Error?e.message:t('Request failed.')});}
    finally{if(mine===run.current){pending.current=false;if(mounted.current)setBusy(false);}}
  }
  async function ask(question:string,mode:AskMode='default'){
    const q=question.trim();
    const useHisab=mode==='hisab';
    if(!q||pending.current||(useHisab&&(!canUseHisab||q.length<3||q.length>400)))return;
    pending.current=true;setBusy(true);setSearching(mode==='research');setTask('');stopReading();const mine=++run.current;const current=()=>mounted.current&&mine===run.current;
    add({role:'user',text:q,kind:useHisab?'hisab':undefined});
    function reply(message:Omit<Message,'id'|'role'>){
      if(!current())return;
      add({role:'assistant',asked:q,...message});
      if(mode==='voice'&&speakReplies)void readAnswer(message.text,nextId.current-1);
    }
    try{
      if(useHisab){
        const result=await request<HisabDraftResult>('/assist/hisab',{text:q,consent:true,...(allowHisabBackup?{allow_api_fallback:true}:{})});
        if(current())add({role:'assistant',kind:'hisab',text:hisabDraftMessage(result.source),draft:result.draft});
        return;
      }
      if(mode==='research'){
        const found=await request<Research>('/chat/research',{text:q});
        reply({kind:'smart',text:found.text,sources:found.sources,web:found.web});
        return;
      }
      // 1. A sentence that describes a payment or a bill becomes a draft record to confirm.
      if(canAddRecords&&mode!=='voice'){
        const draft=await parseRecordForDraft(q,{currency,digits});
        if(!current())return;
        if(draft){add({role:'assistant',kind:'device',text:draft.kind==='invoice'?t('I read this as a bill you still have to pay. Check it, then add it to your records.'):draft.direction==='inflow'?t('I read this as money you received. Check it, then add it to your records.'):t('I read this as a payment you made. Check it, then add it to your records.'),draft});return;}
      }
      // Workspace questions can use current balances, forecasts, invoices and help without a cloud model.
      const brain=await request<BrainReply>('/chat/message',{text:q}).catch(()=>null);
      if(!current())return;
      if(brain?.understood&&brain.text){reply({kind:'device',text:brain.text,quick:brain.buttons});return;}
      // 3. Offline or not understood: the on-device assistant.
      const local=localAnswer(q,{snapshot,forecast,week,events,invoices},lastIntent.current);
      if(local.handled){lastIntent.current=local.intent;reply({kind:'device',text:local.text,actions:local.actions});return;}
      const blocked=['security','approval','limit'].includes(local.intent);
      if(blocked){add({role:'assistant',kind:'device',text:local.text});return;}
      // 3. Everything else goes to smart assist, if it is on.
      const offTopic=local.intent==='out_of_domain';
      if(offTopic&&mode!=='off-topic'){add({role:'assistant',kind:'device',text:local.text,offTopic:q});return;}
      if(!smart){add({role:'assistant',kind:'device',text:profile&&!profile.smart_assist?t('I can answer questions about your business right away, for example “আমার ব্যবসা সম্পর্কে বলো”, “বাজার কেমন?” or “কোন পণ্যে লাভ বেশি?”. For other questions, turn on smart assist in Settings.'):t('Smart assist is not available right now. I can still help with your balance, invoices, cash flow, loans and adding records.')});return;}
      if(owner&&mode!=='voice'&&looksLikeTransaction(q)){
        const r=await request<{draft:Draft}>('/assist/extract',{text:q});
        if(!current())return;
        if(r.draft.ok){add({role:'assistant',kind:'smart',text:t('I read this from your message. Check it, then add it to your records.'),draft:r.draft});return;}
      }
      const history=messages.filter(m=>m.kind!=='hisab'&&!m.draft&&!m.agent).slice(-4).map(m=>({role:m.role,text:m.text.slice(0,500)}));
      const r=await request<{answer:string}>('/assist/ask',{question:q,history});
      reply({kind:'smart',text:r.answer});
    }catch(e){
      if(!current())return;
      let text=e instanceof Error?e.message:t('Something went wrong. Please try again.');
      const editableHisabError=useHisab&&e instanceof ApiError&&e.status===422;
      if(useHisab&&e instanceof ApiError&&e.status===503){
        text=t('Hisab-LM is temporarily unavailable. You can send your message normally.');
      }else if(editableHisabError&&e.code==='HISAB_REVIEW_NEEDED'){
        text=t('Hisab-LM could not verify this payment. Check the amount and who paid, then try again or send it normally.');
      }else if(!useHisab&&e instanceof ApiError&&(e.code==='AI_QUOTA_EXHAUSTED'||e.status===503)){
        text=t('Smart assist is busy right now. Please try again in a minute. Your balance, invoices and cash-flow questions still work.');
      }
      if(editableHisabError)setTask(q);
      add({role:'assistant',kind:useHisab?'hisab':'device',text,retry:editableHisabError?undefined:q,web:mode==='research'?'unavailable':undefined});
    }finally{
      if(current()){
        pending.current=false;setBusy(false);setSearching(false);
        if(mode==='voice')log.current?.scrollIntoView({block:'nearest'});
        else input.current?.focus();
      }
    }
  }
  async function prepare(){
    if(!target||pending.current)return;pending.current=true;setBusy(true);setPicking(false);
    const bill=openBills.find(i=>i.invoice_id===target);
    add({role:'user',text:`Prepare a payment for ${bill?bill.invoice_number+' · '+prettyVendor(bill.vendor_id):'this bill'}`});
    try{
      const r=await request<AgentResult>('/agent/tasks',{task:'Review this invoice and prepare it for approval if it is safe to pay.',invoice_id:target,allow_proposal:true,external_ai_consent:true,fallback_ai_consent:false});
      if(mounted.current)add({role:'assistant',kind:'smart',text:r.explanation.join('\n\n'),agent:r});
    }catch(e){if(mounted.current)add({role:'assistant',kind:'device',text:e instanceof Error?e.message:'I could not prepare that payment.'});}
    finally{pending.current=false;if(mounted.current)setBusy(false);}
  }
  return <section className={voiceOpen?'panel chat-panel chat-panel-with-voice':'panel chat-panel'} aria-label={t('Assistant')}>
    <div className="chat-heading"><div className="assistant-orb" aria-hidden="true"><Icon name="spark"/></div><div><h2>{t('Assistant')}</h2><p>{t('Ask a question, or tell me what you paid or received')}</p></div>{!!messages.length&&<button type="button" className="secondary chat-new" onClick={newChat}><Icon name="pen"/>{t('New chat')}</button>}{onClose&&<button className="secondary chat-close" onClick={onClose} aria-label={t('Minimize assistant')}>×</button>}</div>
    <div className="chat-log" ref={log} role="log" aria-label={t('Conversation')} aria-live="polite">
      {!messages.length&&<div className="chat-welcome"><span aria-hidden="true"><Icon name="spark"/></span><h3>{t('How can I help?')}</h3><p>{t('Ask a question, or tell me what you paid or received. I can add records for you, explain your numbers and compare loan offers.')}</p><div className="chat-suggestions">{hints.filter(h=>canAddRecords||!/^I paid/.test(h)).map(h=><button key={h} className="secondary" onClick={()=>void ask(h)}>{t(h)}</button>)}</div></div>}
      {messages.map(m=><article className={'chat-message '+m.role} key={m.id}>
        {m.role==='assistant'&&<small>{t('Assistant')}</small>}
        {m.role==='assistant'?<Markdown text={m.text}/>:<p>{m.text}</p>}
        {!!m.sources?.length&&<details className="chat-sources" open={m.sources.some(v=>v.kind==='web')}><summary>{t('Sources')} · {m.sources.length}</summary><ol>{m.sources.map(v=><li key={v.kind+v.title+v.url}>{v.kind==='books'?t('Your own records in this workspace'):v.kind==='guide'?<>{t('Capzoryx guide')}: {v.title}</>:<a href={v.url} target="_blank" rel="noopener noreferrer nofollow">{v.title}</a>}</li>)}</ol></details>}
        {m.sources&&m.web==='off'&&<small className="muted">{t('Web search was not used. To include it, allow market research in your business details.')}</small>}
        {m.sources&&(m.web==='unavailable'||m.web==='empty')&&<small className="muted">{t('The web search found nothing this time. This answer uses your records and the guide.')}</small>}
        {m.draft&&canAddRecords&&<DraftCard canTrustVendor={owner} compact draft={m.draft} revision={revision} request={request} onSaved={onSaved} onDiscard={()=>setMessages(cur=>cur.map(x=>x.id===m.id?{...x,draft:undefined,text:t('Discarded. Nothing was added.')}:x))}/>}
        {!!m.quick?.length&&<div className="chat-actions">{m.quick.map(b=><button className="secondary" key={b.payload} disabled={busy} onClick={()=>void quick(b)}>{b.label}</button>)}</div>}
        {!!m.actions?.length&&<div className="chat-actions">{m.actions.map(a=><button className="secondary" key={a} onClick={()=>onNavigate(a)}>{({Financing:t('Open Loans'),Data:t('Open Add records'),Audit:t('Open Activity')} as Record<string,string>)[a]||`Open ${a}`}</button>)}</div>}
        {m.offTopic&&smart&&<div className="chat-actions"><button className="secondary" disabled={busy} onClick={()=>void ask(m.offTopic!,'off-topic')}>{t('It is about my business: try anyway')}</button></div>}
        {m.retry&&(m.kind!=='hisab'||canUseHisab)&&<div className="chat-actions"><button className="secondary" disabled={busy} aria-describedby={m.kind==='hisab'?'assistant-hisab-privacy':undefined} onClick={()=>void ask(m.retry!,m.kind==='hisab'?'hisab':m.web?'research':'default')}>{m.kind==='hisab'?t('Retry with Hisab-LM'):t('Try again')}</button></div>}
        {m.agent?.proposal&&<button onClick={()=>void onProposal()}>{t('Open payment approval')}</button>}
        {m.agent&&!!m.agent.limitations.length&&<details><summary>{t('Good to know')}</summary>{m.agent.limitations.map((v,i)=><p key={i}>{v}</p>)}</details>}
        {m.kind==='smart'&&!m.draft&&!m.agent&&<small className="muted">{t('Please double-check important decisions.')}</small>}
        {m.role==='assistant'&&!m.draft&&!m.agent&&<div className="chat-tools">
          <button type="button" aria-label={t('Copy')} title={t('Copy')} onClick={()=>void copy(m)}><Icon name={copied===m.id?'check':'copy'}/></button>
          {canSpeak&&(reading===m.id?<><button type="button" aria-label={t('Stop reading')} title={t('Stop reading')} onClick={stopReading}><Icon name="stop"/></button><button type="button" aria-label={t('Reading speed')} title={t('Reading speed')} onClick={changeRate}>{rate}×</button></>:<button type="button" aria-label={t('Read reply aloud')} title={t('Read reply aloud')} onClick={()=>void readAnswer(m.text,m.id)}><Icon name="speaker"/></button>)}
          {m.asked&&<button type="button" aria-label={t('Try again')} title={t('Try again')} disabled={busy} onClick={()=>void ask(m.asked!,m.sources?'research':'default')}><Icon name="refresh"/></button>}
          {m.asked&&!m.sources&&<button type="button" className="chat-more" disabled={busy} onClick={()=>void ask(m.asked!,'research')}><Icon name="search"/>{t('Explain in detail')}</button>}
        </div>}
        {offerOnline?.id===m.id&&<div className="chat-offer"><p>{t('This device has no offline voice for this language. Your browser has an online voice, but it sends the reply text to the browser’s maker.')}</p><button type="button" onClick={()=>{setOnline(true);save('capzoryx-online-voice','1');void readAnswer(offerOnline.text,offerOnline.id,true);}}>{t('Use the online voice')}</button><button type="button" className="secondary" onClick={()=>setOfferOnline(null)}>{t('Cancel')}</button></div>}
      </article>)}
      {busy&&<p role="status" className="chat-thinking">{searching?t('Reading your records, the guide and, if you allowed it, the web. This can take up to a minute'):t('Thinking')}<span aria-hidden="true" className="chat-dots"><i/><i/><i/></span></p>}
    </div>
    {readNotice&&<p className="muted small" role="status">{readNotice}</p>}
    {picking&&<div className="chat-pick"><label htmlFor="agent-bill">{t('Which bill?')}</label><select id="agent-bill" value={target} onChange={e=>setTarget(e.target.value)}><option value="">{t('Choose a bill')}</option>{openBills.map(i=><option key={i.invoice_id} value={i.invoice_id}>{prettyVendor(i.vendor_id)} · {i.invoice_number} · {money(i.amount_minor)} · due {formatDate(i.due_on)}</option>)}</select><div className="actions"><button disabled={!target||busy} onClick={()=>void prepare()}>{t('Prepare for approval')}</button><button className="secondary" onClick={()=>setPicking(false)}>{t('Cancel')}</button></div></div>}
    {voiceOpen&&visible&&canAddRecords&&<Suspense fallback={<p role="status">{t('Opening voice assistant…')}</p>}>
      <VoiceNote request={request} revision={revision} currency={currency} questionBusy={busy}
        onQuestion={text=>void ask(text,'voice')}
        onSaved={async()=>{add({role:'assistant',kind:'device',text:t('I saved the drafts you selected in this workspace.')});await onSaved();}}/>
    </Suspense>}
    {voiceOpen&&canSpeak&&<div className="chat-voice-options"><label className="check small"><input type="checkbox" checked={speakReplies} onChange={e=>{setSpeakReplies(e.target.checked);if(!e.target.checked)stopReading();}}/>{t('Read voice replies aloud automatically')}</label><label className="check small"><input type="checkbox" checked={online} onChange={e=>{setOnline(e.target.checked);save('capzoryx-online-voice',e.target.checked?'1':'0');}}/>{t('Allow clearer online voices (reply text goes to the browser’s maker)')}</label></div>}
    <form className="chat-compose" onSubmit={(e:FormEvent)=>{e.preventDefault();void ask(task,deep?'research':'default');}}>
      <label htmlFor="agent-task" className="sr-only">{t('Message the assistant')}</label>
      <textarea ref={input} id="agent-task" rows={1} placeholder={deep?t('Ask a question to research in detail…'):t('Ask, or say what you paid…')} maxLength={800} value={task} disabled={busy} onChange={e=>setTask(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();e.currentTarget.form?.requestSubmit();}}}/>
      <div className="chat-compose-row">
        {canAddRecords&&<button type="button" className="chat-chip" aria-expanded={voiceOpen} aria-label={voiceOpen?t('Close voice assistant'):t('Talk to Capzoryx')} onClick={()=>setVoiceOpen(open=>!open)}><Icon name="mic"/>{voiceOpen?t('Close'):t('Talk')}</button>}
        <button type="button" className="chat-chip" aria-pressed={deep} title={t('A longer answer with its sources')} onClick={()=>{setDeep(v=>!v);input.current?.focus();}}><Icon name="search"/>{t('Research')}</button>
        {owner&&!!openBills.length&&smart&&!picking&&<button type="button" className="chat-chip" disabled={busy} onClick={()=>setPicking(true)}>{t('Prepare a payment…')}</button>}
        {canUseHisab&&<button className="chat-chip" type="button" disabled={busy||task.trim().length<3||task.trim().length>400} aria-describedby="assistant-hisab-privacy" onClick={()=>void ask(task,'hisab')}>{t('Use Hisab-LM')}</button>}
        {busy?<button type="button" className="chat-send" aria-label={t('Stop')} onClick={stopWaiting}><Icon name="stop"/></button>:<button className="chat-send" disabled={!task.trim()} aria-label={t('Send message')}><Icon name="send"/></button>}
      </div>
    </form>
    {canUseHisab&&(task.trim().length>2||messages.some(m=>m.kind==='hisab'))&&<p id="assistant-hisab-privacy" className="chat-footnote">{t('Use Hisab-LM')}: {task.trim().length>400?t('Use 400 characters or fewer with Hisab-LM.'):hisabPrivacyNote(allowHisabBackup)}</p>}
    <p className="chat-footnote">{smart?t('Smart assist is on · simple questions are answered on your device'):t('Figures come from your own records · turn on smart assist in Settings for more')}</p>
  </section>;
}
