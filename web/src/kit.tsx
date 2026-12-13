/** Small pieces shared by Today, Customers and the shop pages. */
import {useEffect,useRef,useState,type ReactNode} from 'react';
import {Icon} from './Icon';
import {t} from './i18n';
import {speak,stopSpeaking} from './speech';

export const calm=()=>window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
/** A figure that counts to its new value, so the change is seen and not only read. */
export function CountUp({value,format,className}:{value:number;format:(n:number)=>string;className?:string}){
  const [shown,setShown]=useState(value);const from=useRef(value);
  useEffect(()=>{
    const start=from.current;from.current=value;
    if(start===value||calm()){setShown(value);return;}
    const began=performance.now();let frame=0;
    const step=(now:number)=>{const k=Math.min(1,(now-began)/600);setShown(Math.round(start+(value-start)*(1-(1-k)**3)));if(k<1)frame=requestAnimationFrame(step);};
    frame=requestAnimationFrame(step);return()=>cancelAnimationFrame(frame);
  },[value]);
  return <b className={className}>{format(shown)}</b>;
}

const read=(key:string)=>{try{return localStorage.getItem(key);}catch{return null;}};
/** The phone's own voice speaks first. An online voice is used only after the owner has agreed, here or in the assistant. */
export function useVoice(){
  const [playing,setPlaying]=useState(false);
  const [offer,setOffer]=useState<string|null>(null);
  const can='speechSynthesis' in window;
  useEffect(()=>()=>{if('speechSynthesis' in window)stopSpeaking();},[]);
  async function say(text:string,online=read('capzoryx-online-voice')==='1'){
    if(!can)return;
    setOffer(null);setPlaying(true);
    const result=await speak(text,{online,rate:Number(read('capzoryx-voice-rate'))||1,onEnd:()=>setPlaying(false)});
    if(result!=='speaking')setPlaying(false);
    if(result==='online-only')setOffer(text);
  }
  const ask=offer&&<div className="chat-offer"><p>{t('This device has no offline voice for this language. Your browser has an online voice, but it sends the reply text to the browser’s maker.')}</p>
    <button type="button" onClick={()=>{try{localStorage.setItem('capzoryx-online-voice','1');}catch{/* asks again next time */}void say(offer,true);}}>{t('Use the online voice')}</button>
    <button type="button" className="secondary" onClick={()=>setOffer(null)}>{t('Cancel')}</button></div>;
  return {can,playing,say,stop:()=>{stopSpeaking();setPlaying(false);},ask};
}
export type Voice=ReturnType<typeof useVoice>;
export function Listen({voice,text}:{voice:Voice;text:string}){
  if(!voice.can)return null;
  return <button type="button" className="secondary lv-listen" aria-pressed={voice.playing} onClick={()=>voice.playing?voice.stop():void voice.say(text)}><Icon name={voice.playing?'stop':'speaker'}/><span>{voice.playing?t('Stop'):t('Listen')}</span></button>;
}

export function Dialog({open,onClose,title,children}:{open:boolean;onClose:()=>void;title:string;children:ReactNode}){
  const box=useRef<HTMLDialogElement>(null);
  useEffect(()=>{const d=box.current;if(!d)return;if(open&&!d.open)d.showModal();if(!open&&d.open)d.close();},[open]);
  return <dialog ref={box} className="lv-sheet" aria-label={title} onCancel={e=>{e.preventDefault();onClose();}} onClick={e=>{if(e.target===box.current)onClose();}}>
    {open&&<div className="lv-sheet-in"><header><h2>{title}</h2><button type="button" className="secondary icon-button" aria-label={t('Close')} onClick={onClose}><Icon name="close"/></button></header>{children}</div>}</dialog>;
}
