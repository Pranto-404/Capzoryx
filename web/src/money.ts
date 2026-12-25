import {t} from './i18n';
import {currencies} from './currencies';
import {plainAmount} from './digits';
// Display only. All balances, costs and projections come from backend integer calculations.
export const currencyDigits = (currency:string) => currencies.find(c=>c.code===currency)?.digits ?? 2;
export const money = (minor:number,currency='BDT') => new Intl.NumberFormat(undefined,{style:'currency',currency,currencyDisplay:'code',minimumFractionDigits:currencyDigits(currency),maximumFractionDigits:currencyDigits(currency)}).format(minor / 10**currencyDigits(currency));
export function parseMinor(typed:string,currency='BDT'):number {
  const text=plainAmount(typed);
  const digits=currencyDigits(currency);
  if(!new RegExp('^\\d{1,13}'+(digits?'(\\.\\d{1,'+digits+'})?':'')+'$').test(text))throw new Error(digits?t('Write the amount in {currency} using digits only, with at most {n} decimals. For example 1500.',{currency,n:digits}):t('Write the amount in {currency} using digits only, without decimals. For example 1500.',{currency}));
  const [whole,fraction='']=text.split('.');
  const result=BigInt(whole)*10n**BigInt(digits)+BigInt(fraction.padEnd(digits,'0')||'0');
  if(result>1000000000000n)throw new Error(t('Amount exceeds the supported limit.'));
  return Number(result);
}
/** The same reading while someone is still typing: 0 until it is an amount. */
export function typedMinor(text:string,currency:string):number {try{return parseMinor(text,currency);}catch{return 0;}}
