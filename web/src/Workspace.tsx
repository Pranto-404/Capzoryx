import {SafeLimits,type Policy} from './SafeLimits';
import {ANDROID_APP_URL,androidPhone,apiFetch,installedApp,nativeBuild} from './apiBase';
import {CaptureSync,InstallControl} from './Pwa';
import {PassportManager} from './Passport';
import {NotificationInbox} from './NotificationInbox';
import {Brand} from './Logo';
import {ReadOnlyTokens} from './ReadOnlyTokens';
import {LenderAccess} from './LenderAccess';
import {storedShareCode} from './shareCode';
import {QuickTour} from './QuickTour';
import {LazyBoundary} from './LazyBoundary';
import {ThemeButton} from './Theme';
import {Icon} from './Icon';
import {SidebarSearch} from './SidebarSearch';
import './frame.css';
import './phone.css';
import {CustomerRhythm} from './CustomerRhythm';
import {calm} from './kit';
import type {ShopData,ShopProps} from './Shop';
import type {Decision} from './Today';
import {dockFor,isFirst,page as pageOf,pagesFor,type Tab} from './nav';
import {CashBriefing} from './CashBriefing';
import {AgentReview} from './AgentReview';
import {Dashboard} from './Dashboard';
import {GapFixPanel} from './GapFixPanel';
import {CashChart} from './Charts';
import {CurrencyProvider,CurrencyControls,useCurrency,usePreferredCurrency} from './Currency';
import {bootReady} from './Boot';
import {recall} from './offlineCache';
import {lazy,Suspense,useEffect,useRef,useState,useCallback,type ReactNode,type KeyboardEvent} from 'react';
import {flushSync} from 'react-dom';
import type {JournalBooks} from './journal';
import {ApiError,client,accountRequest,currencyDigits,fxRate} from './api';
import type {Audit,Forecast,Invoice,Profile,Proposal,Session,Snapshot,CashEvent,WorkspaceItem,NextCollection} from './types';
import {ImportEvidence} from './ImportEvidence';
import {sampleBusiness} from './sampleBusiness';
import {Receivables} from './Receivables';
import {DataEntry} from './DataEntry';
import {Financing} from './Financing';
import {QuickAdd} from './QuickAdd';
import {TelegramLink} from './TelegramLink';
import {SmsInbox,PhoneSms,GetAndroidApp} from './SmsInbox';
import {Avatar} from './Avatar';
import {formatDate,formatTime,noteText,prettyVendor,roleLabel,shortDate,workspaceLabel} from './format';
import {t,T,LanguagePicker,useI18n,hasChosenLanguage} from './i18n';
import './serverText';
import {anySignal} from './signals';

const AndroidReminders=lazy(()=>import('./AndroidReminders'));
const WalletPayments=lazy(()=>import('./WalletPayments'));
const StatementImport=lazy(()=>import('./StatementImport'));
const CashCorrections=lazy(()=>import('./CashCorrections'));
const KhataPage=lazy(()=>import('./KhataPage'));
const Settings=lazy(()=>import('./Settings'));
const Assistant=lazy(()=>import('./Assistant'));
const Payroll=lazy(()=>import('./Payroll'));
const AdvisorPanel=lazy(()=>import('./AdvisorPanel').then(m=>({default:m.AdvisorPanel})));
const InsightsPanel=lazy(()=>import('./InsightsPanel').then(m=>({default:m.InsightsPanel})));
const Outlook=lazy(()=>import('./MoneyChecks').then(m=>({default:m.Outlook})));
const CashGap=lazy(()=>import('./CashGap').then(m=>({default:m.CashGap})));
const MoneyWatch=lazy(()=>import('./MoneyChecks').then(m=>({default:m.MoneyWatch})));
const CreditView=lazy(()=>import('./MoneyChecks').then(m=>({default:m.CreditView})));
const SavingsPlan=lazy(()=>import('./SavingsPlan'));
const PayAbroad=lazy(()=>import('./PayAbroad'));
const MarketPanel=lazy(()=>import('./MarketPanel').then(m=>({default:m.MarketPanel})));
const Counter=lazy(()=>import('./Shop').then(m=>({default:m.Counter})));
const Goals=lazy(()=>import('./Shop').then(m=>({default:m.Goals})));
const Stock=lazy(()=>import('./Shop').then(m=>({default:m.Stock})));
const Story=lazy(()=>import('./Shop').then(m=>({default:m.Story})));
const BusinessSetup=lazy(()=>import('./BusinessSetup').then(m=>({default:m.BusinessSetup})));
const CashRadar=lazy(()=>import('./CashRadar').then(m=>({default:m.CashRadar})));
const VoiceNote=lazy(()=>import('./VoiceNote').then(m=>({default:m.VoiceNote})));
const BusinessData=lazy(()=>import('./BusinessData').then(m=>({default:m.BusinessData})));
function CorrectionSummary({payload}:{payload:Record<string,unknown>}){
  const {nativeMoney}=useCurrency();
  function describe(value:unknown){
    if(!value||typeof value!=='object')return t('Voided');
    const entry=value as Pick<CashEvent,'direction'|'status'|'effective_on'|'amount_minor'>;
    return [entry.effective_on,entry.direction==='inflow'?t('Money in'):t('Money out'),nativeMoney(entry.amount_minor),entry.status==='scheduled'?t('Planned / expected'):t('Already received / spent')].join(' · ');
  }
  return <small>{t('Previous entry: {entry}',{entry:describe(payload.previous)})}<br/>{t('Correction: {entry}',{entry:describe(payload.replacement)})}</small>;
}
function Basis({count}:{count:number}){return <p className="small muted">{t('Based on {count} of your records.',{count})}</p>;}
function Notes({values}:{values:string[]}){return <details className="how-it-works"><summary>{t('How this forecast works')}</summary><ul className="notes">{values.map((v,i)=><li key={i}>{t(v)}</li>)}</ul></details>;}
function Metric({label,value,hint}:{label:string;value:number;hint?:string}){const {money}=useCurrency();return <article className="metric"><p>{label}</p><strong className={value<0?'negative':''}>{money(value)}</strong>{hint&&<small>{hint}</small>}</article>;}
/** A page change moves only the page: the menu and the dock hold still. Browsers without view transitions keep the short entrance. */
const canGlide=()=>'startViewTransition' in document&&!calm()&&document.visibilityState==='visible';
let gliding=0;
function glide(change:()=>void){
  if(!canGlide()){change();return;}
  const root=document.documentElement;gliding++;root.classList.add('vt-route');
  const move=document.startViewTransition(()=>{flushSync(change);});
  move.ready.catch(()=>{});
  void move.finished.catch(()=>{}).finally(()=>{if(--gliding===0)root.classList.remove('vt-route');});
}
/** Phones get the dock and the More sheet, in the browser as in the installed app. */
function useNarrow(){
  const query='(max-width:760px)';
  const [narrow,setNarrow]=useState(()=>window.matchMedia(query).matches);
  useEffect(()=>{const m=window.matchMedia(query);const on=()=>setNarrow(m.matches);m.addEventListener('change',on);return()=>m.removeEventListener('change',on);},[]);
  return narrow;
}
function Panel({title,children}:{title:string;children:ReactNode}){return <section className="panel"><h2>{title}</h2>{children}</section>;}

type WorkspaceProps={holdSetup?:boolean;token:string;session:Session;logout:()=>void;expired:()=>void;changeSession:(session:Session)=>void};
export default function Workspace(props:WorkspaceProps){
  const [currency,setCurrency]=useState('BDT');
  return <CurrencyProvider currency={currency} fetchRate={(from,to)=>fxRate(from,to)} storageKey={`safeledger-currency-view-v2:${props.session.user_id}:${props.session.business_id}`}><WorkspaceContent {...props} setCurrency={setCurrency}/></CurrencyProvider>;
}

const AUDIT_TEXT:Record<string,string>={PAYROLL_SALARIES_PAID:T('Salaries paid.'),PAYROLL_BONUS_PAID:T('Bonus paid.'),PAYROLL_EMPLOYEE_ADDED:T('Employee added.'),PAYROLL_EMPLOYEE_STATUS:T('Employee marked as left or back.'),PAYROLL_INVITE_CREATED:T('Payslip link made.'),PAYROLL_INVITE_ACCEPTED:T('Employee opened their payslip link.'),
  LENDER_ACCESS_GRANTED:T('Summary shared with a lender.'),LENDER_ACCESS_REVOKED:T('A lender’s access stopped.'),PASSPORT_ISSUED:T('Passport made.'),PASSPORT_REVOKED:T('Passport cancelled.'),MCP_READ_TOKEN_CREATED:T('Read-only token made.'),MCP_READ_TOKEN_REVOKED:T('Read-only token stopped.'),
  ENTRY_CHECKED:T('Decided on an entry in Money watch.'),ABROAD_PLANNED:T('Kept a plan to pay abroad.'),ABROAD_SETTLED:T('Compared a payment abroad with its plan.'),LENDER_ASKED_AGAIN:T('Asked an organisation to look again.'),LENDER_DECIDED:T('An organisation answered your request.'),
  FEATURE_CHANGED:T('A setting was changed.'),
  BUSINESS_PROFILE_SAVED:T('Business details saved.'),BUSINESS_PROFILE_COMPLETED:T('Business details finished.'),BUSINESS_DATA_ADDED:T('Business data added.'),BUSINESS_DATA_DELETED:T('Business data removed.'),MARKET_QUOTE_ADDED:T('Market price added.'),MARKET_RESEARCH_STARTED:T('Market research started.'),GAP_PLAN_ACCEPTED:T('Cash plan accepted.'),CHAT_RECORD_CONFIRMED:T('Record saved from the assistant.'),
  COLLECTION_REMINDER_APPROVED:T('Payment reminder approved.'),COLLECTION_TASK_UPDATED:T('Collection task updated.'),STATEMENT_ROW_IMPORTED:T('Statement row added.'),STATEMENT_ROWS_IMPORTED:T('Statement rows added.'),PAYMENT_CONFIRMED:T('Wallet payment confirmed.'),PAYMENT_DISMISSED:T('Wallet payment dismissed.'),PAYMENT_SHARED:T('Wallet message added.'),PAYMENT_PROFILE_CHANGED:T('Merchant details changed.'),PUSH_SUBSCRIBED:T('Phone alerts turned on.'),PUSH_REVOKED:T('Phone alerts turned off.'),SMS_FEED_CREATED:T('SMS forwarding turned on.'),SMS_FEED_REMOVED:T('SMS forwarding turned off.'),TELEGRAM_LINK_CONFIRMED:T('Telegram connected.'),
  GOAL_ADDED:T('Goal box made.'),GOAL_MOVED:T('Money moved in or out of a goal box.'),GOAL_CLOSED:T('Goal box closed.'),STOCK_ADDED:T('Item put on the shelf.'),STOCK_MOVED:T('Stock changed.'),STOCK_REMOVED:T('Item removed from the shelf.'),REFILL_PLANNED:T('Refill planned.'),HOME_LIMIT_SET:T('Home money limit changed.'),LIMITS_CHANGED:T('Safe limits changed.'),CASH_CORRECTED:T('Cash correction recorded.'),CUSTOMER_ADDED:T('Customer saved.'),CUSTOMER_PHONE_REMOVED:T('Phone number erased.'),RECEIVABLE_ADDED:T('Receivable saved.'),RECEIVABLE_SETTLED:T('Receipt recorded.'),IMPORTED:T('Records imported'),RECORD_ADDED:T('Record added'),PROPOSED:T('Payment prepared for approval'),APPROVED:T('Payment approved'),REJECTED:T('Payment rejected'),EXECUTED:T('Payment recorded'),EXPIRED:T('A payment proposal expired'),DENIED:T('An action was blocked'),IDEMPOTENT_REPLAY:T('A repeated approval was ignored'),FINANCING_ANALYZED:T('Loan offers compared'),INVITATION_CREATED:T('Invitation created'),WORKSPACE_JOINED:T('Someone joined this workspace'),WORKSPACE_CREATED:T('Workspace created'),CURRENCY_CHANGED:T('Currency changed'),PAYEE_PERMISSION_CHANGED:T('Supplier permission changed'),ACCOUNT_RECOVERED:T('Account recovered'),MEMBER_REMOVED:T('Someone was removed'),MEMBER_ROLE_CHANGED:T('A role was changed'),MEMBER_LEFT:T('Someone left this workspace')};

const ownerSearch=['payroll','business','customers','market','insights','counter','goals','stock','story','passport'];
function WorkspaceContent({token,session,logout,expired,changeSession,setCurrency,holdSetup}:WorkspaceProps&{setCurrency:(currency:string)=>void}){
  const notificationScope=session.business_id+'/'+session.user_id;
  useEffect(()=>{
    if(nativeBuild)void import('./nativePush').then(push=>push.resumeNativePush(notificationScope)).catch(()=>{});
  },[notificationScope]);
  const {currency,money,nativeMoney,parseMinor}=useCurrency();
  const [chatOpen,setChatOpen]=useState(false);const [chatLoaded,setChatLoaded]=useState(new URLSearchParams(location.search).get('open')==='ask');
  const chatButton=useRef<HTMLButtonElement>(null);
  function closeChat(){setChatOpen(false);chatButton.current?.focus();}
  const [tab,showTab]=useState<Tab>(()=>{
    const params=new URLSearchParams(location.search);
    const open=params.get('open');
    return open==='bill'?'Data':open==='ask'?'Assistant':params.get('view')==='activity'?'Alerts':session.role==='owner'&&storedShareCode()?'Settings':'Overview';
  });
  const tabNow=useRef(tab);
  // Each page is a step in the browser's history, so Back returns to the page before instead of leaving the workspace.
  const setTab=useCallback((next:Tab)=>{
    if(next===tabNow.current)return;
    tabNow.current=next;
    if(!nativeBuild)history.pushState({...history.state,capzoryxPage:next},'');
    glide(()=>showTab(next));
  },[]);
  useEffect(()=>{
    if(nativeBuild)return;
    history.replaceState({...history.state,capzoryxPage:tabNow.current},'');
    const back=(e:PopStateEvent)=>{const next=(e.state as {capzoryxPage?:Tab}|null)?.capzoryxPage;if(next&&next!==tabNow.current){tabNow.current=next;glide(()=>showTab(next));}};
    window.addEventListener('popstate',back);return()=>window.removeEventListener('popstate',back);
  },[]);
  const tourNavigate=useCallback((page:string)=>{setTab(page as Tab);if(page==='Assistant')setChatLoaded(true);setSelected(null);setChatOpen(false);},[setTab]);
  const [nextCollection,setNextCollection]=useState<NextCollection|null>(null);
  const focusTarget=useRef<string|null>(null);
  const [moreOpen,setMoreOpen]=useState(false);
  const narrow=useNarrow();
  const phone=installedApp||narrow;
  // On a phone, Add records shows one way at a time instead of every form in one long page.
  const [way,setWay]=useState<'say'|'photo'|'form'|'file'>(()=>new URLSearchParams(location.search).get('open')==='bill'?'photo':'say');
  const [simple,setSimpleView]=useState(()=>{try{return localStorage.getItem('capzoryx-simple')==='1';}catch{return false;}});
  const setSimple=(on:boolean)=>{setSimpleView(on);try{localStorage.setItem('capzoryx-simple',on?'1':'0');}catch{/* lasts for this visit */}window.scrollTo({top:0});};
  const [low,setLow]=useState<ShopData['items']>([]);const [odd,setOdd]=useState(0);
  const [sheet,setSheet]=useState(false);  // the app's "More" sheet
  const [secondPerson,setSecondPerson]=useState(true);  // an approver exists, so the owner cannot approve alone
  useEffect(()=>{
    if(!sheet)return;
    const key=(e:globalThis.KeyboardEvent)=>{if(e.key==='Escape')setSheet(false);};
    document.addEventListener('keydown',key);
    document.querySelector<HTMLElement>('.app-sheet-user')?.focus();
    return ()=>document.removeEventListener('keydown',key);
  },[sheet]);
  const [offlineAt,setOfflineAt]=useState(0);  // the app is showing data saved on the phone at this time
  useEffect(()=>{
    if(!installedApp)return;
    const saved=(e:Event)=>setOfflineAt((e as CustomEvent<number>).detail);const live=()=>setOfflineAt(0);
    window.addEventListener('capzoryx:offline-data',saved);window.addEventListener('capzoryx:live-data',live);
    return ()=>{window.removeEventListener('capzoryx:offline-data',saved);window.removeEventListener('capzoryx:live-data',live);};
  },[]);
  const back=useRef({tab:'Overview' as string,sheet:false,chat:false});
  // Android back: close the sheet or chat, then go Home, then leave the app.
  useEffect(()=>{
    if(!nativeBuild)return;
    let remove:(()=>void)|undefined;let live=true;
    void import('@capacitor/app').then(async({App})=>{
      const handle=await App.addListener('backButton',()=>{
        const now=back.current;
        if(now.sheet)setSheet(false);
        else if(now.chat)setChatOpen(false);
        else if(now.tab!=='Overview'){setTab('Overview');setSelected(null);}
        else void App.minimizeApp();
      });
      if(live)remove=()=>void handle.remove();else void handle.remove();
    }).catch(()=>{});
    return ()=>{live=false;remove?.();};
  },[]);
  const [dismissed,setDismissed]=useState(()=>{try{return localStorage.getItem('capzoryx-email-nudge')==='hidden';}catch{return false;}});
  // A new page starts at the top with a short entrance, unless a deep link is scrolling to a target.
  useEffect(()=>{
    setMoreOpen(false);
    if(!focusTarget.current)window.scrollTo({top:0});
    const main=document.getElementById('workspace');
    if(main&&!canGlide()){main.classList.remove('page-enter');void main.offsetWidth;main.classList.add('page-enter');}
  },[tab]);
  const [openStatement,setOpenStatement]=useState(false);
  function showDashboardDestination(page:Tab,target='workspace-title'){
    focusTarget.current=target;
    setOpenStatement(target==='statement-review');
    if(page==='Data')setWay(target==='statement-review'?'file':target==='quick-text'?'photo':'say');
    if(page==='Invoices')setQuery('');
    setTab(page);
  }
  useEffect(()=>{
    const id=focusTarget.current;
    if(id)document.getElementById(id)?.focus();
    focusTarget.current=null;
  },[tab]);
  const [snapshot,setSnapshot]=useState<Snapshot|null>(null);
  const shown=useRef(false);shown.current=!!snapshot;
  const [invoices,setInvoices]=useState<Invoice[]>([]);
  const [events,setEvents]=useState<CashEvent[]>([]);
  const [proposals,setProposals]=useState<Proposal[]>([]);
  const [audit,setAudit]=useState<Audit|null>(null);
  const [week,setWeek]=useState<Forecast|null>(null);
  const [forecast,setForecast]=useState<Forecast|null>(null);
  const [baselineMonth,setBaselineMonth]=useState<Forecast|null>(null);
  const [error,setError]=useState('');const [message,setMessage]=useState('');
  useEffect(()=>{if(!message)return;const id=window.setTimeout(()=>setMessage(''),6000);return()=>window.clearTimeout(id);},[message]);
  const [busy,setBusy]=useState(true);const [missing,setMissing]=useState(false);const [exporting,setExporting]=useState(false);
  const [policy,setPolicy]=useState<Policy|null>(null);
  const [reserve,setReserve]=useState('0');const [delay,setDelay]=useState('0');
  const [query,setQuery]=useState('');const [selected,setSelected]=useState<Proposal|null>(null);
  const [revision,setRevision]=useState('');
  const [profile,setProfile]=useState<Profile|null>(null);
  const setPreferredCode=usePreferredCurrency();const {setLanguage}=useI18n();
  useEffect(()=>{setPreferredCode(profile?.display_currency||'USD');},[profile?.display_currency,setPreferredCode]);
  useEffect(()=>{if(profile?.language&&profile.language!=='en'&&!hasChosenLanguage())setLanguage(profile.language);},[profile?.language,setLanguage]);
  const [lists,setLists]=useState<{workspaces:WorkspaceItem[];cleared:WorkspaceItem[]}>({workspaces:[],cleared:[]});
  const [cloudAvailable,setCloudAvailable]=useState(false);
  const [voiceNoteSpeech,setVoiceNoteSpeech]=useState(false);
  const [hisabAvailable,setHisabAvailable]=useState(false);
  const scope=useRef(new AbortController());
  const reload=useRef<()=>Promise<void>>(async()=>{});
  const request=useCallback(<T,>(path:string,body?:unknown)=>client(token,scope.current.signal,expired)<T>(path,body).catch((e:unknown)=>{
    // Someone else changed the books meanwhile. Load the new ones, so pressing the button again works.
    if(e instanceof ApiError&&e.status===409&&/^(DATA|SOURCE|SNAPSHOT_DATE)_CHANGED/.test(e.code))void reload.current();
    throw e;
  }),[token,expired]);
  // Owners without a finished business profile get the setup wizard once per session; "Finish later" keeps a banner instead.
  const laterKey='capzoryx-setup-later:'+session.business_id;
  const [setup,setSetup]=useState<{step:number;completed:boolean;open:boolean}|null>(null);
  const [answering]=useState(()=>!!storedShareCode());  // here to answer a bank's request: setup must not open over that form
  useEffect(()=>{
    if(session.role!=='owner')return;
    let later=false;try{later=sessionStorage.getItem(laterKey)==='1';}catch{/* optional */}
    void request<{step:number;completed:boolean}>('/business').then(v=>setSetup({step:v.step,completed:v.completed,open:!v.completed&&!later&&!answering})).catch(()=>undefined);
  },[session.business_id,session.role]);// eslint-disable-line react-hooks/exhaustive-deps
  const openSharing=()=>{try{sessionStorage.setItem('capzoryx-settings-tab','Connections');}catch{/* optional */}setTab('Settings');};
  const setupLater=()=>{try{sessionStorage.setItem(laterKey,'1');}catch{/* optional */}setSetup(s=>s&&{...s,open:false});};
  const actionLock=useRef(false);
  function report(e:unknown){if(!scope.current.signal.aborted)setError(e instanceof Error?e.message:'Request failed');}
  async function reloadProfile(){try{const p=await request<Profile>('/account/profile');if(!scope.current.signal.aborted)setProfile(p);}catch{/* The profile is optional for viewing records. */}}
  async function reloadLists(){try{const l=await request<{workspaces:WorkspaceItem[];cleared:WorkspaceItem[]}>('/account/workspaces');if(!scope.current.signal.aborted)setLists(l);}catch{/* The workspace menu falls back to the current workspace. */}}
  type Books={next_collection?:NextCollection|null;dataset_revision:string;snapshot:Snapshot;invoices:Invoice[];events:CashEvent[];proposals:Proposal[];audit:Audit;week:Forecast;month:Forecast;policy:{reserve_minor:number;payment_limit_minor:number;second_person?:boolean}};
  function show(data:Books){
      setNextCollection(data.next_collection??null);setRevision(data.dataset_revision);setSnapshot(data.snapshot);setCurrency(data.snapshot.currency);setInvoices(data.invoices);setEvents(data.events);setProposals(data.proposals);setAudit(data.audit);
      setWeek(data.week);setForecast(data.month);setBaselineMonth(data.month);setSecondPerson(data.policy.second_person!==false);
      setPolicy(data.policy);setReserve(String(data.policy.reserve_minor/10**currencyDigits(data.snapshot.currency)));setDelay('0');setMissing(false);
  }
  async function refresh(){
    const mine=scope.current;  // this call belongs to one mount: a newer mount must not make an aborted call look current
    try{
      const data=await request<Books>('/workspace');
      if(!mine.signal.aborted)show(data);
    }catch(e){
      if(mine.signal.aborted)return;
      // A slow or sleeping server must not blank the books that are already on screen.
      if(shown.current&&!(e instanceof ApiError&&[401,403,404].includes(e.status))){report(e);return;}
      setNextCollection(null);setSnapshot(null);setInvoices([]);setEvents([]);setProposals([]);setAudit(null);setWeek(null);setForecast(null);setBaselineMonth(null);
      const noData=e instanceof ApiError&&e.code==='DATASET_NOT_FOUND';setMissing(noData);if(!noData)report(e);
    }
  }
  reload.current=refresh;
  useEffect(()=>{
    if(session.role!=='owner'||tab!=='Overview'||!revision)return;
    let live=true;void request<ShopData>('/shop').then(d=>{if(live)setLow(d.items.filter(x=>x.days_left!==null&&x.days_left<7&&!x.order));}).catch(()=>{/* the page works without it */});
    void request<{cases:{state:string;level:string}[]}>('/watch').then(d=>{if(live)setOdd(d.cases.filter(c=>c.state==='open'&&c.level==='high').length);}).catch(()=>{/* the page works without it */});
    return()=>{live=false;};
  },[request,session.role,tab,revision]);
  const opened=!!snapshot||missing||!!error;
  useEffect(()=>{if(opened)bootReady();else window.capzoryxBoot?.limit();},[opened]);
  async function run(action:()=>Promise<void>){
    if(actionLock.current)return;actionLock.current=true;setBusy(true);setError('');setMessage('');
    const mine=scope.current;
    try{await action();}catch(e){if(!mine.signal.aborted)report(e);}finally{if(mine===scope.current){actionLock.current=false;if(!mine.signal.aborted)setBusy(false);}}
  }
  useEffect(()=>{
    // StrictMode remounts effects in development; each mount gets its own cancellation scope.
    const controller=new AbortController();scope.current=controller;actionLock.current=false;
    // Show the books saved last time at once; the live ones replace them a moment later.
    const saved=recall<Books>('/workspace');if(saved?.data?.snapshot)show(saved.data);
    void run(refresh);void reloadProfile();void reloadLists();
    void accountRequest<{cloud_assist:boolean;hisab_lm?:boolean;voice_note_speech?:boolean}>('/auth/capabilities',undefined,controller.signal).then(c=>{setCloudAvailable(c.cloud_assist);setHisabAvailable(!!c.hisab_lm);setVoiceNoteSpeech(!!c.voice_note_speech);}).catch(()=>{});
    return()=>controller.abort();
    // The workspace is keyed by session. It cannot reuse another session's financial state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  },[]);
  async function importRaw(raw:string){let saved=false;await run(async()=>{const r=await apiFetch('/api/workspace/import',{method:'POST',credentials:'same-origin',headers:{...(token?{Authorization:`Bearer ${token}`}:{}),'Content-Type':'application/json','X-SafeLedger-Client':'web'},body:raw,signal:anySignal([scope.current.signal,AbortSignal.timeout(90000)])});const data=await r.json();if(r.status===401)expired();if(!r.ok)throw new Error(data?.error?.fields?.map((x:{field:string;message:string})=>`${x.field}: ${x.message}`).join('; ')||data?.error?.code||'Import failed.');if(data.simulation_only!==true)throw new Error('Invalid server response.');saved=true;await refresh();setMessage(t('Records imported. Allow each supplier before preparing payments.'));});if(!saved)throw new Error('The import was not completed. See the message above.');}
  async function propose(invoiceId:string){
    const proposal=await request<Proposal>('/proposals',{invoice_id:invoiceId});
    setSelected(proposal);await refresh();setTab('Approvals');setMessage(soloOwner?t('Payment prepared. Nothing is paid yet: check it and approve it below.'):t('Payment prepared. Nothing is paid yet: a second person must approve it.'));
  }
  async function decide(proposal:Proposal,decision:'approve'|'reject'){
    const result=await request<{state:string}>(`/proposals/${proposal.proposal_id}/approve`,{proposal_hash:proposal.action_hash,decision,...(soloOwner?{solo_confirmed:true}:{})});
    setSelected(null);await refresh();
    setMessage(result.state==='EXECUTED'?t('Payment recorded in your books. Your balance and activity are updated.'):t('Payment rejected. Nothing was recorded.'));
  }
  function save(blob:Blob,name:string){const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  async function exportJournal(){await run(async()=>{const [data,{journal,journalCsv}]=await Promise.all([request<{current_dataset:JournalBooks;cash_notes:Record<string,string>}>('/workspace/export'),import('./journal')]);const ds=data.current_dataset;
    save(new Blob([journalCsv(journal(ds,data.cash_notes),ds.currency,currencyDigits(ds.currency))],{type:'text/csv;charset=utf-8'}),'capzoryx-journal.csv');setMessage(t('Accountant’s journal downloaded. Every entry has a debit and a credit that match.'));});}
  async function exportJson(){await run(async()=>{const data=await request('/workspace/export');save(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),'capzoryx-backup.json');setMessage(t('Backup file downloaded. It contains your financial records, so keep it private.'));});}
  async function exportPdf(){
    if(!snapshot||exporting)return;setExporting(true);setError('');
    try{
      const {downloadPdf}=await import('./exportPdf');
      await downloadPdf({workspace:session.workspace_name||lists.workspaces.find(w=>w.business_id===session.business_id)?.name||t('My workspace'),owner:profile?.display_name||session.username||'',currency,snapshot,week,month:baselineMonth,invoices,events,proposals},`capzoryx-report-${snapshot.as_of}.pdf`);
      setMessage(t('Your PDF report was downloaded.'));
    }catch(e){report(e);}finally{setExporting(false);}
  }
  async function switchTo(id:string){
    if(id===session.business_id)return;
    await run(async()=>{changeSession(await request<Session>('/account/switch',{business_id:id}));});
  }
  const canPropose=session.role==='owner';
  const soloOwner=session.role==='owner'&&!secondPerson;  // no approver in this workspace: the owner decides alone
  const canDecide=session.role==='approver'||soloOwner;
  // A new owner's own analysis (market, advice, numbers) comes first; once records exist, cash leads.
  const noRecords=!!snapshot&&snapshot.opening_balance_minor===0&&snapshot.income_minor===0&&snapshot.expenses_minor===0&&invoices.length===0;
  const canAddRecords=session.role==='owner'||session.role==='bookkeeper';
  const other=(kind:typeof way)=>phone&&canAddRecords&&!!snapshot&&way!==kind;
  const loading=<section className="panel" role="status">{t('Loading…')}</section>;
  const setupFirst=<Panel title={t('Tell us about your business first')}><p className="muted">{t('Answer a few questions about what you sell. Research, prices and advice are then made for your shop.')}</p><button onClick={()=>{if(setup)setSetup({...setup,open:true});}}>{t('Set up my business')}</button></Panel>;
  const openPage=(p:Tab,target?:string)=>{if(target)showDashboardDestination(p,target);else setTab(p);if(p==='Assistant')setChatLoaded(true);};
  // A shelf that lasts less than a week is a decision for today.
  const running:Decision[]=[...(odd?[{id:'watch',icon:'Watch',title:odd===1?t('1 entry to look at'):t('{n} entries to look at',{n:odd}),detail:t('Something in your books does not look right. Check it before you pay.'),label:t('Look now'),open:()=>setTab('Watch')} as Decision]:[]),...low.map(x=>({id:'stock-'+x.id,icon:'Stock',title:x.days_left===0?t('{name} has run out',{name:x.name}):x.days_left===1?t('{name} runs out in 1 day',{name:x.name}):t('{name} runs out in {n} days',{name:x.name,n:x.days_left??0}),detail:t('See whether the month can carry a refill before you order.'),label:t('Can I refill?'),open:()=>setTab('Stock')}))];
  const shop:ShopProps={request,session,revision,onSaved:refresh,open:openPage};
  const name=profile?.display_name||session.display_name||session.username||'You';
  const number=(id:string)=>invoices.find(i=>i.invoice_id===id)?.invoice_number||'';
  const visible=invoices.filter(i=>`${i.vendor_id} ${i.invoice_number}`.toLowerCase().includes(query.toLowerCase()));
  const searchActions:Record<string,()=>void>={
    ask:()=>{setChatLoaded(true);setChatOpen(true);},pdf:()=>void exportPdf(),refresh:()=>void run(refresh),
    theme:()=>document.querySelector<HTMLButtonElement>('.theme-toggle')?.click(),
    tour:()=>document.querySelector<HTMLButtonElement>('[data-tour-launcher]')?.click(),
  };
  // Android app: payment SMS that arrived since the last visit become wallet payments to review.
  const smsOwner=nativeBuild&&session.role==='owner'&&snapshot?.currency==='BDT';
  useEffect(()=>{
    if(!smsOwner)return;
    let live=true;const stops:(()=>void)[]=[];
    const found=(count:number)=>{if(live&&count>0)setMessage(t('{count} new payments from your SMS are ready to review under Bills to pay.',{count}));};
    void import('./nativeSms').then(async sms=>{
      const sync=()=>void sms.syncSms(request,session).then(found).catch(()=>{});
      sync();
      stops.push(await sms.listenForSms(request,session,found));
      const {App}=await import('@capacitor/app');
      const resume=await App.addListener('resume',sync);
      stops.push(()=>void resume.remove());
      if(!live)stops.forEach(stop=>stop());
    }).catch(()=>{});
    return ()=>{live=false;stops.forEach(stop=>stop());};
  },[smsOwner,session.business_id,session.user_id]);// eslint-disable-line react-hooks/exhaustive-deps
  const viewIn=<CurrencyControls key={currency} ready={!!snapshot}/>;
  /** What a history line was about: the amount and the note of the record it added. */
  const auditAmount=(kind:string,p:Record<string,unknown>)=>{
    if(kind==='RECEIVABLE_ADDED'&&typeof p.amount_minor==='number')return ' · '+nativeMoney(p.amount_minor);
    if(kind!=='RECORD_ADDED')return '';
    const cash=events.find(e=>e.source_record_id===p.source_id),bill=invoices.find(i=>i.source_record_id===p.source_id);
    if(cash)return ` · ${t(cash.direction==='inflow'?T('Money received'):T('Money paid'))} ${nativeMoney(cash.amount_minor)}${cash.note?' · '+noteText(cash.note):''}`;
    return bill?` · ${t('Bill')} ${nativeMoney(bill.amount_minor)} · ${prettyVendor(bill.vendor_id)}`:'';
  };
  const body=<>
      {offlineAt>0&&<p className="notice offline-data" role="status">{t('No connection. Showing your data saved on this phone at {time}. Records you add are kept on the phone and sent when you are back online.',{time:new Date(offlineAt).toLocaleString()})}</p>}
      <div aria-live="polite" role="status">{busy&&(snapshot?<p className="sync-line"><span className="sr-only">{t('Loading your latest data…')}</span></p>:<p className="notice">{t('Loading your latest data…')}</p>)}{message&&<p className="success">{message}</p>}</div>
      {error&&<p className="error" role="alert">{error}</p>}
      {profile&&profile.email&&!profile.email_verified&&profile.email_service&&tab!=='Settings'&&<p className="notice">{t('Verify your email so you can reset your password with a code.')} <button className="link" onClick={()=>setTab('Settings')}>{t('Verify now')}</button></p>}
      {missing&&<p className="notice">{t('Nothing here yet.')} {canAddRecords?<button className="link" onClick={()=>setTab('Data')}>{t('Add your first record')}</button>:t('Ask the owner to add records.')}</p>}
      {setup?.open&&!holdSetup&&<LazyBoundary><Suspense fallback={null}><BusinessSetup request={request} mode="setup" onLater={setupLater} onDone={v=>{setSetup({step:v.step,completed:true,open:false});setTab('Research');setMessage((v as {research_started?:boolean}).research_started?t('Saved. Your assistant is now researching your market; results appear under Your market in about a minute.'):t('Your business profile is saved.'));}}/></Suspense></LazyBoundary>}
      {tab==='Overview'&&<Dashboard scope={notificationScope} more={running} simple={simple} setSimple={setSimple} openPage={openPage} role={session.role} nextCollection={nextCollection} snapshot={snapshot} month={baselineMonth} invoices={invoices} events={events} proposals={proposals} audit={audit} navigate={showDashboardDestination} openAssistant={()=>{setChatLoaded(true);setChatOpen(true);}} onSample={session.role==='owner'&&!!snapshot&&snapshot.opening_balance_minor===0&&snapshot.income_minor===0&&snapshot.expenses_minor===0&&invoices.length===0&&proposals.length===0?()=>void importRaw(sampleBusiness(snapshot.currency)).catch(e=>report(e)):undefined}/>}
      {tab==='Overview'&&!simple&&snapshot&&session.role==='owner'&&<AgentReview initiallyOpen={focusTarget.current==='agent-mode'} key={'agent-'+revision} request={request} invoices={invoices} forecast={baselineMonth} navigate={showDashboardDestination}/>}
      {tab==='Research'&&session.role==='owner'&&setup&&(setup.step>0?<LazyBoundary><Suspense fallback={loading}>
        <MarketPanel key={'market-'+setup.step+'-'+String(setup.completed)} request={request} openSettings={()=>setTab('Business')}/>
        <AdvisorPanel key={'advisor-'+revision+'-'+setup.step} request={request}/></Suspense></LazyBoundary>:setupFirst)}
      {tab==='Insights'&&session.role==='owner'&&setup&&(setup.step>0?<LazyBoundary><Suspense fallback={loading}>
        <InsightsPanel key={'insights-'+revision+'-'+setup.step} request={request} openProducts={()=>setTab('Business')}/></Suspense></LazyBoundary>:setupFirst)}
      {session.role==='owner'&&(['Counter','Goals','Stock','Story'] as Tab[]).includes(tab)&&<LazyBoundary><Suspense fallback={loading}>
        {tab==='Counter'&&<Counter {...shop}/>}{tab==='Goals'&&<Goals {...shop}/>}{tab==='Stock'&&<Stock {...shop}/>}{tab==='Story'&&<Story {...shop}/>}</Suspense></LazyBoundary>}
      {session.role==='owner'&&snapshot&&(['Watch','Plan','Abroad'] as Tab[]).includes(tab)&&<LazyBoundary><Suspense fallback={loading}>
        {tab==='Watch'&&<MoneyWatch request={request} onChanged={refresh}/>}{tab==='Plan'&&<SavingsPlan request={request} openGoals={()=>setTab('Goals')}/>}{tab==='Abroad'&&<PayAbroad request={request}/>}</Suspense></LazyBoundary>}
      {tab==='Overview'&&!simple&&snapshot&&<CashBriefing key={revision} request={request} initiallyOpen={focusTarget.current==='cash-briefing'}/>}
      {/* Today opens with the cash, so reminders and view settings wait below it. */}
      {tab==='Overview'&&setup&&!setup.completed&&!setup.open&&<p className="notice biz-resume">{setup.step?t('Your business setup is not finished. Finish it to get market research and risk alerts for your business.'):t('Tell Capzoryx about your business to get market research and risk alerts made for it.')} <button className="link" onClick={()=>setSetup({...setup,open:true})}>{setup.step?t('Continue setup'):t('Set up my business')}</button></p>}
      {profile&&!profile.email&&tab==='Overview'&&!dismissed&&<p className="notice dismissible">{t('Add an email address to reset your password with a code if you ever forget it.')} <button className="link" onClick={()=>setTab('Settings')}>{t('Add email')}</button><button className="close-notice" aria-label={t('Dismiss')} onClick={()=>{setDismissed(true);try{localStorage.setItem('capzoryx-email-nudge','hidden');}catch{/* optional */}}}><Icon name="close"/></button></p>}
      {tab==='Customers'&&session.role==='owner'&&<CustomerRhythm request={request} revision={revision} openBill={(id,remind)=>{const row=document.getElementById('debt-'+id);row?.scrollIntoView({block:'center',behavior:calm()?'auto':'smooth'});row?.querySelector<HTMLButtonElement>(remind?'.reminder-prepare':'.record-receipt')?.click();}}/>}
      {tab==='Customers'&&session.role==='owner'&&<Receivables key={revision} request={request} onSaved={refresh}/>}
      {tab==='Invoices'&&<Panel title={t('Invoices')}>
        <label htmlFor="invoice-search">{t('Search by supplier or invoice number')}</label><input id="invoice-search" type="search" value={query} onChange={e=>setQuery(e.target.value)}/>
        <p className="muted">{visible.length===1?t('1 bill.'):t('{n} bills.',{n:visible.length})} {t('A possible duplicate pauses payment until you review it.')}</p>
        <div className="table-wrap" tabIndex={0} role="region" aria-label={t('Scrollable table')}><table className="phone-cards"><caption className="sr-only">{t('Your supplier invoices')}</caption><thead><tr><th>{t('Supplier')}</th><th>{t('Invoice')}</th><th>{t('Due')}</th><th>{t('Amount')}</th><th>{t('Status')}</th></tr></thead><tbody>
          {visible.map(i=><tr id={'bill-'+i.invoice_id} tabIndex={-1} key={i.invoice_id}><td><strong>{prettyVendor(i.vendor_id)}</strong></td><td data-label={t('Invoice')}>{i.invoice_number}{i.memo&&<details><summary>{t('Note')}</summary><p>{i.memo}</p></details>}</td><td data-label={t('Due')}>{formatDate(i.due_on)}{i.status==='open'&&snapshot&&i.due_on<snapshot.as_of&&<small className="negative">{t('Overdue')}</small>}</td><td className="amount" data-label={t('Amount')}>{money(i.amount_minor)}</td>
            <td><span className="badge">{i.status==='open'?t('To pay'):t('Paid')}</span>
              {i.status==='open'&&session.role==='owner'&&<details><summary>{t('Supplier permission')}</summary><button className="secondary small" disabled={busy} onClick={()=>void run(async()=>{await request('/workspace/vendor-permission',{vendor_id:i.vendor_id,enabled:true});setMessage(t('This supplier can now be paid through approvals.'));})}>{t('Allow payments to this supplier')}</button><button className="secondary small" disabled={busy} onClick={()=>void run(async()=>{await request('/workspace/vendor-permission',{vendor_id:i.vendor_id,enabled:false});setMessage(t('Payments to this supplier are blocked.'));})}>{t('Block this supplier')}</button></details>}
              {i.status==='open'&&session.role==='approver'&&<small className="muted">{t('Approvers review payments the owner prepares.')}</small>}
              {i.status==='open'&&canPropose&&<button className="small" disabled={busy} onClick={()=>void run(()=>propose(i.invoice_id))} aria-label={`Prepare payment for ${i.invoice_number}`}>{t('Prepare payment')}</button>}</td></tr>)}</tbody></table></div>
        {!visible.length&&<p>{t('No invoices match. Add a bill on the')} <button className="link" onClick={()=>setTab('Data')}>{t('Add records')}</button> {t('page, or photograph one.')}</p>}</Panel>}
      {tab==='Invoices'&&session.role==='owner'&&snapshot?.currency==='BDT'&&<div id="wallet-review" tabIndex={-1}><LazyBoundary><Suspense fallback={null}><WalletPayments request={request} businessId={session.business_id} userId={session.user_id} onSaved={refresh}/></Suspense></LazyBoundary></div>}
      {tab==='Cash flow'&&snapshot&&<div id="cash-radar"><LazyBoundary><Suspense fallback={null}><CashRadar request={request} revision={revision}/></Suspense></LazyBoundary></div>}
      {tab==='Cash flow'&&<><Panel title={t('Where your cash is heading')}>
        <form className="form-row" onSubmit={e=>{e.preventDefault();void run(async()=>{if(!snapshot)throw new Error(t('Add a record first.'));const result=await request<Forecast>('/cashflow/scenarios',{as_of:snapshot.as_of,horizon_days:30,reserve_minor:parseMinor(reserve),delay_inflows_days:Number(delay)});setForecast(result);});}}>
          <label>{t('Cash you want to keep as a safety reserve ({currency})',{currency})}<input value={reserve} onChange={e=>setReserve(e.target.value)} inputMode="decimal" required/></label>
          <label>{t('What if customers pay late?')}<select value={delay} onChange={e=>setDelay(e.target.value)}>{[0,7,14,30].map(n=><option key={n} value={n}>{n===0?t('On time'):`${n} days late`}</option>)}</select></label>
          <button disabled={busy||!snapshot}>{t('Update forecast')}</button></form>
        <p className="muted">{t('Try “what if” changes here. They never change your records.')}</p>
        {forecast&&<><div className="metrics"><Metric label={t('Balance in 30 days')} value={forecast.closing_balance_minor}/><Metric label={t('Lowest balance')} value={forecast.minimum_balance_minor}/><article className="metric"><p>{t('First time below your reserve')}</p><strong>{forecast.first_shortfall_on?formatDate(forecast.first_shortfall_on):t('Never')}</strong></article></div><CashChart forecast={forecast}/><Basis count={forecast.source_ids.length}/><Notes values={forecast.assumptions}/></>}</Panel>
        {session.role==='owner'&&<LazyBoundary><Suspense fallback={null}><Outlook key={'usual-'+revision} request={request}/></Suspense></LazyBoundary>}
        {session.role==='owner'&&snapshot&&<LazyBoundary><Suspense fallback={null}><CashGap key={'gap-'+revision} request={request} session={session} openLoans={()=>setTab('Financing')} openSharing={openSharing}/></Suspense></LazyBoundary>}
        {snapshot&&forecast&&<GapFixPanel onTasksChanged={setNextCollection} previewInitially={focusTarget.current==='collection-planner'} openTasksInitially={focusTarget.current==='collection-tasks'} key={revision+'-'+forecast.reserve_minor} request={request} asOf={snapshot.as_of} reserve={forecast.reserve_minor??0} owner={session.role==='owner'}/>}
        {forecast&&<Panel title={t('Warnings and daily detail')}>
          {forecast.risk_flags.map((risk,n)=><div className="notice" key={n}><strong>{risk.risk==='DUPLICATE_POSSIBLE'?t('Possible duplicate bill'):risk.risk==='DUPLICATE_EXACT'?t('Duplicate bill'):risk.risk.replaceAll('_',' ').toLowerCase()}</strong><p>{risk.invoice_ids.map(number).filter(Boolean).join(', ')} · {risk.execution_blocked?t('Payment is paused until you review it.'):t('Review before paying.')}</p></div>)}
          <div className="table-wrap" tabIndex={0} role="region" aria-label={t('Scrollable table')}><table className="outlook-table"><caption>{t('Next 30 days')}</caption><thead><tr><th>{t('Date')}</th><th>{t('In')}</th><th>{t('Out')}</th><th>{t('Balance')}</th></tr></thead><tbody>{forecast.days.map(d=><tr key={d.date}><td>{shortDate(d.date)}</td><td>{money(d.inflow_minor)}</td><td>{money(d.outflow_minor)}</td><td className={d.projected_balance_minor<0?'negative':''}>{money(d.projected_balance_minor)}</td></tr>)}</tbody></table></div></Panel>}</>}
      {tab==='Financing'&&<Financing snapshot={snapshot} forecast={baselineMonth} session={session} request={request}/>}
      {tab==='Financing'&&session.role==='owner'&&snapshot&&<LazyBoundary><Suspense fallback={null}><CreditView key={'credit-'+revision} request={request} openSharing={openSharing}/></Suspense></LazyBoundary>}
      {tab==='Approvals'&&<Panel title={t('Approve payments')}>
        <p>{t('Approving records the payment in your books; no money moves from a bank. A prepared payment waits 15 minutes for a decision.')}</p>
        {soloOwner&&<p className="notice">{t('You are the only person in this workspace, so you approve your own payments. Want a second person to check each payment? Invite an approver in Settings → Sharing; after that, only they can approve.')} <button className="link" onClick={()=>{try{sessionStorage.setItem('capzoryx-settings-tab','Sharing');}catch{/* optional */}setTab('Settings');}}>{t('Invite an approver')}</button></p>}
        {session.role==='owner'&&secondPerson&&<p className="notice">{t('Your workspace has an approver, so every payment you prepare waits for them. Ask them to open Approvals in their account and choose Review and decide.')}</p>}
        {selected&&<ProposalDetails proposal={selected} number={number(selected.details.invoice_id)}/>}
        {!proposals.length&&<p>{t('Nothing to approve yet. Open')} <button className="link" onClick={()=>setTab('Invoices')}>{t('Invoices')}</button> {t('and choose Prepare payment.')}</p>}
        <div className="proposal-list">{proposals.map(p=><article id={'payment-'+p.proposal_id} tabIndex={-1} key={p.proposal_id} className="proposal"><div><span className="badge">{p.state==='AWAITING_APPROVAL'?t('Waiting'):p.state==='EXECUTED'?t('Paid'):p.state==='REJECTED'?t('Rejected'):p.state==='EXPIRED'?t('Expired'):p.state}</span><h3>{prettyVendor(p.details.vendor_id)} · {nativeMoney(p.details.amount_minor)}</h3><p>{number(p.details.invoice_id)&&`Invoice ${number(p.details.invoice_id)} · `}{t('Prepared by')} {p.details.proposer_id===session.user_id?t('you'):t('a teammate')}</p>{p.state==='AWAITING_APPROVAL'&&<small>{t('Expires {time}',{time:formatTime(p.details.expires_at)})}</small>}</div>
          <button className="secondary" onClick={()=>setSelected(p)}>{t('Details')}</button>{p.state==='AWAITING_APPROVAL'&&canDecide&&<button disabled={busy} onClick={()=>setSelected(p)}>{t('Review and decide')}</button>}</article>)}</div>
        {selected&&selected.state==='AWAITING_APPROVAL'&&canDecide&&<ApprovalDialog solo={soloOwner} proposal={selected} number={number(selected.details.invoice_id)} error={error} balance={snapshot?.balance_minor} busy={busy} onClose={()=>setSelected(null)} onDecision={d=>void run(()=>decide(selected,d))}/>}</Panel>}
      {tab==='Business'&&session.role==='owner'&&<LazyBoundary><Suspense fallback={<section className="panel" role="status">{t('Loading…')}</section>}>
        <BusinessData request={request}/>
        <BusinessSetup request={request} mode="edit" onDone={v=>setSetup(x=>x&&{...x,step:v.step,completed:v.completed})}/>
      </Suspense></LazyBoundary>}
      {tab==='Payroll'&&session.role==='owner'&&<LazyBoundary><Suspense fallback={<section className="panel" role="status">{t('Loading payroll…')}</section>}><Payroll request={request} onChanged={()=>void refresh()} balance={snapshot?.balance_minor??null}/></Suspense></LazyBoundary>}
      {/* Alerts tells you what needs doing; Activity is the history of what was done. Neither repeats the other. */}
      {tab==='Alerts'&&<NotificationInbox request={request} scope={session.business_id+':'+session.user_id} navigate={(page,kind)=>{
        if(kind==='collections_review')showDashboardDestination('Overview','agent-mode');
        else if(kind==='cash_breach')showDashboardDestination('Cash flow','collection-planner');
        else if(kind==='morning_briefing')showDashboardDestination('Overview','cash-briefing');
        else tourNavigate(page);
      }}/>}
      {tab==='Passport' && session.role==='owner' && <PassportManager request={request}/>}
      {tab==='Audit'&&<Panel title={t('Everything that happened')}>
        {audit?<><p className={audit.chain_verified?'success':'error'}>{audit.chain_verified?t('History verified: nothing has been changed or removed.'):t('History could not be verified. Contact support.')}</p>
          {!audit.events.length&&<p>{t('No activity yet.')}</p>}
          <ol className="audit-list">{audit.events.slice().reverse().map(event=>{const p=(event.payload||{}) as Record<string,unknown>;const who=event.actor_id===session.user_id?t('You'):t('A teammate');return <li key={event.event_id}><strong>{t(AUDIT_TEXT[event.kind]||'')||event.kind.replaceAll('_',' ').toLowerCase()}</strong><small>{formatTime(event.created_at)} · {who}{typeof p.note==='string'&&p.note?` · ${noteText(p.note)}`:''}{event.kind==='EXECUTED'&&typeof p.cash_delta_minor==='number'?` · ${nativeMoney(Math.abs(p.cash_delta_minor))}`:''}{auditAmount(event.kind,p)}{event.kind==='DENIED'?' · '+t('blocked by a safety rule'):''}</small>{event.kind==='CASH_CORRECTED'&&<CorrectionSummary payload={p}/>}</li>;})}</ol>
          <details className="advanced"><summary>{t('For auditors')}</summary><p className="muted small">{t('Each entry is linked to the one before it and signed by the server, so any later change is detectable.')} {t('This is not a claim of protection from the system administrator.')}</p><button className="secondary" onClick={()=>save(new Blob([JSON.stringify(audit,null,2)],{type:'application/json'}),'capzoryx-activity-log.json')}>{t('Download the full signed log')}</button></details></>:<p>{t('Activity is unavailable. Refresh to try again.')}</p>}</Panel>}
      {tab==='Data'&&session.role==='owner'&&snapshot?.currency==='BDT'&&(nativeBuild?<PhoneSms request={request} scope={session} onAdded={()=>void refresh()}/>:androidPhone&&<GetAndroidApp/>)}
      {tab==='Data'&&<>
        {canAddRecords&&snapshot&&<div role="group" className="jump-chips" aria-label={t('Ways to add a record')}>{([['mic','voice-note-title',T('Say it'),'say'],['camera','quick-add-title',T('Photo or message'),'photo'],['pen','record-form-title',T('Fill in a form'),'form'],['download','statement-review',T('From a file'),'file']] as const).filter(x=>x[3]!=='file'||phone&&session.role==='owner').map(([icon,id,label,kind])=><button type="button" className="secondary" key={id} aria-pressed={phone?way===kind:undefined} onClick={()=>{if(phone)setWay(kind);else document.getElementById(id)?.scrollIntoView({block:'start'});}}><Icon name={icon}/>{t(label)}</button>)}</div>}
        <div className="way" hidden={other('say')}>{canAddRecords&&snapshot&&<LazyBoundary><Suspense fallback={null}><VoiceNote request={request} revision={revision} currency={snapshot.currency} ownsDues={session.role==='owner'} onDues={session.role==='owner'?()=>openPage('Customers'):undefined} onSaved={async()=>{await refresh();}}/></Suspense></LazyBoundary>}</div>
        <div className="way" hidden={other('photo')}>{canAddRecords&&<QuickAdd request={request} revision={revision} profile={profile} owner={session.role==='owner'} cloudAvailable={cloudAvailable} hisabAvailable={hisabAvailable} onSettings={()=>openPage('Settings')} onSaved={async()=>{await refresh();}}/>}</div>
        <div className="way" hidden={other('photo')}>{session.role==='owner'&&snapshot&&<LazyBoundary><Suspense fallback={null}><KhataPage request={request} session={session} onSaved={refresh}/></Suspense></LazyBoundary>}</div>
        <div className="way" hidden={other('form')}><DataEntry events={events} session={session} revision={revision} snapshot={snapshot} busy={busy} submit={async body=>{let saved=false,why:unknown;await run(async()=>{await request('/workspace/records',body).catch(e=>{why=e;throw e;});saved=true;await refresh();setMessage(t('Record saved. Your balance, forecast and activity are updated.'));});if(!saved)throw why??new Error(t('The record was not saved. Check the message above and try again.'));}}/>
        {session.role==='owner'&&snapshot&&<LazyBoundary><Suspense fallback={null}><CashCorrections session={session} events={events} request={request} onSaved={refresh}/></Suspense></LazyBoundary>}</div>
        <div className="way" hidden={other('file')}>{session.role==='owner'&&snapshot&&<div id="statement-review" tabIndex={-1}><LazyBoundary><Suspense fallback={null}><StatementImport initiallyOpen={openStatement} request={request} businessId={session.business_id} userId={session.user_id} onSaved={refresh}/></Suspense></LazyBoundary></div>}
        {session.role==='owner'&&<ImportEvidence busy={busy} enabled={!!snapshot&&snapshot.opening_balance_minor===0&&snapshot.income_minor===0&&snapshot.expenses_minor===0&&invoices.length===0&&proposals.length===0} upload={importRaw}/>}</div></>}
      {tab==='Settings'&&<LazyBoundary><Suspense fallback={<section className="panel" role="status">{t('Opening settings…')}</section>}><Settings limits={session.role==='owner'&&policy&&snapshot?<SafeLimits key={snapshot.currency} policy={policy} currency={snapshot.currency} request={request} onSaved={refresh}/>:undefined} connections={session.role==='owner'?<><TelegramLink request={request}/>{snapshot?.currency==='BDT'&&(nativeBuild?<PhoneSms request={request} scope={session}/>:<GetAndroidApp/>)}<SmsInbox request={request}/><ReadOnlyTokens request={request}/><LenderAccess request={request}/></>:undefined} onBusinessSaved={v=>setSetup(x=>x&&{...x,step:v.step,completed:v.completed})} session={session} profile={profile} request={request} reloadProfile={reloadProfile} changeSession={changeSession} lists={lists} reloadLists={reloadLists} onExportPdf={exportPdf} onExportJson={exportJson} onExportJournal={exportJournal} exporting={exporting} cloudAvailable={cloudAvailable} voiceNoteSpeech={voiceNoteSpeech}/></Suspense></LazyBoundary>}
      {chatLoaded&&<div id="workspace-assistant" hidden={tab!=='Assistant'&&!chatOpen} className={tab==='Assistant'?'assistant-page':'chat-float'} onKeyDown={(e:KeyboardEvent)=>{if(e.key==='Escape'&&tab!=='Assistant')closeChat();}}><LazyBoundary><Suspense fallback={<section className="panel" role="status">{t('Opening assistant…')}</section>}><Assistant visible={tab==='Assistant'||chatOpen} snapshot={snapshot} forecast={baselineMonth} week={week} events={events} invoices={invoices} session={session} profile={profile} cloudAvailable={cloudAvailable} hisabAvailable={hisabAvailable} revision={revision} request={request} onSaved={refresh} onNavigate={action=>{setTab(action);closeChat();}} onProposal={async()=>{await refresh();setTab('Approvals');closeChat();}} onClose={tab==='Assistant'?undefined:closeChat}/></Suspense></LazyBoundary></div>}
      {!['Data','Assistant','Settings','Business','Audit','Alerts','Passport','Research','Goals','Story','Watch','Plan','Abroad'].includes(tab)&&viewIn}
      {tab!=='Assistant'&&<button ref={chatButton} className="chat-launcher" aria-label={chatOpen?t('Close assistant'):t('Open assistant')} aria-expanded={chatOpen} aria-controls="workspace-assistant" onClick={()=>{setChatLoaded(true);setChatOpen(!chatOpen);}}><Icon name="spark"/> <span>{chatOpen?t('Close'):t('Assistant')}</span></button>}
      {tab==='Alerts'&&nativeBuild&&<LazyBoundary><Suspense fallback={null}><AndroidReminders scope={notificationScope}/></Suspense></LazyBoundary>}
      {snapshot&&<CaptureSync session={session} currency={snapshot.currency} request={request} onSaved={refresh} onInvoices={()=>setTab('Invoices')}/>}
</>;
  back.current={tab,sheet,chat:chatOpen};
  const go=(tb:Tab)=>{setTab(tb);setSelected(null);setError('');setMoreOpen(false);setSheet(false);if(tb==='Assistant'){setChatLoaded(true);setChatOpen(false);}};
  const pages=pagesFor(session.role),dock=dockFor(session.role),here=pageOf(tab);
  const switcher=lists.workspaces.length>1&&<><label htmlFor="workspace-switch" className="sr-only">{t('Switch workspace')}</label><select id="workspace-switch" value={session.business_id} disabled={busy} onChange={e=>void switchTo(e.target.value)}>{lists.workspaces.map(w=><option key={w.business_id} value={w.business_id}>{workspaceLabel(w.name)}{w.currency?` · ${w.currency}`:''}{w.role!=='owner'?' · '+t('shared'):''}</option>)}</select></>;
  const menuItem=(p:typeof pages[number])=><button key={p.id} data-tour={p.id} title={t(p.label)} aria-current={tab===p.id?'page':undefined} onClick={()=>go(p.id)}><Icon name={p.id}/><span>{t(p.label)}</span></button>;
  const tour=<QuickTour ready={!!snapshot&&!busy} userId={session.user_id} currentPage={tab} pages={pages.map(p=>p.id).join('|')} navigate={tourNavigate}/>;
  if(phone)return <div className="app-shell">
    <header className="app-bar"><button className="app-avatar" onClick={()=>setSheet(true)} aria-label={t('Open your profile and settings')}><Avatar profile={profile} name={name}/></button>
      <div className="app-bar-title"><h1 tabIndex={-1} id="workspace-title">{t(here.label)}</h1><small>{workspaceLabel(session.workspace_name||'My workspace')}{snapshot?' · '+currency:''}</small></div>
      <div className="header-actions">{tour}<ThemeButton/><button className="app-icon" aria-label={t('Refresh')} disabled={busy} onClick={()=>void run(refresh)}><span className={busy?'spin':undefined}><Icon name="refresh"/></span></button></div></header>
    <main id="workspace" className="app-content">{body}{!installedApp&&<footer><InstallControl/></footer>}</main>
    <nav className="app-tabs" aria-label={t('Workspace')}>{dock.map(id=><button key={id} data-tour={id} className={id==='Data'?'app-tab-add':undefined} aria-current={tab===id&&!sheet?'page':undefined} onClick={()=>go(id)}><Icon name={id==='Data'?'plus':id==='Overview'?'home':id}/><span>{t(id==='Data'?T('Add'):pageOf(id).label)}</span></button>)}
      <button className="more-toggle" aria-haspopup="dialog" aria-expanded={sheet} aria-current={sheet||!dock.includes(tab)?'page':undefined} onClick={()=>setSheet(!sheet)}><Icon name="grid"/><span>{t('More')}</span></button></nav>
    {sheet&&<div className="app-sheet-backdrop" onClick={e=>{if(e.target===e.currentTarget)setSheet(false);}}><section className="app-sheet" role="dialog" aria-modal="true" aria-label={t('More')}>
      <span className="app-sheet-handle" aria-hidden="true"/>
      <button className="app-sheet-user" onClick={()=>go('Settings')}><Avatar profile={profile} name={name}/><span><strong>{name}</strong><small>{roleLabel(session.role)} · {workspaceLabel(session.workspace_name||'My workspace')}</small></span><Icon name="arrow"/></button>
      <SidebarSearch go={go} actions={searchActions} hidden={session.role==='owner'?undefined:ownerSearch}/>
      <nav className="app-sheet-grid" aria-label={t('More')}>{pages.filter(p=>!dock.includes(p.id)).map(menuItem)}
        <button disabled={!snapshot||exporting} onClick={()=>{setSheet(false);void exportPdf();}}><Icon name="download"/><span>{exporting?t('Preparing PDF…'):t('Download PDF')}</span></button>
        {!nativeBuild&&androidPhone&&ANDROID_APP_URL&&<a href={ANDROID_APP_URL} rel="noopener"><Icon name="download"/><span>{t('Android app')}</span></a>}</nav>
      <div className="app-sheet-row">{switcher}<LanguagePicker compact id="language-sheet" onPicked={code=>{void request('/account/profile',{language:code}).catch(()=>{});}}/></div>
      <button className="secondary app-sheet-signout" onClick={logout}>{t('Sign out')}</button>
    </section></div>}
  </div>;
  const more=moreOpen||!isFirst(tab);
  return <div className="shell"><aside>
    <Brand/>
    <SidebarSearch go={go} actions={searchActions} hidden={session.role==='owner'?undefined:ownerSearch}/>
    <nav aria-label={t('Workspace')}>{pages.filter(p=>isFirst(p.id)).map(menuItem)}
      <button className="more-toggle" title={t('More')} aria-expanded={more} aria-controls="more-pages" onClick={()=>setMoreOpen(!more)} disabled={!isFirst(tab)}><Icon name="grid"/><span>{t('More')}</span><Icon name="chevron"/></button>
      <div id="more-pages" className="more-pages" hidden={!more}>{pages.filter(p=>!isFirst(p.id)).map(menuItem)}</div></nav>
    <div className="identity">
      <button className="rail-tour" title={t('One-minute tour')} onClick={()=>searchActions.tour()}><Icon name="spark"/><span>{t('One-minute tour')}</span></button>
      <button className="identity-user" onClick={()=>go('Settings')} title={t('Open your profile and settings')}><Avatar profile={profile} name={name}/><span><strong>{name}</strong><small>{roleLabel(session.role)}</small></span></button>
      {switcher}
      <LanguagePicker compact id="language-side" onPicked={code=>{void request('/account/profile',{language:code}).catch(()=>{});}}/>
      <button className="secondary" onClick={logout}>{t('Sign out')}</button></div></aside>
    <main id="workspace"><header><div><p className="eyebrow">{workspaceLabel(session.workspace_name||'My workspace')}{snapshot?' · '+t('Up to date as of {date} · {currency}',{date:formatDate(snapshot.as_of),currency}):''}</p><div className="page-name"><h1 tabIndex={-1} id="workspace-title">{t(here.label)}</h1><p className="muted">{t(here.sub)}</p></div></div>
      <div className="header-actions">{tour}<ThemeButton/><button className="secondary icon-button wide-only" title={t('Download PDF')} aria-label={exporting?t('Preparing PDF…'):t('Download PDF')} disabled={busy||!snapshot||exporting} onClick={()=>void exportPdf()}><Icon name="download"/></button><button className="secondary icon-button wide-only" title={t('Refresh')} aria-label={t('Refresh')} disabled={busy} onClick={()=>void run(refresh)}><span className={busy?'spin':undefined}><Icon name="refresh"/></span></button></div></header>
      {body}
      <footer>{!nativeBuild&&<InstallControl/>}</footer></main></div>;
}

function ProposalDetails({proposal:p,number}:{proposal:Proposal;number:string}){
  const {nativeMoney:money}=useCurrency();
  return <article className="proposal-detail"><h3>{t('Payment details')}</h3><dl><div><dt>{t('Supplier')}</dt><dd>{prettyVendor(p.details.vendor_id)}</dd></div>{number&&<div><dt>{t('Invoice')}</dt><dd>{number}</dd></div>}<div><dt>{t('Amount')}</dt><dd>{money(p.details.amount_minor)}</dd></div></dl>{p.preview&&<p>{t('You have {now} now; after this payment {after}. Safety reserve: {reserve}. Payment limit: {limit}.',{now:money(p.preview.available_minor),after:money(p.preview.after_payment_minor),reserve:money(p.preview.reserve_minor),limit:money(p.preview.payment_limit_minor)})}</p>}<p className="muted">{t('The amount, supplier and your balance are checked again when this is approved.')}</p></article>;
}
function ApprovalDialog({solo,proposal,number,error,balance,busy,onClose,onDecision}:{solo?:boolean;proposal:Proposal;number:string;error:string;balance?:number;busy:boolean;onClose:()=>void;onDecision:(decision:'approve'|'reject')=>void}){
  const {nativeMoney:money}=useCurrency();
  const dialog=useRef<HTMLDialogElement>(null);const [confirmed,setConfirmed]=useState(false);
  useEffect(()=>{const current=dialog.current;const opener=document.activeElement as HTMLElement|null;current?.showModal();return()=>{current?.close();opener?.focus();};},[]);
  function containFocus(event:KeyboardEvent<HTMLDialogElement>){
    if(event.key!=='Tab')return;
    const items=Array.from(event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),a[href],summary,[tabindex]:not([tabindex="-1"])')).filter(el=>el.getClientRects().length>0);
    const first=items[0],last=items.at(-1);
    if(!first){event.preventDefault();event.currentTarget.focus();return;}
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
  }
  return <dialog ref={dialog} onKeyDown={containFocus} aria-labelledby="approval-title" onCancel={e=>{if(busy)e.preventDefault();else onClose();}}><h2 id="approval-title">{t('Approve this payment?')}</h2><ProposalDetails proposal={proposal} number={number}/>{balance!==undefined&&<p>{t('Your balance now: {amount}.',{amount:money(balance)})}</p>}{error&&<p className="error" role="alert">{error}</p>}<p>{t('Approving records this payment in your books. No bank transfer is made.')}</p><label className="check"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)} disabled={busy}/>{solo?t('I checked the supplier and the amount myself.'):t('I checked the supplier and the amount.')}</label><div className="actions"><button disabled={busy||!confirmed} onClick={()=>onDecision('approve')}>{busy?t('Working…'):t('Approve and record')}</button><button className="danger" disabled={busy||!confirmed} onClick={()=>onDecision('reject')}>{t('Reject')}</button><button className="secondary" disabled={busy} onClick={onClose}>{t('Cancel')}</button></div></dialog>;
}
