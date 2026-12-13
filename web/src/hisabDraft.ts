import {t} from './i18n';
import {ApiError} from './api';
import {looksLikeOpenBill} from './recordParser';
import type {Draft} from './types';

export type HisabDraftResult={draft:Draft;source?:'hisab_lm'|'api_backup'|'verified'};

export function hisabDraftMessage(source:HisabDraftResult['source']){
  if(source==='verified')return t('Draft prepared from the details in your message.');
  if(source==='api_backup')return t('Draft prepared with online backup. Check it before saving.');
  return t('Draft prepared. Check it before saving.');
}

/** Read one payment note online. Our own model goes first; the configured service is asked when it cannot read the note.
 * null when neither can. The caller has the owner's consent (smart assist), and nothing is saved here. */
export async function draftFromNote(request:<T>(path:string,body?:unknown)=>Promise<T>,text:string,{own,backup}:{own:boolean;backup:boolean}):Promise<Draft|null>{
  const ways:[string,object][]=[];
  if(own&&text.length>=3&&text.length<=400&&!looksLikeOpenBill(text))ways.push(['/assist/hisab',{text,consent:true,...(backup?{allow_api_fallback:true}:{})}]);
  ways.push(['/assist/extract',{text}]);
  for(const [path,body] of ways){
    try{const {draft}=await request<{draft:Draft}>(path,body);if(draft.ok)return draft;}
    catch(e){if(!(e instanceof ApiError)||e.status===401)throw e;}
  }
  return null;
}

export function hisabPrivacyNote(allowBackup:boolean){
  if(allowBackup)return t('This sends the sentence to our own model on private Hugging Face hosting. If needed, the approved online backup can read the same sentence.');
  return t('This sends the sentence to our own model on private Hugging Face hosting to draft one record. Check it before saving.');
}
