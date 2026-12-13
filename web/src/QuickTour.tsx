import {useEffect,useMemo,useRef,useState,type KeyboardEvent} from 'react';
import {Icon} from './Icon';
import {t,T} from './i18n';

type Step={page:string;target:string;title:string;body:string};
const allSteps:Step[]=[
 {page:'Overview',target:'#workspace h1, #workspace-title',title:T('Welcome to Capzoryx Copilot'),body:T('Your shop’s money in one place. This one-minute tour shows the six pages you will use every day, and what is under More.')},
 {page:'Overview',target:'.today-cash',title:T('Start here every morning'),body:T('See the cash in your hand, the day it may run short, and the decisions waiting for you. Press Listen to hear it.')},
 {page:'Overview',target:'.board',title:T('The next 30 days'),body:T('Every bar is a day. Slide across them to see your cash and what comes in or goes out. The dashed line is your safe limit.')},
 {page:'Data',target:'.quick-add',title:T('Add records in seconds'),body:T('Photograph a bill, speak, or type what happened like a message. You can say the whole day at once. Nothing is saved until you confirm it.')},
 {page:'Assistant',target:'[data-tour="Assistant"]',title:T('Ask your books'),body:T('Ask about your balance or bills in Bangla, Banglish or English. Answers come from your own records.')},
 {page:'Cash flow',target:'[data-tour="Cash flow"]',title:T('See what is coming'),body:T('Check the next 7 and 30 days and test what-if cases, such as a customer paying late. Scenarios never change your records.')},
 {page:'Customers',target:'[data-tour="Customers"]',title:T('Who owes you'),body:T('See when each customer usually pays, prepare a polite reminder, and record the money when it comes.')},
 {page:'Research',target:'[data-tour="Research"]',title:T('Your market'),body:T('Prices and shops like yours, with the source of every fact, and what to try next.')},
 {page:'Counter',target:'[data-tour="Counter"]',title:T('The shop counter'),body:T('Tap the notes when someone pays and the phone says it aloud. Money you take home is kept apart.')},
 {page:'Stock',target:'[data-tour="Stock"]',title:T('Stock and goal boxes'),body:T('See what runs out first and whether you can afford a refill, and save for something a few notes at a time.')},
 {page:'Invoices',target:'[data-tour="Invoices"]',title:T('Bills, salaries and loans'),body:T('Every unpaid bill with its due date, staff pay, and loan offers at their true yearly cost. A payment is approved before it is recorded; the app never sends money.')},
 {page:'Settings',target:'[data-tour="Settings"]',title:T('Make it yours'),body:T('Pick your language, invite teammates, turn on two-step sign-in and manage your data and connections.')},
 {page:'Overview',target:'.header-actions',title:T('You are ready'),body:T('Open this tour again any time from the menu or the question mark.')},
];

/** On phones most pages sit under More, and the assistant has no floating button; point at what is there instead. */
function spot(selector:string):Element|null{
 const found=document.querySelector(selector);
 if(found?.getBoundingClientRect().width)return found;
 return selector.startsWith('[data-tour')||selector==='.chat-launcher'?document.querySelector('nav .more-toggle')||found:found;
}

type Box={x:number;y:number;width:number;height:number;above:boolean};
export function QuickTour({ready,userId,currentPage,pages,navigate}:{ready:boolean;userId:string;currentPage:string;pages:string;navigate:(page:string)=>void}){
 // Someone on the team sees only the pages they can open.
 const steps=useMemo(()=>allSteps.filter(s=>pages.split('|').includes(s.page)),[pages]);
 const key=`safeledger-tour-v2:${userId}`;
 const [step,setStep]=useState<number|null>(null);
 const [box,setBox]=useState<Box|null>(null);
 const checked=useRef(false),returnPage=useRef(currentPage),dialog=useRef<HTMLDialogElement>(null),launcher=useRef<HTMLButtonElement>(null),scrollPosition=useRef(0),heading=useRef<HTMLHeadingElement>(null);
 useEffect(()=>{
  // The tour no longer opens by itself; new owners start it from Quick tutorial. Mark it offered once.
  if(!ready||checked.current)return;checked.current=true;
  try{if(!localStorage.getItem(key))localStorage.setItem(key,'offered');}catch{/* storage is optional */}
 },[ready,key]);
 useEffect(()=>{
  if(step===null)return;
  if(step>0)navigate(steps[step].page);
  if(!dialog.current?.open)dialog.current?.showModal();
  heading.current?.focus({preventScroll:true});
  let tries=0;const timer={id:0};
  function measure(){
   const target=spot(steps[step!].target);
   if(!target){setBox(null);return false;}
   const r=target.getBoundingClientRect();
   if(!r.width||!r.height){setBox(null);return false;}
   setBox({x:Math.max(4,r.x-8),y:Math.max(4,r.y-8),width:Math.min(r.width+16,innerWidth-8),height:r.height+16,above:r.bottom>innerHeight*.55});return true;
  }
  // The page for a step may still be loading, so look for the target for a short while.
  function find(){
   const target=spot(steps[step!].target);
   if(target){target.scrollIntoView({block:'center',behavior:'instant'});measure();return;}
   if(++tries<12)timer.id=window.setTimeout(find,120);else setBox(null);
  }
  timer.id=window.setTimeout(find,30);
  window.addEventListener('resize',measure);window.addEventListener('scroll',measure,true);
  return()=>{window.clearTimeout(timer.id);window.removeEventListener('resize',measure);window.removeEventListener('scroll',measure,true);};
 },[step,navigate,steps]);
 function finish(completed:boolean){try{localStorage.setItem(key,completed?'done':'skipped');}catch{/* Dismissal always works. */}dialog.current?.close();setStep(null);setBox(null);navigate(returnPage.current);requestAnimationFrame(()=>{window.scrollTo({top:scrollPosition.current,behavior:'instant'});launcher.current?.focus({preventScroll:true});});}
 const last=steps.length-1;
 const go=(n:number)=>setStep(Math.min(last,Math.max(0,n)));
 const onKey=(e:KeyboardEvent)=>{
  if(step===null)return;
  const rtl=document.documentElement.dir==='rtl';
  if(e.key==='ArrowRight'){e.preventDefault();go(step+(rtl?-1:1));}
  if(e.key==='ArrowLeft'){e.preventDefault();go(step+(rtl?1:-1));}
 };
 const active=step===null?null:steps[step];
 return <><button ref={launcher} data-tour-launcher className="secondary icon-button" title={t('Quick tutorial')} aria-label={t('Quick tutorial')} disabled={!ready} onClick={()=>{returnPage.current=currentPage;scrollPosition.current=window.scrollY;setStep(0);}}><Icon name="help"/></button>
  <dialog ref={dialog} className={'quick-tour'+(box?.above?' tour-above':'')} aria-labelledby="tour-title" aria-describedby="tour-body" onKeyDown={onKey} onCancel={e=>{e.preventDefault();finish(false);}}>
   {active&&<>
    <svg className="tour-highlight" aria-hidden="true">{box&&<rect x={box.x} y={box.y} width={box.width} height={box.height} rx="12"/>}</svg>
    <div className="tour-top"><span className="badge">{t('Quick start')}</span><span className="tour-count" role="status">{t('Step {n} of {total}',{n:(step??0)+1,total:steps.length})}</span><button className="link" aria-label={t('Close tutorial')} onClick={()=>finish(false)}>×</button></div>
    <div className="tour-progress" role="group" aria-label={t('Tutorial steps')}>{steps.map((s,i)=><button key={i} type="button" className={step!==null&&i<=step?'complete':''} aria-label={t('Go to step {n}',{n:i+1})} aria-current={i===step?'step':undefined} onClick={()=>go(i)}/>)}</div>
    <h2 id="tour-title" ref={heading} tabIndex={-1}>{t(active.title)}</h2>
    <p id="tour-body">{t(active.body)}</p>
    <div className="tour-actions"><button className="link" onClick={()=>finish(false)}>{t('Skip tour')}</button><div><button className="secondary" disabled={step===0} onClick={()=>go((step??0)-1)}>{t('Back')}</button><button onClick={()=>step===last?finish(true):go((step??0)+1)}>{step===last?t('Get started'):t('Next')}</button></div></div>
   </>}
  </dialog></>;
}
