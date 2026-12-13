import {useEffect,useMemo,useRef,useState,type CSSProperties,type KeyboardEvent} from 'react';
import {createPortal} from 'react-dom';
import {Icon} from './Icon';
import {t,T} from './i18n';

/** `show` is the part of the page the step talks about; it stays clear together with the target. */
type Step={page:string;target:string;show?:string;title:string;body:string};
const PAGE='page';
const allSteps:Step[]=[
 {page:'Overview',target:'#workspace h1, .app-bar-title',show:PAGE,title:T('Welcome to Capzoryx Copilot'),body:T('Your shop’s money in one place. This one-minute tour shows the six pages you will use every day, and what is under More.')},
 {page:'Overview',target:'.today-cash',show:'.today > :first-child, .today-simple',title:T('Start here every morning'),body:T('See the cash in your hand, the day it may run short, and the decisions waiting for you. Press Listen to hear it.')},
 {page:'Overview',target:'.board',title:T('The next 30 days'),body:T('Every bar is a day. Slide across them to see your cash and what comes in or goes out. The dashed line is your safe limit.')},
 {page:'Data',target:'.jump-chips',show:PAGE,title:T('Add records in seconds'),body:T('Photograph a bill, speak, or type what happened like a message. You can say the whole day at once. Nothing is saved until you confirm it.')},
 {page:'Assistant',target:'[data-tour="Assistant"]',show:PAGE,title:T('Ask your books'),body:T('Ask about your balance or bills in Bangla, Banglish or English. Answers come from your own records.')},
 {page:'Cash flow',target:'[data-tour="Cash flow"]',show:PAGE,title:T('See what is coming'),body:T('Check the next 7 and 30 days and test what-if cases, such as a customer paying late. Scenarios never change your records.')},
 {page:'Customers',target:'[data-tour="Customers"]',show:PAGE,title:T('Who owes you'),body:T('See when each customer usually pays, prepare a polite reminder, and record the money when it comes.')},
 {page:'Research',target:'[data-tour="Research"]',show:PAGE,title:T('Your market'),body:T('Prices and shops like yours, with the source of every fact, and what to try next.')},
 {page:'Counter',target:'[data-tour="Counter"]',show:PAGE,title:T('The shop counter'),body:T('Tap the notes when someone pays and the phone says it aloud. Money you take home is kept apart.')},
 {page:'Stock',target:'[data-tour="Stock"]',show:PAGE,title:T('Stock and goal boxes'),body:T('See what runs out first and whether you can afford a refill, and save for something a few notes at a time.')},
 {page:'Invoices',target:'[data-tour="Invoices"]',show:PAGE,title:T('Bills, salaries and loans'),body:T('Every unpaid bill with its due date, staff pay, and loan offers at their true yearly cost. A payment is approved before it is recorded; the app never sends money.')},
 {page:'Settings',target:'[data-tour="Settings"]',show:PAGE,title:T('Make it yours'),body:T('Pick your language, invite teammates, turn on two-step sign-in and manage your data and connections.')},
 {page:'Overview',target:'.header-actions',title:T('You are ready'),body:T('Open this tour again any time from the menu or the question mark.')},
];

/** On phones most pages sit under More, and the assistant has no floating button; point at what is there instead. */
function spot(selector:string):Element|null{
 const found=document.querySelector(selector);
 if(found?.getBoundingClientRect().width)return found;
 return selector.startsWith('[data-tour')||selector==='.chat-launcher'?document.querySelector('nav .more-toggle')||found:found;
}

type Box={x:number;y:number;width:number;height:number};
/** `bn` is the bottom of a phone, above the row of page buttons. */
type Corner='br'|'bl'|'tr'|'tl'|'bn';
const phone=()=>innerWidth<=600;
/** The part of an element that is on the screen, with a little air around it. */
function frame(r:{left:number;top:number;right:number;bottom:number}|undefined,air:number):Box|null{
 if(!r||r.right-r.left<1||r.bottom-r.top<1)return null;
 const bar=document.querySelector('.app-tabs')?.getBoundingClientRect(),floor=bar?.height&&r.top<bar.top?bar.top:innerHeight;
 const x=Math.max(4,r.left-air),y=Math.max(4,r.top-air),right=Math.min(innerWidth-4,r.right+air),bottom=Math.min(floor-4,r.bottom+air);
 return right-x>8&&bottom-y>8?{x,y,width:right-x,height:bottom-y}:null;
}
/** Everything the open page shows below its heading, or the parts a step names. */
function area(show:string){
 const parts=[...document.querySelectorAll(show===PAGE?'#workspace > :not(header, footer, .chat-launcher, .chat-float), #workspace > .way > *':show)].map(e=>e.getBoundingClientRect()).filter(r=>r.width>40&&r.height>20);
 return parts.length?{left:Math.min(...parts.map(r=>r.left)),top:Math.min(...parts.map(r=>r.top)),right:Math.max(...parts.map(r=>r.right)),bottom:Math.max(...parts.map(r=>r.bottom))}:undefined;
}
/** The corner where the card hides least of what is being shown. */
function corner(boxes:Box[],w:number,h:number):Corner{
 const gap=phone()?16:24,options:Corner[]=phone()?['br','bn','tr']:['br','bl','tr','tl'];
 const hidden=(c:Corner)=>{const x=c[1]==='l'?gap:innerWidth-gap-w,y=c==='bn'?innerHeight-92-h:c[0]==='b'?innerHeight-gap-h:gap;
  // The first box is the thing itself, so covering it counts most. A page is read from its top left, so that corner counts next.
  return boxes.reduce((sum,b,i)=>sum+(i?{br:1,bn:1,bl:2.4,tr:2.4,tl:4}[c]:20)*Math.max(0,Math.min(x+w,b.x+b.width)-Math.max(x,b.x))*Math.max(0,Math.min(y+h,b.y+b.height)-Math.max(y,b.y)),0);};
 return options.reduce((best,c)=>hidden(c)<hidden(best)-1?c:best);
}
/** The blurred curtain covers the screen except for rounded windows over these boxes. */
function windows(boxes:Box[]){
 const R=12,hole=({x,y,width:w,height:h}:Box)=>`M${x+R} ${y}h${w-2*R}a${R} ${R} 0 0 1 ${R} ${R}v${h-2*R}a${R} ${R} 0 0 1 ${-R} ${R}h${2*R-w}a${R} ${R} 0 0 1 ${-R} ${-R}v${2*R-h}a${R} ${R} 0 0 1 ${R} ${-R}z`;
 return `path(evenodd,"M0 0H${innerWidth}V${innerHeight}H0z${boxes.filter((b,i)=>b.width>2*R&&b.height>2*R&&!boxes.some((o,k)=>k>i&&b.x>=o.x-3&&b.y>=o.y-3&&b.x+b.width<=o.x+o.width+3&&b.y+b.height<=o.y+o.height+3)).map(hole).join('')}")`;
}
export function QuickTour({ready,userId,currentPage,pages,navigate}:{ready:boolean;userId:string;currentPage:string;pages:string;navigate:(page:string)=>void}){
 // Someone on the team sees only the pages they can open.
 const steps=useMemo(()=>allSteps.filter(s=>pages.split('|').includes(s.page)),[pages]);
 const key=`safeledger-tour-v2:${userId}`;
 const [step,setStep]=useState<number|null>(null);
 const [boxes,setBoxes]=useState<Box[]>([]);const [side,setSide]=useState<Corner>('br');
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
  const now=steps[step];
  function measure(){
   const found=[frame(spot(now.target)?.getBoundingClientRect(),8),now.show?frame(area(now.show),8):null].filter((b):b is Box=>!!b);
   setBoxes(old=>JSON.stringify(old)===JSON.stringify(found)?old:found);
   const card=dialog.current;if(card)setSide(corner(found,card.offsetWidth,card.offsetHeight));
  }
  // The page can grow while its figures load.
  const watch=window.setInterval(measure,250);
  // The page for a step may still be loading, so look for the target for a short while.
  function find(){
   const target=spot(now.target),r=now.show?area(now.show):target?.getBoundingClientRect();
   if(target&&r){
    // A page goes to its top; a smaller part goes to the middle, or above the card on a phone.
    if(now.show)window.scrollTo({top:0,behavior:'instant'});
    else if(getComputedStyle(target.closest('header')??target).position==='static')window.scrollBy({top:r.top-(phone()?76:Math.max(90,(innerHeight-r.bottom+r.top)/2)),behavior:'instant'});
    if(target.closest('aside'))target.scrollIntoView({block:'nearest',behavior:'instant'});
    measure();return;
   }
   if(++tries<25)timer.id=window.setTimeout(find,120);else measure();
  }
  timer.id=window.setTimeout(find,30);
  window.addEventListener('resize',measure);window.addEventListener('scroll',measure,true);
  return()=>{window.clearTimeout(timer.id);window.clearInterval(watch);window.removeEventListener('resize',measure);window.removeEventListener('scroll',measure,true);};
 },[step,navigate,steps]);
 function finish(completed:boolean){try{localStorage.setItem(key,completed?'done':'skipped');}catch{/* Dismissal always works. */}dialog.current?.close();setStep(null);setBoxes([]);navigate(returnPage.current);requestAnimationFrame(()=>{window.scrollTo({top:scrollPosition.current,behavior:'instant'});launcher.current?.focus({preventScroll:true});});}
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
  {createPortal(<dialog ref={dialog} className={'quick-tour tour-'+side} style={{'--tour-windows':step===null?'none':windows(boxes)} as CSSProperties} aria-labelledby="tour-title" aria-describedby="tour-body" onKeyDown={onKey} onCancel={e=>{e.preventDefault();finish(false);}}>
   {active&&<>
    <svg className="tour-highlight" aria-hidden="true">{boxes[0]&&<rect x={boxes[0].x} y={boxes[0].y} width={boxes[0].width} height={boxes[0].height} rx="12"/>}</svg>
    <div className="tour-top"><span className="badge">{t('Quick start')}</span><span className="tour-count" role="status">{t('Step {n} of {total}',{n:(step??0)+1,total:steps.length})}</span><button className="link" aria-label={t('Close tutorial')} onClick={()=>finish(false)}>×</button></div>
    <div className="tour-progress" role="group" aria-label={t('Tutorial steps')}>{steps.map((s,i)=><button key={i} type="button" className={step!==null&&i<=step?'complete':''} aria-label={t('Go to step {n}',{n:i+1})} aria-current={i===step?'step':undefined} onClick={()=>go(i)}/>)}</div>
    <h2 id="tour-title" ref={heading} tabIndex={-1}>{t(active.title)}</h2>
    <p id="tour-body">{t(active.body)}</p>
    <div className="tour-actions"><button className="link" onClick={()=>finish(false)}>{t('Skip tour')}</button><div><button className="secondary" disabled={step===0} onClick={()=>go((step??0)-1)}>{t('Back')}</button><button onClick={()=>step===last?finish(true):go((step??0)+1)}>{step===last?t('Get started'):t('Next')}</button></div></div>
   </>}
  </dialog>,document.body)}</>;
}
