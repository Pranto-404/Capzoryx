/** Reading replies aloud: clean the text for the ear, choose the clearest voice, and speak one sentence at a time. */
const BANGLA=/[\u0981-\u09e3]/u;  // letters only: the taka sign sits in the same block and English replies use it too
const CLEAR=/natural|neural|online|google|premium|enhanced|siri/i;

/** Symbols and commas that a voice would skip or read letter by letter. */
export function forSpeech(text:string):string{
  const bangla=BANGLA.test(text);
  return text
    .replace(/https?:\/\/\S+/g,'')
    .replace(/^\s*(?:#{1,4}|[-*•])\s+/gm,'')
    .replace(/[*_`#]/g,'')
    .replace(/([\d০-৯]),(?=[\d০-৯])/g,'$1')
    .replace(/([\d০-৯]+)\.(?:00|০০)(?![\d০-৯])/g,'$1')
    .replace(/(-?)(?:৳|BDT|Tk\.?)\s?(-?)([\d০-৯]+(?:\.[\d০-৯]+)?)/g,(_,a,b,n)=>`${a||b?(bangla?'মাইনাস ':'minus '):''}${n} ${bangla?'টাকা':'taka'}`)
    .replace(/%/g,bangla?' শতাংশ':' percent')
    .replace(/\s+·\s+/g,', ')
    .replace(/[ \t]+/g,' ')
    .trim();
}

/** Short pieces: browsers cut off long ones, and a pause between sentences is easier to follow. */
export function sentences(text:string):string[]{
  return forSpeech(text).split(/(?<=[.!?।])\s+|\n+/).map(v=>v.trim()).filter(v=>/[\p{L}\d]/u.test(v));
}

type Voice=Pick<SpeechSynthesisVoice,'lang'|'name'|'localService'>;
export function pickVoice<V extends Voice>(voices:readonly V[],text:string,online:boolean):V|null{
  const lang=BANGLA.test(text)?'bn':'en';
  const score=(v:V)=>(CLEAR.test(v.name)?4:0)+(/-(?:BD|IN|US|GB)$/i.test(v.lang)?1:0)+(/-BD$/i.test(v.lang)?1:0);
  return voices.filter(v=>v.lang.toLowerCase().startsWith(lang)&&(online||v.localService)).sort((a,b)=>score(b)-score(a))[0]||null;
}

function loadedVoices():Promise<SpeechSynthesisVoice[]>{
  const synth=window.speechSynthesis,now=synth.getVoices();
  if(now.length)return Promise.resolve(now);
  return new Promise(resolve=>{
    const done=()=>{clearTimeout(timer);synth.removeEventListener('voiceschanged',done);resolve(synth.getVoices());};
    const timer=setTimeout(done,1200);
    synth.addEventListener('voiceschanged',done);
  });
}

let turn=0;
export function stopSpeaking(){turn++;window.speechSynthesis?.cancel();}

/** 'online-only' means the browser has a voice for this language but it sends the text to the browser's maker. */
export async function speak(text:string,{online,rate,onEnd}:{online:boolean;rate:number;onEnd:()=>void}):Promise<'speaking'|'online-only'|'none'>{
  stopSpeaking();
  const mine=turn,voices=await loadedVoices();
  if(mine!==turn)return 'speaking';
  const voice=pickVoice(voices,text,online);
  if(!voice)return pickVoice(voices,text,true)?'online-only':'none';
  const parts=sentences(text);
  const next=(i:number)=>{
    if(mine!==turn)return;
    if(i>=parts.length){onEnd();return;}
    const line=new SpeechSynthesisUtterance(parts[i]);
    line.voice=voice;line.lang=voice.lang;line.rate=rate;
    line.onend=()=>next(i+1);
    line.onerror=()=>{if(mine===turn)onEnd();};
    window.speechSynthesis.speak(line);
  };
  next(0);
  return 'speaking';
}
