// The public page's walk through one sample shop's next 30 days. A 3D world stays pinned behind the story and changes
// shape chapter by chapter; it ends on the Capzoryx mark. Devices that cannot draw it (or ask to save data) see a still picture.
import {useEffect,useRef,useState,type CSSProperties,type ReactNode} from 'react';
import {Icon} from './Icon';
import {Logo} from './Logo';
import {LANGUAGES,t,T,useI18n} from './i18n';
import {useDataSaver} from './dataSaver';
import {RESERVE,START_CASH,dayDate,flatLoan,planA,planWith,project,realistic} from './world/journeyData';
import type {World} from './world/world';
import './journey.css';

const values=project(realistic);
const rescued=project(planA);
const breach=values.findIndex(v=>v<RESERVE);
const low=Math.min(...values),lowDay=values.indexOf(low),back=values.findIndex((v,i)=>i>breach&&v>=RESERVE);
const LOAN=flatLoan(200000,9,12);
const saved=Math.min(...rescued);

const ALL=[true,true,true];
const PLAN_STEPS=[{icon:'down',text:T('Collect {amount} early')},{icon:'Invoices',text:T('Split the big bill in two')},{icon:'Financing',text:T('Borrow the cheapest fair loan')}];
const reduced=()=>{try{return matchMedia('(prefers-reduced-motion: reduce)').matches;}catch{return false;}};
function canRun3D(saveData:boolean){
  if(saveData)return false;
  try{return !!document.createElement('canvas').getContext('webgl2');}catch{return false;}
}
const locale=(code:string)=>code==='en'?'en-IN':code==='bn'?'bn-BD':code;
const taka=(v:number,code:string)=>`${v<0?'−':''}${code==='bn'?'৳':'Tk '}${Math.round(Math.abs(v)).toLocaleString(locale(code))}`;
const num=(v:number,code:string,digits=0)=>v.toLocaleString(locale(code),{minimumFractionDigits:digits,maximumFractionDigits:digits});
const when=(d:number,code:string)=>dayDate(d).toLocaleDateString(locale(code),{day:'numeric',month:'short'});

function Chapter({id,side='left',children}:{id?:string;side?:'left'|'right'|'centre'|'hero';children:ReactNode}){
  return <article id={id} className={`chap chap-${side}`}><div className="chap-in"><div className="chap-txt">{children}</div></div></article>;
}
function Scene({id,side='left',children,end}:{id:string;side?:'left'|'right'|'centre'|'wide';children:ReactNode;end?:ReactNode}){
  return <section id={id} className={`chap scene scene-${side}${end?' scene-end':''}`}><div className="scene-in rv">{children}</div>{end}</section>;
}

/** A small glass card of figures that sits under a chapter's words, so every stop of the story says something exact. */
function Fact({rows,note}:{rows:[ReactNode,ReactNode,('bad'|'good')?][];note?:ReactNode}){
  return <div className="glass fact">{rows.map(([k,v,tone],i)=><p key={i}><span>{k}</span><b className={tone??''}>{v}</b></p>)}{note&&<small>{note}</small>}</div>;
}

const WHO=[T('Grocers'),T('Tea stalls'),T('Tailors'),T('Garment suppliers'),T('Repair shops'),T('Pharmacies'),T('Online sellers'),T('Wholesalers')];
const FEATURES:{icon:string;title:string;text:string}[]=[
  {icon:'camera',title:T('Photo to record'),text:T('Snap a bill or receipt and we read the supplier, date, amount and due date for you.')},
  {icon:'pen',title:T('Just say it'),text:T('Type what you paid or received, like a message, and it becomes a record.')},
  {icon:'Invoices',title:T('Bills and due dates'),text:T('Every unpaid bill in one list, so nothing is paid late or twice.')},
  {icon:'Approvals',title:T('Safe payments'),text:T('Review the supplier and amount. Workspaces with an approver require a separate approval.')},
  {icon:'Financing',title:T('Compare loan offers'),text:T('Find the true yearly cost and the offer your cash flow can carry.')},
  {icon:'Audit',title:T('Reports and history'),text:T('Download a PDF report and see a clear, tamper-evident history.')},
];
const FAQ:{q:string;a:string}[]=[
  {q:T('Is it free?'),a:T('Yes. You can create a workspace and use every feature at no cost.')},
  {q:T('Does it move my money?'),a:T('No. It records and plans. Approving a payment writes it in your books; no bank transfer is made.')},
  {q:T('Who can see my records?'),a:T('Only you and people you invite. You choose who can add records, approve payments or view the books.')},
  {q:T('What does a lender see?'),a:T('Only what you share: monthly totals, five plain checks and a screening band. Never your customers, suppliers or single entries. You can stop it at any time.')},
  {q:T('Which currencies are supported?'),a:T('Over 150 currencies, with live exchange rates for converted values.')},
  {q:T('What if I forget my password?'),a:T('Ask for a code by email, or use the recovery key you saved when you signed up.')},
];

/* ---------- Scene 9: a phone you can try without signing up ---------- */
const DEMOS=[
  {id:'say',title:T('Say a whole week of spending'),sub:T('Bangla, Banglish or English. You check every draft before it is saved.')},
  {id:'scan',title:T('Snap a supplier bill'),sub:T('The amount, due date and supplier are read for you, then checked for duplicates.')},
  {id:'ask',title:T('Ask about your own books'),sub:T('Every answer shows the records it used, so you can check it.')},
] as const;
type Demo=(typeof DEMOS)[number]['id'];
const SAID='Shombar dokan bhara 5000 dilam, tarpor transport 300';
function SayDemo(){
  const {code}=useI18n();const words=SAID.split(' ');
  const [k,setK]=useState(-1);const [kept,setKept]=useState(false);
  useEffect(()=>{if(k<0||k>words.length)return;const id=setTimeout(()=>setK(k+1),k===words.length?500:240);return()=>clearTimeout(id);},[k,words.length]);
  const done=k>words.length;
  return <div className="dm dm-say">
    <button type="button" className={`dm-mic${k>=0&&!done?' on':''}`} onClick={()=>{setKept(false);setK(0);}} aria-label={t('Play the sample sentence')}><Icon name="Assistant"/></button>
    <p className="dm-said" aria-live="polite">{k<0?t('Tap the microphone'):<>“{words.slice(0,k).join(' ')}{!done&&<i className="caret"/>}”</>}</p>
    <ul className={`dm-rows${done?' in':''}`} aria-hidden={!done}><li><span>{t('Shop rent')}</span><b>{taka(-5000,code)}</b></li><li><span>{t('Transport')}</span><b>{taka(-300,code)}</b></li></ul>
    <button type="button" className="dm-btn" disabled={!done||kept} onClick={()=>setKept(true)}>{kept?t('Saved as two records ✓'):t('Looks right, save both')}</button>
  </div>;
}
function ScanDemo(){
  const {code}=useI18n();const [step,setStep]=useState(0);
  return <div className="dm dm-scan">
    <span className="dm-top">{t('Supplier bill')}</span>
    <div className={`dm-bill${step?' read':''}`} aria-hidden="true"><i/><i/><i/><i/><b/></div>
    <ul className={`dm-rows${step?' in':''}`} aria-hidden={!step}><li><span>{t('Material supplier')}</span><b>{taka(-420000,code)}</b></li><li><span>{t('Due')}</span><b>{when(6,code)}</b></li></ul>
    <button type="button" className="dm-btn" onClick={()=>setStep(step?0:1)}>{step?t('Scan another'):t('Read the sample bill')}</button>
  </div>;
}
const QA=[
  {q:T('How much cash do I have?'),a:T('{cash}. That is {spare} above your safe limit.'),s:T('From your cleared records')},
  {q:T('Can I pay the material bill?'),a:T('Not in full on {date}. Split it, collect one due early and take the cheapest loan, and it works.'),s:T('From the 30-day forecast')},
];
function AskDemo(){
  const {code}=useI18n();const [i,setI]=useState(0);
  const vars={cash:taka(START_CASH,code),spare:taka(START_CASH-RESERVE,code),date:when(6,code)};
  return <div className="dm dm-ask">
    <div className="dm-chat" key={i} aria-live="polite"><p className="me">{t(QA[i].q)}</p><p className="it">{t(QA[i].a,vars)}<small>{t(QA[i].s)}</small></p></div>
    <div className="dm-qs">{QA.map((x,n)=><button type="button" key={n} aria-pressed={n===i} onClick={()=>setI(n)}>{t(x.q)}</button>)}</div>
  </div>;
}
const DEMO_UI:Record<Demo,()=>React.JSX.Element>={say:SayDemo,scan:ScanDemo,ask:AskDemo};
function Inside(){
  const [d,setD]=useState<Demo>('say');const Ui=DEMO_UI[d];
  return <Scene id="inside" side="wide"><div className="ins">
    <div className="ins-l"><h2>{t('Nothing to read up on. Just try it.')}</h2>
      <div className="ins-list" role="tablist" aria-label={t('What it can do')}>{DEMOS.map(x=><button type="button" key={x.id} role="tab" id={`dt-${x.id}`} aria-controls="dm-panel" aria-selected={d===x.id} onClick={()=>setD(x.id)}><b>{t(x.title)}</b><span><small>{t(x.sub)}</small></span></button>)}</div></div>
    <div className="phone" role="tabpanel" id="dm-panel" aria-labelledby={`dt-${d}`}><div className="phone-face"><span className="phone-cam" aria-hidden="true"/><Ui key={d}/></div></div>
  </div>
  <ul className="feats" aria-label={t('Everything your business money needs, in one place')}>{FEATURES.map(f=><li key={f.title}><Icon name={f.icon}/><b>{t(f.title)}</b><span>{t(f.text)}</span></li>)}</ul></Scene>;
}

/* ---------- Scene 10: the loan sum, done in front of you ---------- */
function LoanTruth(){
  const {code}=useI18n();
  const [amt,setAmt]=useState(200000);const [flat,setFlat]=useState(9);const [mon,setMon]=useState(12);
  const r=flatLoan(amt,flat,mon);
  const rows:[string,string,number,number,number,number,(n:number)=>void][]=[
    [t('Amount'),taka(amt,code),20000,500000,10000,amt,setAmt],
    [t('Rate they quote (flat)'),`${num(flat,code,flat%1?1:0)}%`,4,20,0.5,flat,setFlat],
    [t('Months'),num(mon,code),3,24,1,mon,setMon],
  ];
  return <Scene id="truth" side="left"><h2>{t('What does your loan really cost?')}</h2>
    <div className="glass truth">
      {rows.map(([label,show,min,max,step,v,set])=><label key={label}><span>{label}<b>{show}</b></span><input type="range" min={min} max={max} step={step} value={v} onChange={e=>set(Number(e.target.value))} style={{'--p':`${((v-min)/(max-min))*100}%`} as CSSProperties}/></label>)}
      <div className="truth-out" aria-live="polite"><div className="said"><small>{t('They say')}</small><b>{num(flat,code,flat%1?1:0)}%</b></div><div className="real"><small>{t('Really, per year')}</small><b>{num(r.yearly,code,1)}%</b></div></div>
      <p>{t('You pay {pay} a month, {interest} in interest.',{pay:taka(r.pay,code),interest:taka(r.interest,code)})}</p>
    </div></Scene>;
}

/* ---------- Scene 11: what happens behind one spoken sentence ---------- */
const STEPS=[
  {name:T('You speak'),text:T('“Paid 5,000 for the shop.” Any mix of Bangla and English. With no signal, the phone keeps it and sends it later.')},
  {name:T('It drafts'),text:T('The sentence becomes a draft: rent, 5,000, today. Every amount is checked against the words you said.')},
  {name:T('You approve'),text:T('Nothing enters the books until you confirm. Payments also need your approver. Corrections keep the old value visible.')},
  {name:T('The month redraws'),text:T('Plain arithmetic, not a chatbot’s guess, replays your next 30 days with bills, dues and habits.')},
  {name:T('It warns, with a plan'),text:T('If a day falls below your safe limit, you hear about it, with steps you can take. You take them, not the app.')},
];
function Behind(){
  const ref=useRef<HTMLDivElement>(null);const [seen,setSeen]=useState(false);const [i,setI]=useState(0);const [held,setHeld]=useState(false);
  useEffect(()=>{if(!('IntersectionObserver' in window)||!ref.current)return;const io=new IntersectionObserver(([e])=>setSeen(e.isIntersecting),{threshold:.4});io.observe(ref.current);return()=>io.disconnect();},[]);
  useEffect(()=>{if(!seen||held||reduced())return;const id=setTimeout(()=>setI(x=>(x+1)%STEPS.length),4200);return()=>clearTimeout(id);},[seen,held,i]);
  return <Scene id="behind" side="centre"><h2>{t('What happens behind one sentence.')}</h2>
    <div className="flow" ref={ref} style={{'--i':i} as CSSProperties}>
      <div className="flow-rail" role="tablist" aria-label={t('Steps')}>{STEPS.map((s,n)=><button type="button" key={s.name} role="tab" aria-selected={n===i} className={n<i?'done':''} onClick={()=>{setHeld(true);setI(n);}}><i/>{t(s.name)}</button>)}</div>
      <p className="flow-txt" key={i} role="tabpanel">{t(STEPS[i].text)}</p>
    </div></Scene>;
}

export default function Journey({onStart}:{onStart:()=>void}){
  const {code}=useI18n();const saveData=useDataSaver();
  const root=useRef<HTMLDivElement>(null);const canvas=useRef<HTMLCanvasElement>(null);const hud=useRef<HTMLDivElement>(null);
  const [mode,setMode]=useState<'loading'|'on'|'off'>('loading');
  // The visitor can switch each step of Rahim's plan off and see what is left of the bridge.
  const [steps,setSteps]=useState(ALL);const chosen=useRef(ALL);const scene=useRef<World|null>(null);
  const plan=project(planWith(steps)),planLow=Math.min(...plan),planDays=plan.filter(v=>v<RESERVE).length;
  function choose(next:boolean[]){chosen.current=next;setSteps(next);scene.current?.setPlan(project(planWith(next)),next);}

  // Sections slide up as they enter; with reduced motion they are simply there.
  useEffect(()=>{
    const el=root.current;if(!el||reduced()||!('IntersectionObserver' in window))return;
    el.classList.add('js-motion');
    const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target);}}),{threshold:.12});
    el.querySelectorAll('.rv').forEach(n=>io.observe(n));
    return()=>io.disconnect();
  },[]);

  // The 3D world loads after the words are on screen, and only on devices that can draw it.
  useEffect(()=>{
    if(!canRun3D(saveData)){setMode('off');return;}
    setMode('loading');
    let world:World|null=null,gone=false;
    const el=root.current!,cv=canvas.current!,h=hud.current!;
    const out={day:h.querySelector<HTMLElement>('.hud-day')!,val:h.querySelector<HTMLElement>('.hud-val')!};
    let shown='';
    const onFrame=(time:number,day:number,v:number)=>{
      const d=Math.round(day),key=`${d}|${v}`;
      h.style.setProperty('--p',String(Math.min(1,day/30)));
      if(key!==shown){shown=key;out.day.textContent=d===0?t('Today'):when(d,code);out.val.textContent=taka(v,code);h.classList.toggle('neg',v<RESERVE);}
      h.classList.toggle('end',time>6.2);
      if(chosen.current!==ALL&&(time<2.3||time>3.5))choose(ALL); // the story goes on with the full plan
    };
    const onScroll=()=>{
      if(!world)return;
      // Each chapter holds the view still while it is read, then the camera travels to the next.
      const vh=window.innerHeight,y=window.scrollY-el.offsetTop,chaps=[...el.querySelectorAll<HTMLElement>('.chap')];
      let tt=0;
      for(let i=0;i<chaps.length;i++){
        const top=chaps[i].offsetTop,dwell=Math.max(1,chaps[i].offsetHeight-vh);
        if(y<top)break;
        const k=(y-top)/dwell;
        tt=k<=1?i-(i?.14:0)+k*(i?.28:.14):i+.14+Math.min(1,(y-top-dwell)/vh)*(i===chaps.length-1?.16:.72);
      }
      world.setT(tt);
      // Words stay in their own place and fade, so they never slide across the date bar or the next words.
      for(const c of chaps){
        if(c.classList.contains('scene'))break;
        const d=y-c.offsetTop,over=d<0?d:Math.max(0,d-(c.offsetHeight-vh)),k=Math.min(1,Math.abs(over)/vh/.42),box=c.firstElementChild as HTMLElement,o=String(Math.round(Math.max(0,1-k*1.15)*100)/100);
        if(o===box.dataset.o)continue;
        box.dataset.o=o;box.style.opacity=o;box.style.translate=`0 ${Math.sign(over)*k*.36*vh}px`;box.style.pointerEvents=k>.5?'none':'';
      }
    };
    // How far down the last screen its closing words begin; the 3D mark fits itself above them.
    const measure=()=>{let y=0;for(let n=el.querySelector<HTMLElement>('.scene-end h2');n;n=n.offsetParent as HTMLElement|null)y+=n.offsetTop;let top=0;for(let n:HTMLElement|null=el;n;n=n.offsetParent as HTMLElement|null)top+=n.offsetTop;world?.setEnd((y-(top+el.offsetHeight-window.innerHeight))/window.innerHeight);};
    const onSize=()=>{world?.resize();measure();onScroll();};
    const io=new IntersectionObserver(([e])=>world?.setVisible(e.isIntersecting));
    const start=async()=>{
      try{
        const bn=code==='bn';
        const [{createWorld}]=await Promise.all([import('./world/world'),document.fonts.load('600 60px "Anek Bangla"',bn?'রহিম ১৭.৫%':'Rahim 17.5%').catch(()=>[]),document.fonts.load('700 60px "Anek Mini"','৳').catch(()=>[])]);
        if(gone)return;
        world=await createWorld(cv,{
          cash:values,plan:rescued,reserve:RESERVE,reduced:reduced(),onFrame,
          text:{shop:t('RAHIM GARMENTS'),flat:`${num(9,code)}%`,flatSub:t('flat'),real:`${num(LOAN.yearly,code,1)}%`,realSub:t('true yearly cost'),
            steps:[t('1 · Collect early'),t('2 · Split the bill'),t('3 · Fair loan')],before:t('If he does nothing'),after:t('With the plan'),
            sms:'+ '+taka(12000,code),smsSub:t('Payment SMS'),bill:taka(420000,code),billSub:t('Material bill'),voice:t('Voice note'),khata:t('Khata page')},
        },()=>gone);
        if(!world)return;
        if(gone){world.dispose();return;}
        scene.current=world;if(chosen.current!==ALL)world.setPlan(project(planWith(chosen.current)),chosen.current);
        measure();onScroll();io.observe(el);setMode('on');
      }catch{if(!gone)setMode('off');}
    };
    // Nothing heavy starts until the story is close, so the sign-in form above stays quick on slow phones.
    const near=new IntersectionObserver(([e])=>{if(e.isIntersecting){near.disconnect();void start();}},{rootMargin:'0px 0px 60% 0px'});
    near.observe(el);
    window.addEventListener('scroll',onScroll,{passive:true});window.addEventListener('resize',onSize);
    // Drag anywhere that is not words or a control to look around. Vertical swipes still scroll the page.
    let drag:{id:number;x:number;y:number}|null=null;
    const down=(e:PointerEvent)=>{
      if(!world||e.button||(e.target as Element).closest('.chap-txt,.glass,a,button,input,select,summary,label,h2,p,ul,ol,details,footer'))return;
      drag={id:e.pointerId,x:e.clientX,y:e.clientY};
    };
    const move=(e:PointerEvent)=>{
      if(!drag||e.pointerId!==drag.id)return;
      el.classList.add('is-turning');
      world?.turn((e.clientX-drag.x)/window.innerWidth*2.2,(e.clientY-drag.y)/window.innerHeight*.7);drag.x=e.clientX;drag.y=e.clientY;
    };
    const drop=(e:PointerEvent)=>{if(!drag||e.pointerId!==drag.id)return;drag=null;el.classList.remove('is-turning');world?.letGo();};
    el.addEventListener('pointerdown',down);window.addEventListener('pointermove',move,{passive:true});window.addEventListener('pointerup',drop);window.addEventListener('pointercancel',drop);
    return()=>{gone=true;near.disconnect();io.disconnect();window.removeEventListener('scroll',onScroll);window.removeEventListener('resize',onSize);el.removeEventListener('pointerdown',down);window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',drop);window.removeEventListener('pointercancel',drop);scene.current=null;world?.dispose();};
  },[code,saveData]);

  const pic=code==='bn'?'bn':'en';
  return <div className="land dark-band journey-wrap" ref={root}>
    <section id="journey" className={`journey is-${mode}`} aria-label={t('One shop’s next 30 days')}>
      <div className="stage" aria-hidden="true">
        <picture className="poster" key={`poster-${pic}`}><source media="(max-aspect-ratio: 95/100)" srcSet={`/poster/${pic}-tall.webp`}/><img src={`/poster/${pic}-wide.webp`} alt="" loading="lazy" decoding="async"/></picture>
        {mode!=='off'&&<canvas ref={canvas} className="world" key={`world-${code}`}/>}
        <div className="veil"/>
        <div className="hud" ref={hud}><b className="hud-day">{t('Today')}</b><span className="hud-track"><i/><em style={{left:`${(breach/30)*100}%`}}/></span><b className="hud-val">{taka(values[0],code)}</b></div>
      </div>

      <div className="chaps">
        <Chapter side="hero">
          <p className="eyebrow">{t('A sample business · the next 30 days')}</p>
          <h1>{t('See tomorrow’s cash')} <span>{t('today.')}</span></h1>
          <p>{t('Say your sales and costs out loud, or snap a bill. Capzoryx')} <b>{t('warns you weeks before cash runs short')}</b>.</p>
          <a className="walk" href="#how"><i aria-hidden="true"/> {t('Scroll to walk through Rahim’s next 30 days')}</a>
          {mode==='on'&&<p className="drag-hint"><Icon name="turn"/> {t('Drag the scene to look around')}</p>}
        </Chapter>

        <Chapter id="how">
          <h2>{t('You speak. The road gets built.')}</h2>
          <p>{t('Every sale, bill and bKash SMS becomes a piece of the road ahead. The higher the road, the more cash you have.')}</p>
          <Fact rows={[[t('Sale · from a bKash SMS'),'+'+taka(12000,code),'good'],[t('Shop rent · said out loud'),taka(-5000,code)],
            [t('Material bill · from a photo'),taka(-420000,code)],[t('Cash today'),taka(START_CASH,code)]]} note={t('Three ways in. You check each one before it is saved.')}/>
        </Chapter>

        <Chapter side="right">
          <h2 className="bad">{t('On {date}, the road drops.',{date:when(6,code)})}</h2>
          <p>{t('A {bill} material bill lands before the customers pay. Most shops find out that morning. Rahim knows today.',{bill:taka(420000,code)})}</p>
          <Fact rows={[[t('Safe limit he set'),taka(RESERVE,code)],[t('First day below it'),when(breach,code),'bad'],[t('Lowest point, if he does nothing'),taka(low,code),'bad']]}/>
        </Chapter>

        <Chapter>
          <h2>{t('So he builds the bridge first.')}</h2>
          <ol className="steps3">{PLAN_STEPS.map((s,i)=><li key={s.icon}><button type="button" aria-pressed={steps[i]} onClick={()=>{const next=steps.map((v,n)=>n===i?!v:v);choose(next.every(Boolean)?ALL:next);}}><Icon name={s.icon}/><span>{t(s.text,{amount:taka(80000,code)})}</span><i aria-hidden="true"/></button></li>)}</ol>
          <p className="steps-try">{t('Try it: switch a step off and watch the bridge.')}</p>
          <p>{t('Each step needs his yes, and his approver’s. Capzoryx never moves money by itself.')}</p>
          <Fact rows={[[t('Lowest point with the plan'),taka(planLow,code),planLow<RESERVE?'bad':'good'],[t('Days below the safe limit'),num(planDays,code),planDays?'bad':'good']]}/>
        </Chapter>

        <Chapter id="fair">
          <h2>{t('“{flat}% flat” is really {real}%.',{flat:num(9,code),real:num(LOAN.yearly,code,1)})}</h2>
          <p>{t('You repay every month, but pay interest on the full amount all year. Capzoryx turns the sign around before you sign.')}</p>
          <Fact rows={[[t('Loan'),taka(200000,code)],[t('Monthly payment'),taka(LOAN.pay,code)],[t('Interest over 12 months'),taka(LOAN.interest,code)],[t('True yearly cost'),`${num(LOAN.yearly,code,1)}%`,'bad']]}/>
        </Chapter>

        <Chapter side="right">
          <h2>{t('Your own records open the gate.')}</h2>
          <p>{t('No salary slips, no bank history? With your yes, a bank or SME foundation gets a read-only credit view of your records. They see totals and checks, never your customers. You stop it any time.')}</p>
          <Fact rows={[[t('Screening band'),'B · 4/5','good'],[t('Receipts steady month to month'),'✓','good'],[t('More in than out, on average'),'✓','good'],[t('Shortfall in the next 30 days'),t('Planned for')],[t('Shared for'),t('{n} days',{n:num(30,code)})]]}
            note={t('Lenders connect through MCP or a plain API. A signed passport with a QR code works too.')}/>
        </Chapter>

        <Chapter side="centre">
          <h2>{t('{date}. Still open, still standing.',{date:when(25,code)})}</h2>
          <p>{t('The export order pays. Rahim crossed the gap because he saw it coming.')}</p>
          <Fact rows={[[t('Cash on {date}',{date:when(29,code)}),taka(rescued[rescued.length-1],code),'good'],[t('Lowest point'),taka(saved,code)]]}/>
        </Chapter>

        <Scene id="country" side="left">
          <h2>{t('Made for the shops that keep the lights on.')}</h2>
          <p>{t('Grocers, tea stalls, tailors, garment suppliers, repair shops. Most keep their books on paper and in their heads. See next month early, and many loans never need to happen.')}</p>
          <ul className="chips">{WHO.map(w=><li key={w}>{t(w)}</li>)}</ul>
          <p className="langs"><Icon name="globe"/> {t('Bangla, Banglish and English, and {n} languages in all.',{n:num(LANGUAGES.length,code)})}</p>
        </Scene>

        <Scene id="month" side="right">
          <h2>{t('The whole month, before it happens.')}</h2>
          <div className="glass month-facts">
            <p><small>{t('First day below the safe limit')}</small><b className="bad">{when(breach,code)}</b></p>
            <p><small>{t('Lowest point')}</small><b className="bad">{taka(low,code)}</b><small>{when(lowDay,code)}</small></p>
            <p><small>{t('Back above the limit')}</small><b>{when(back,code)}</b></p>
          </div>
          <p>{t('The red stretch is the warning. It arrives weeks early, so there is time to act.')}</p>
        </Scene>

        <Inside/>
        <LoanTruth/>
        <Behind/>

        <Scene id="promise" side="wide">
          <div className="two"><div>
          <h2>{t('Your money. Your decision.')}</h2>
          <ul className="promise">
            <li><Icon name="check"/><span><b>{t('It never moves money.')}</b> {t('Marking a bill as paid only writes it down. You pay the way you already do.')}</span></li>
            <li><Icon name="Approvals"/><span><b>{t('A second person approves.')}</b> {t('Add an approver and every payment waits for their yes.')}</span></li>
            <li><Icon name="globe"/><span><b>{t('Private by default.')}</b> {t('No bank connection. A lender sees only what you choose to share, and only until you stop it.')}</span></li>
            <li><Icon name="Audit"/><span><b>{t('Nothing is quietly changed.')}</b> {t('Every change is chained to the one before, so a lender can trust the history.')}</span></li>
          </ul></div>
          <div className="faq-j"><h2>{t('Good to know')}</h2>{FAQ.map(x=><details key={x.q}><summary>{t(x.q)}</summary><p>{t(x.a)}</p></details>)}</div></div>
        </Scene>

        <Scene id="start" side="centre" end={<footer className="end-foot"><span><Logo size={22}/> Capzoryx Copilot</span><span>{t('Sample business · fictional figures')}</span><span><a href="/demo">{t('Sample demo')}</a> · <a href="/partner">{t('For lenders')}</a> · <a href="/docs">{t('Documentation')}</a> · <a href="/.well-known/capzoryx-passport-key.json">{t('Passport key')}</a></span></footer>}>
          <h2>{t('Rahim saw it coming.')} <span>{t('Now it’s your turn.')}</span></h2>
          <p>{t('Start with the cash you have today. Capzoryx draws the road to tomorrow.')}</p>
          <div className="lt-cta"><button type="button" className="btn primary" onClick={onStart}>{t('Start free')} <Icon name="arrow"/></button><a className="btn ghost" href="/demo">{t('Open the sample demo')}</a></div>
        </Scene>
      </div>
    </section>
  </div>;
}
