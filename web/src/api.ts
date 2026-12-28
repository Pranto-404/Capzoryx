import {recall,remember} from './offlineCache';
import {takeEarly} from './warm';
import {t,T} from './i18n';
import {apiFetch,installedApp} from './apiBase';
import {currencies} from './currencies';
import {anySignal} from './signals';
const messages:Record<string,string> = {
  HISAB_NOT_AVAILABLE:T('The online reader is not available right now. Enter the record in the form.'),
  HISAB_BUSY:T('The online reader is busy. Try again shortly or enter the record in the form.'),
  HISAB_BDT_ONLY:T('The online reader prepares records only in BDT workspaces.'),
  HISAB_ONE_CASH_RECORD:T('Describe one completed payment or receipt with an exact amount. For example, I paid Rahman 500.'),
  HISAB_REVIEW_NEEDED:T('The amount or the direction was not clear. Change the sentence or enter the record in the form.'),
  WORKSPACE_CURRENCY_LOCKED:T('This workspace already has records. Create another workspace for a different currency.'),
  IMPORT_CURRENCY_MISMATCH:T('The import currency must match your workspace. Change the empty workspace currency first.'),
  AI_PROVIDER_REJECTED:T('The AI provider rejected the request. Check its model and credentials, or use the private helper.'),
  DUPLICATE_INVOICE_BLOCKED:T('This invoice may be a duplicate. Review its evidence before continuing.'),
  INVOICE_ALREADY_PAID:T('This invoice has already been recorded as paid.'),
  INSUFFICIENT_AVAILABLE_CASH:T('There is not enough available cash after the required reserve.'),
  PROPOSAL_EXPIRED:T('This proposal expired. Review the invoice and prepare a new proposal.'),
  AI_QUOTA_EXHAUSTED:T('The free AI quota is temporarily exhausted. Cash flow and payment recording still work.'),
  AI_NOT_CONFIGURED:T('The assistant is not available yet. You can still explore the other tools.'),
  AI_TIMEOUT_OR_NETWORK_FAILURE:T('The assistant took too long to respond. Please try again later.'),
  REQUEST_BUDGET_EXCEEDED:T('Too many requests. Please wait a minute before trying again.'),
  DATABASE_UNAVAILABLE:T('The workspace is temporarily unavailable. Please refresh in a moment.'),
  HUMAN_APPROVER_REQUIRED:T('A separate approver account must review this proposal.'),
  QUOTE_CURRENCY_MISMATCH:T('Quotes must use the workspace record currency.'),
  QUOTE_DATE_AFTER_SNAPSHOT:T('The quote date cannot be later than your records snapshot date.'),
  QUOTE_TERMS_INVALID:T('These quote terms cannot be repaid as entered. Check the rate, term and installments.'),
  OWNER_OR_APPROVER_REQUIRED:T('Only the owner or approver can run financing analysis.'),
  SNAPSHOT_DATE_CHANGED_REFRESH_REQUIRED:T('Your records changed just now. The latest ones are loaded: please press the button again.'),
};
export class ApiError extends Error {
  constructor(public code: string, public status: number, message = (messages[code] ? t(messages[code]) : '') || (friendly[code] ? t(friendly[code]) : '') || code.replaceAll('_', ' ').toLowerCase().replace(/^./, c => c.toUpperCase()) + '.', public providerStatus?:number) { super(message); }
}
const NOT_A_SESSION_PROBLEM = new Set(['CURRENT_PASSWORD_INCORRECT', 'SECOND_FACTOR_REQUIRED', 'INVALID_CODE', 'CHALLENGE_EXPIRED',
  'INVALID_RESET_CODE', 'INVALID_USERNAME_OR_PASSWORD', 'INVALID_RECOVERY_DETAILS']);
export function client(token: string, signal: AbortSignal, onUnauthorized: () => void) {
  return async function request<T>(path: string, body?: unknown): Promise<T> {
    let response: Response;
    try {
      response = (body === undefined && await takeEarly(path)) || await apiFetch(`/api${path}`, { method: body === undefined ? 'GET' : 'POST', credentials:'same-origin', headers: { ...(token?{Authorization: `Bearer ${token}`} : {}), 'X-SafeLedger-Client':'web', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) }, body: body === undefined ? undefined : JSON.stringify(body), signal: anySignal([signal, AbortSignal.timeout(90000)]), cache: 'no-store' });
    } catch (error) {
      if (signal.aborted) throw error;
      const saved = installedApp && body === undefined ? recall<T>(path) : null;  // Installed app offline: the last data this screen loaded
      if (saved) { window.dispatchEvent(new CustomEvent('capzoryx:offline-data', {detail: saved.at})); return saved.data; }
      throw new ApiError('CONNECTION_FAILED', 0, t('Could not reach the server. Check the connection and retry. A timed-out action may have completed; refresh before retrying.'));
    }
    const data = await response.json().catch(() => null);
    // An old session must not sign out a newly mounted workspace after cancellation.
    signal.throwIfAborted();
    if (!response.ok) {
      // A wrong password or code also answers 401. Only a session problem signs the person out.
      if (response.status === 401 && !NOT_A_SESSION_PROBLEM.has(data?.error?.code)) onUnauthorized();
      const fields = data?.error?.fields as {field: string; message: string}[] | undefined;
      throw new ApiError(data?.error?.code || 'SERVER_ERROR', response.status, fields ? fields.map(x => `${String(x.field).split('.').pop()?.replaceAll('_', ' ')}: ${x.message}`).join('; ') : undefined,typeof data?.provider_http_status==='number'?data.provider_http_status:undefined);
    }
    if (!data || data.simulation_only !== true) throw new ApiError('INVALID_SERVER_RESPONSE', 502);
    if (body === undefined) { remember(path, data); if (installedApp) window.dispatchEvent(new Event('capzoryx:live-data')); }
    return data as T;
  };
}
export {currencyDigits,money,parseMinor} from './money';
import {currencyDigits} from './money';

const friendly: Record<string,string> = {
  DATE_IN_FUTURE:T('Choose today or an earlier date.'),
  CLEARED_DATE_IN_FUTURE:T('Money that has already moved cannot have a future date.'),
  DATE_BEFORE_OPENING:T('That date is before your books begin. Choose a later date.'),
  INVALID_INVOICE_DATES:T('Check the bill dates. The bill date cannot be in the future, and the due date cannot be before it.'),
  INVOICE_FIELDS_REQUIRED:T('A bill needs a supplier, a bill number and a due date.'),
  WORKSPACE_LIMIT_REACHED:T('You already have the most workspaces one account can hold.'),
  WORKSPACE_NOT_EMPTY:T('This workspace already has records, so this can no longer be changed.'),
  PAYMENT_LIMIT_EXCEEDED:T('This bill is above your payment limit. You can change the limit in Settings.'),
  PAYEE_NOT_ALLOWLISTED:T('This supplier is not on your trusted list yet.'),
  INDEPENDENT_HUMAN_EXECUTOR_REQUIRED:T('The approver must record this payment, not the person who prepared it.'),
  BILL_ON_HOLD:T('You put this bill on hold in Money watch. Open Money watch and say it is fine before paying.'),
  FINDING_NOT_FOUND:T('That entry is no longer on the list. Refresh the page.'),
  RATES_OUT_OF_ORDER:T('For the risky part, the bad rate must be the lowest and the good rate the highest.'),
  PAY_DAY_WITHIN_30_DAYS:T('Choose a day in the next 30 days.'),
  ROUTE_NAMES_MUST_DIFFER:T('Give each quote its own name.'),
  ROUTE_NOT_FOUND:T('That quote changed. Compare again.'),
  PERSON_MUST_CHECK_FIRST:T('A person must check this payee first. Tick the box when that is done.'),
  ABROAD_LIMIT_REACHED:T('You have kept the most payments abroad a workspace can hold.'),
  ABROAD_PAYMENT_NOT_FOUND:T('That payment is no longer here. Refresh the page.'),
  ABROAD_PAYMENT_ALREADY_CLOSED:T('You already wrote what happened to this payment.'),
  ABROAD_PAYMENT_UNREADABLE:T('This saved payment cannot be opened any more.'),
  A_PERSON_MUST_DECIDE:T('Tick the box to say that a person decided.'),
  DECLINE_REASON_REQUIRED:T('Choose at least one reason. The owner will see it.'),
  CANNOT_ASK_AGAIN:T('You can ask for one more look after a no, and only once.'),
  EMPLOYEE_LIMIT_REACHED:T('You have reached the most staff a workspace can hold.'),
  EMPLOYEE_NOT_FOUND:T('That staff member no longer exists. Refresh the page.'),
  NO_EMPLOYEES_SELECTED:T('Choose at least one staff member.'),
  LENDER_GRANT_LIMIT_REACHED:T('You have the most lender keys you can keep open. Stop one first.'),
  ALREADY_IN_AN_ORGANISATION:T('This account already belongs to an organisation. Leave it first.'),
  ORGANISATION_ADMIN_REQUIRED:T('Only the organisation’s admin can do this.'),
  ORGANISATION_NEEDS_TWO_STEP:T('Your organisation asks everyone to use two-step sign-in. Turn it on first.'),
  TURN_ON_YOUR_OWN_TWO_STEP_FIRST:T('Turn on two-step sign-in in your own account first.'),
  ORGANISATION_MEMBER_LIMIT_REACHED:T('This team is full.'),
  ORGANISATION_SHOP_LIMIT_REACHED:T('This organisation cannot take more shops right now. Tell them to contact Capzoryx.'),
  ORGANISATION_NOT_FOUND:T('No organisation uses this code. Ask them for a new link.'),
  ALREADY_SHARED_WITH_ORGANISATION:T('This organisation can already see your summary. Stop that access first if you want to change it.'),
  SHOP_NOT_SHARED:T('The owner no longer shares this shop.'),
  REAUTHENTICATION_REQUIRED:T('Enter your password or your sign-in code to continue.'),
  COLLECTION_TASK_ALREADY_OPEN:T('You already have a collection task for this customer.'),
  DATA_CHANGED_REFRESH_REQUIRED:T('Your records changed just now. The latest ones are loaded: please press the button again.'),
  SOURCE_CHANGED:T('Your records changed just now. The latest ones are loaded: please press the button again.'),
  SAME_QUOTE_TWICE:T('The same loan offer is there twice. Remove one on the Loans page.'),
  PAYMENT_NOT_FOUND:T('This payment is no longer in your books. Open the page again.'),
  NEW_DATE_MUST_BE_LATER:T('The new date must be later than the planned one, and within a year.'),
  PLANNED_DATE_OUT_OF_RANGE:T('Choose a day from today up to a year ahead.'),
  OPTION_NOT_FOUND:T('Your records changed. Ask for a new plan.'),
  JOURNAL_NO_CASH_LINES:T('No line in this journal moves cash or bank money. Name that account Cash, Bank, or Cash and bank.'),
  FORECAST_CHANGED_REQUEST_NEW_PLAN:T('Your records changed. Ask for a new plan.'),
  CORRECTION_UNCHANGED:T('Nothing has changed yet. Edit the entry first.'),
  DECISION_ALREADY_FINAL:T('This was already decided. Refresh the page.'),
  VERIFIED_EMAIL_REQUIRED:T('Confirm your email address in Settings first.'),
  WALLET_REQUIRES_BDT:T('Payment SMS works only in a taka (BDT) workspace.'),
  INVITE_EXPIRED_OR_USED:T('This invitation was already used or has expired. Ask for a new one.'),
  INVALID_VOICE_AUDIO:T('The recording could not be read. Please record it again.'),
  VOICE_CONSENT_REQUIRED:T('Allow voice notes first, then record again.'),
  STATEMENT_REVIEW_EXPIRED:T('This review has expired. Upload the statement again.'),
  PRODUCT_EXISTS:T('You already added this product. Edit it in the list instead.'),
  PRODUCT_NOT_FOUND:T('That product no longer exists. Refresh the page.'),
  PRODUCT_LIMIT_REACHED:T('You have reached the product limit for this workspace.'),
  IDENTITY_REQUIRED_FIRST:T('Fill in the first step (business name, what you sell and where) first.'),
  RESEARCH_RECENT:T('Your market was researched a moment ago. New research runs automatically when your business details change.'),
  RESEARCH_CONSENT_REQUIRED:T('Online research is turned off. Turn it on in Business setup.'),
  PROFILE_REQUIRED:T('Set up your business first.'),
  SECOND_PERSON_APPROVAL_REQUIRED:T('This workspace has an approver, so they must approve this payment.'),
  SOLO_APPROVAL_CONFIRMATION_REQUIRED:T('Tick the box to confirm you checked the supplier and the amount.'),
  NOTE_LIMIT:T('You have shared the most business notes a workspace can hold. Delete old ones to add more.'),
  NOTE_NOT_FOUND:T('That business note was already deleted. Refresh the page.'),
  INDICATOR_NOT_WATCHED:T('That price is not followed for this business.'),
  NAME_COLUMN_REQUIRED:T('The file needs a column called Product (or Name).'),
  EMPTY_FILE:T('The file is empty.'),
  INVALID_USERNAME_OR_PASSWORD: 'Check your username and password. Usernames are not case sensitive.',
  USERNAME_UNAVAILABLE: 'That username is already in use. Try another one.',
  REQUEST_BUDGET_EXCEEDED: 'A few too many requests. Please wait a minute and try again.',
  INVITATION_INVALID_OR_EXPIRED: 'This invitation has expired or was already used. Ask the workspace owner for a new one.',
  INVALID_RECOVERY_DETAILS:'The username and recovery code do not match. Check your saved code.',
  ALREADY_A_WORKSPACE_MEMBER: 'You already belong to that workspace. Select it from the workspace list.',
  CURRENT_PASSWORD_INCORRECT: 'Your current password is not correct.',
  PASSWORD_TOO_WEAK: 'That password is too easy to guess. Choose a longer, less predictable one that is not your username.',
  PASSWORD_UNCHANGED: 'Choose a new password that is different from the current one.',
  INVALID_CODE: 'That code is not correct or has expired. Check it and try again.',
  INVALID_RESET_CODE: 'That code is not correct or has expired. Request a new one.',
  CHALLENGE_EXPIRED: 'This sign-in step expired. Enter your password again.',
  SECOND_FACTOR_REQUIRED: 'This account uses two-factor sign-in. Also enter a code from your authenticator app.',
  EMAIL_NOT_CONFIGURED: 'Email codes are not switched on for this site yet. Use your recovery key instead.',
  INVALID_EMAIL: 'Enter a valid email address.',
  EMAIL_ALREADY_USED: 'That email address already belongs to another account.',
  EMAIL_NOT_SET: 'Add an email address first.',
  TWO_FACTOR_ALREADY_ON: 'Two-factor sign-in is already on.',
  TWO_FACTOR_SETUP_REQUIRED: 'Start the two-factor setup again.',
  TOO_MANY_OPEN_INVITATIONS: 'You have too many open invitations. Cancel some first.',
  OWNER_CANNOT_BE_CHANGED: 'The owner of a workspace cannot be changed.',
  OWNER_CANNOT_LEAVE: 'Owners cannot leave their own workspace. Clear it instead.',
  MEMBER_NOT_FOUND: 'That person is no longer in this workspace.',
  WORKSPACE_CLEARED: 'This workspace was cleared. Choose another one.',
  RECORDKEEPER_REQUIRED: 'The owner and bookkeepers can add records.',
  WORKSPACE_OWNER_REQUIRED: 'Only the owner of a workspace can do this.',
  RESTORE_WINDOW_ENDED: 'This data was cleared more than 30 days ago and can no longer be restored.',
  SMART_ASSIST_OFF: 'Smart assist is turned off. Turn it on in Settings to use this.',
  WORKSPACE_OWNER_SMART_ASSIST_OFF: 'The owner of this workspace has turned smart assist off for their records.',
  AI_NOT_CONFIGURED: 'Smart assist is not available right now.',
  FX_UNAVAILABLE: 'Live exchange rates are not reachable right now. Try again shortly, or enter a rate yourself.',
  FX_PAIR_UNAVAILABLE: 'No live rate is available for that currency pair.',
  IMAGE_FORMAT_UNSUPPORTED: 'Use a JPG, PNG or WebP photo under about 1 MB.',
  PHOTO_FORMAT_UNSUPPORTED: 'Use a JPG, PNG or WebP picture.',
  SERVER_BUSY: 'The server is busy. Please try again in a moment.',
  TOO_MANY_FAILED_ATTEMPTS: 'Too many unsuccessful attempts. For your protection, wait 15 minutes and try again.',
  PLEASE_TRY_AGAIN: 'The server is busy securing another sign-in. Please try again in a few seconds.',
  ACCOUNT_CAPACITY_REACHED: 'New sign-ups are temporarily full. Please try again later.',
  UNTRUSTED_BROWSER_ORIGIN: 'This request came from an unrecognised site. Open Capzoryx Copilot from its official address.',
};
/** Sign-in and account errors carry their code so screens can translate them and show how long to wait. */
export class AuthError extends Error {
  constructor(message:string,public code:string,public status:number,public retryAfter=0){super(message);}
}
export async function accountRequest<T>(path:string, body?:unknown, signal?:AbortSignal):Promise<T> {
  let r:Response;
  try{
    r = (body===undefined&&await takeEarly(path))||await apiFetch('/api'+path,{method:body===undefined?'GET':'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-SafeLedger-Client':'web'},body:body===undefined?undefined:JSON.stringify(body),signal:signal?anySignal([signal,AbortSignal.timeout(90000)]):AbortSignal.timeout(90000)});
  }catch(error){
    if(signal?.aborted)throw error;
    throw new AuthError(t('Could not reach the server. Check your connection and try again.'),'CONNECTION_FAILED',0);
  }
  const data=await r.json().catch(()=>null);
  if(!r.ok){
    const code=typeof data?.error?.code==='string'?data.error.code:'';
    // A bare 502/503/504 with no JSON error is the free server still waking behind the proxy, not a wrong password.
    if(!code&&[502,503,504].includes(r.status))throw new AuthError(t('The server is waking up. Please try again in a moment.'),'SERVER_WAKING',r.status);
    const retryAfter=typeof data?.error?.retry_after==='number'?data.error.retry_after:0;
    throw new AuthError(friendly[code] || (r.status===422&&data?.error?.fields?.some((f:{field?:string})=>/email/.test(f.field||''))?'Enter a valid email address.':null) || (r.status===422?(data?.error?.fields?.some((f:{message?:string})=>/less common/i.test(f.message||''))?'That password is too easy to guess. Choose a longer, less predictable one that is not your username.':'Check your username and use a password of at least 8 characters.'):code.replaceAll('_',' ') || 'The server is unavailable. Please try again.'),code,r.status,retryAfter);
  }
  if(data?.simulation_only!==true)throw new AuthError(t('Unexpected server response. Please try again.'),'INVALID_SERVER_RESPONSE',r.status);
  return data as T;
}

/** Live exchange rate for the currency view. Display only; the server fetches and caches it. */
export async function fxRate(from:string,to:string,signal?:AbortSignal){
  const r=await apiFetch(`/api/fx/rate?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`,{credentials:'same-origin',headers:{'X-SafeLedger-Client':'web'},signal:signal?anySignal([signal,AbortSignal.timeout(20000)]):AbortSignal.timeout(20000),cache:'no-store'});
  const data=await r.json().catch(()=>null);
  if(!r.ok)throw new Error(friendly[data?.error?.code]||'Live exchange rates are not reachable right now.');
  if(data?.simulation_only!==true||typeof data.rate!=='string')throw new Error('Unexpected exchange-rate response.');
  return data as import('./types').FxRate;
}
