/** Opening the app used to make each request wait for the one before it. When this browser was signed in last time,
 * the session, the payslip check, the books and the workspace code are all asked for at once. Nothing is stored here:
 * the only thing kept is a yes/no note that someone was signed in. */
import {apiFetch} from './apiBase';

const NOTE='capzoryx-was-signed-in';
const PATHS=['/session','/payroll/me','/workspace'] as const;
type Path=typeof PATHS[number];
const early=new Map<Path,Promise<Response>>();

export function wasSignedIn():boolean{try{return localStorage.getItem(NOTE)==='1';}catch{return false;}}
export function noteSignedIn(yes:boolean){
  try{if(yes)localStorage.setItem(NOTE,'1');else localStorage.removeItem(NOTE);}catch{/* optional */}
  if(!yes)dropEarly();
}
export function dropEarly(){early.clear();}
export function warmUp(){
  if(!wasSignedIn()||!navigator.onLine)return;
  void import('./Workspace').catch(()=>{});
  for(const path of PATHS){
    const answer=apiFetch('/api'+path,{credentials:'same-origin',headers:{'X-SafeLedger-Client':'web'},signal:AbortSignal.timeout(90000)});
    answer.catch(()=>{});early.set(path,answer);
  }
  // An answer nobody used soon is old news.
  setTimeout(()=>early.clear(),95000);
}
/** The early answer for this address, once. A failed or refused one is dropped, so the caller asks again in the normal way. */
export async function takeEarly(path:string):Promise<Response|null>{
  const answer=early.get(path as Path);early.delete(path as Path);
  try{const r=await answer;return r?.ok?r:null;}catch{return null;}
}
