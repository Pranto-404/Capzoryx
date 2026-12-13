/** The last data each screen loaded, so opening or refreshing shows the books at once while the live ones are asked for.
 * The installed app keeps it in its private storage and can open without a connection. On the website it belongs to the
 * open tab only (sessionStorage): closing the tab removes it. It is kept per signed-in user and workspace, and signing
 * out or an ended session removes it everywhere. */
import {installedApp} from './apiBase';
import type {Session} from './types';

const PREFIX='capzoryx-cache:';
const SESSION='capzoryx-app-session';
const MAX_ENTRY=600_000;
let scope='';
// Until the server has named the session, an answer may belong to another account that signed in from another tab.
let confirmed=false;
const held=new Map<string,unknown>();

function box():Storage|null{try{return installedApp?localStorage:sessionStorage;}catch{return null;}}

export function cacheScope(session:Pick<Session,'business_id'|'user_id'>|null,fromServer=true){
  const next=session?`${session.user_id}:${session.business_id}`:'';
  const waiting=next===scope?[...held]:[];held.clear();
  scope=next;confirmed=fromServer;
  if(confirmed)for(const [path,data] of waiting)remember(path,data);
}

export function remember(path:string,data:unknown){
  if(!scope)return;
  if(!confirmed){held.set(path,data);return;}
  try{
    const text=JSON.stringify({at:Date.now(),data});
    if(text.length<=MAX_ENTRY)box()?.setItem(PREFIX+scope+':'+path,text);
  }catch{/* storage full: the live data still works */}
}

export function recall<T>(path:string):{at:number;data:T}|null{
  if(!scope)return null;
  try{return JSON.parse(box()?.getItem(PREFIX+scope+':'+path)||'null');}catch{return null;}
}

/** The account the app last opened (no password or token), so it can open offline. */
export function savedSession():Session|null{
  try{const s=JSON.parse(box()?.getItem(SESSION)||'null') as Session|null;return s&&s.user_id&&s.business_id?s:null;}catch{return null;}
}
export function keepSession(session:Session){
  const {recovery_code:_drop,...safe}=session as Session&{recovery_code?:string};void _drop;
  try{box()?.setItem(SESSION,JSON.stringify(safe));}catch{/* optional */}
}
export function forgetAll(){
  for(const name of ['localStorage','sessionStorage'] as const)
    try{const all=window[name];for(const key of Object.keys(all))if(key===SESSION||key.startsWith(PREFIX))all.removeItem(key);}catch{/* optional */}
  held.clear();scope='';
}
