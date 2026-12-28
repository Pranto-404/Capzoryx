/* The sums behind the lender desk. Everything comes from the totals an owner chose to share; nothing here is a lending decision. */
import {formatCount,formatDate} from './format';
import {t,T} from './i18n';
export const ORGANISATION_KINDS:Record<string,string>={bank:T('Bank'),finance_company:T('Finance company'),microfinance:T('Microfinance institution'),foundation:T('SME foundation'),other:T('Other')};
export type Check={check:string;passed:boolean;rule:string};
export type Month={month:string;receipts_minor:number|null;expenses_minor:number|null;net_minor:number|null;partial:boolean};
export type Report={scopes:string[];access_expires_at:number;
  credit_profile?:{currency:string;as_of:string;band:string;checks_passed:number;checks:Check[];full_months:number;average_monthly_receipts_minor:number;
    average_monthly_expenses_minor:number;average_monthly_surplus_minor:number;suggested_max_instalment_minor:number|null;balance_minor:number;
    to_improve?:Improve[];forecast_30d:{minimum_balance_minor:number;first_shortfall_on:string|null};freshness?:{last_record_on:string|null;days_since_last_record:number|null}};
  monthly_cash_flow?:{currency:string;as_of:string;months:Month[]};
  obligations?:{currency:string;as_of:string;open_bills_count:number;open_bills_minor:number;overdue_bills_count:number;overdue_bills_minor:number;oldest_overdue_days:number;owner_claimed_receipts_30d_minor:number};
  verification?:{currency:string;as_of:string;audit_chain_verified:boolean;records_about:number;opening_on:string;freshness:{last_record_on:string|null;days_since_last_record:number|null}}};
export type Improve={check:string;need_months?:number;now_pct?:number|null;need_pct?:number;need_minor?:number;now_count?:number;need_count?:number;by?:string|null};
export const CREDIT_CHECKS:Record<string,string>={steady_receipts:T('Money coming in is steady, or the cash in hand covers the worst dry spell'),positive_surplus:T('An average month brings in more than it spends'),
  few_loss_months:T('At most one full month spent more than it took in, or the cash in hand covers the worst dry spell'),no_shortfall_30d:T('Cash stays above the owner’s reserve for the next 30 days'),bills_paid_on_time:T('Overdue supplier bills are small')};
/** Why a request may be turned down, in words the owner can act on. Nothing personal is on the list, because nothing personal is known. */
export const DECLINE_REASONS:Record<string,string>={thin_history:T('Not enough months of records yet'),uneven_income:T('Money coming in changes too much from month to month'),no_surplus:T('Nothing is left over in an average month'),
  loss_months:T('Too many months spent more than they took in'),cash_short:T('Cash may run short soon'),overdue_bills:T('Too many overdue supplier bills'),amount_too_big:T('The amount asked for is too big for this shop'),papers_missing:T('Papers are missing'),outside_programme:T('Our programme does not cover this kind of request')};
export function toImprove(x:Improve,money:(minor:number)=>string):string{
  switch(x.check){
    case 'history':return x.need_months===1?t('One more full month of records.'):t('{n} more full months of records.',{n:formatCount(x.need_months??0)});
    case 'steady_receipts':return x.now_pct==null?t('Steadier money coming in, or more cash kept for the quiet months.'):t('Steadier money coming in: it now moves by {now}% from month to month, and the check allows {need}%. Keeping enough cash for the quiet months also passes.',{now:formatCount(x.now_pct),need:formatCount(x.need_pct??0)});
    case 'positive_surplus':return t('{amount} more left over in an average month.',{amount:money(x.need_minor??0)});
    case 'few_loss_months':return t('Fewer months at a loss: there were {now}, and the check allows {need}.',{now:formatCount(x.now_count??0),need:formatCount(x.need_count??0)});
    case 'no_shortfall_30d':return x.by?t('{amount} more cash by {date}, so that the next 30 days stay above the reserve.',{amount:money(x.need_minor??0),date:formatDate(x.by)}):t('{amount} more cash, so that the next 30 days stay above the reserve.',{amount:money(x.need_minor??0)});
    case 'bills_paid_on_time':return x.need_minor===undefined?t('Fewer overdue supplier bills.'):t('Pay {amount} of the overdue supplier bills.',{amount:money(x.need_minor)});
    default:return x.check;
  }
}
/** What one loan leaves the lender, from figures the lender typed. Simple yearly rates on the balance still owed. */
export type LenderCosts={funds:number;cost_minor:number;loss:number};
export function loanResult(loan:Loan,{funds,cost_minor,loss}:LenderCosts){
  const each=instalment(loan),r=loan.rate/1200;let owed=loan.principal_minor,interest=0,balances=0;
  for(let m=0;m<loan.months&&owed>0;m++){const i=owed*r;interest+=i;balances+=owed;owed=Math.max(0,owed+i-each);}
  const funds_minor=balances*funds/1200,before=interest-funds_minor-cost_minor,loss_minor=loan.principal_minor*loss/100;
  return{interest_minor:Math.round(interest),funds_minor:Math.round(funds_minor),cost_minor,loss_minor:Math.round(loss_minor),left_minor:Math.round(before-loss_minor),break_even_loss:Math.max(0,before/loan.principal_minor*100)};
}
export type Loan={principal_minor:number;rate:number;months:number};
/** fits: inside the safe instalment, a good band and no warning. look: the surplus covers it, but with less room or with a warning:
 * cash that may run short within 30 days, books left alone for two weeks, or a history that fails its check. no: the surplus does not cover it.
 * early: fewer than three full months. unknown: the owner did not share the summary, or keeps books in another currency. */
export type Verdict='fits'|'look'|'no'|'early'|'unknown';
export const STALE_DAYS=14;

/** Equal monthly payments on a reducing balance, rounded up to a whole taka. */
export function instalment({principal_minor:p,rate,months}:Loan):number{
  const r=rate/1200,each=r?p*r/(-Math.expm1(-months*Math.log1p(r))):p/months;
  return Math.ceil(Math.round(each)/100)*100;
}
/** The largest loan, in whole thousands of taka, that a monthly payment can repay. */
export function largestLoan(each:number,rate:number,months:number):number{
  const r=rate/1200,p=r?each*(-Math.expm1(-months*Math.log1p(r)))/r:each*months;
  return Math.max(0,Math.floor(p/100000)*100000);
}
export function judge(report:Report,each:number):{verdict:Verdict;cover:number|null;covered:number;seen:number}{
  const c=report.credit_profile;
  if(!c||c.currency!=='BDT')return{verdict:'unknown',cover:null,covered:0,seen:0};
  const full=(report.monthly_cash_flow?.months??[]).filter(m=>!m.partial&&m.net_minor!==null),covered=full.filter(m=>m.net_minor!>=each).length;
  if(c.suggested_max_instalment_minor===null)return{verdict:'early',cover:null,covered,seen:full.length};
  const surplus=c.average_monthly_surplus_minor,cover=surplus>0?surplus/each:0;
  const warning=!!c.forecast_30d.first_shortfall_on||(lastRecordAge(report)??0)>STALE_DAYS||report.verification?.audit_chain_verified===false;
  return{verdict:cover<1?'no':each<=c.suggested_max_instalment_minor&&'AB'.includes(c.band)&&!warning?'fits':'look',cover,covered,seen:full.length};
}
export const lastRecordAge=(r:Report)=>(r.verification?.freshness??r.credit_profile?.freshness)?.days_since_last_record??null;

/* Six made-up shops for the sample desk. Sales and costs are in thousands of taka, oldest month first; the rest is worked out
   by the same rules as the live report (see api/app/services/credit.py). */
type Made={name:string;sales:number[];costs:number[];balance:number;lowest:number;open:[number,number];late:[number,number,number];quiet:number};
const MADE:Made[]=[
  {name:'Karim Grocery, Mirpur',sales:[412,398,431,420,455,441,468,460,472],costs:[351,342,366,357,381,372,390,386,395],balance:186,lowest:92,open:[4,88],late:[0,0,0],quiet:0},
  {name:'Shapla Pharmacy, Uttara',sales:[288,301,295,312,306,322,318,331],costs:[241,252,249,258,256,266,262,271],balance:134,lowest:71,open:[3,52],late:[1,9,4],quiet:1},
  {name:'Nila Boutique, Bogura',sales:[96,118,104,236,122,110,131],costs:[84,101,93,168,104,98,112],balance:48,lowest:12,open:[2,31],late:[1,14,11],quiet:2},
  {name:'Rupali Hardware, Gazipur',sales:[640,655,702,688,671,694,720,731,715,742],costs:[566,581,618,611,597,612,634,640,631,652],balance:265,lowest:-38,open:[6,212],late:[1,40,6],quiet:0},
  {name:'Bhai Bhai Restaurant, Sylhet',sales:[214,198,176,231,187,169],costs:[209,204,181,212,193,178],balance:21,lowest:-27,open:[5,74],late:[3,46,38],quiet:19},
  {name:'Tara Cosmetics, Khulna',sales:[84,92],costs:[66,70],balance:39,lowest:30,open:[1,8],late:[0,0,0],quiet:1},
];
const K=100000;
export function sampleShops(today=new Date()):{name:string;report:Report}[]{
  const iso=(d:Date)=>[d.getFullYear(),d.getMonth()+1,d.getDate()].map((n,i)=>String(n).padStart(i?2:4,'0')).join('-');
  const back=(days:number)=>iso(new Date(today.getFullYear(),today.getMonth(),today.getDate()-days)),as_of=iso(today),base={currency:'BDT',as_of};
  return MADE.map(s=>{
    const n=s.sales.length,mean=(a:number[])=>a.reduce((x,y)=>x+y,0)/a.length,ins=mean(s.sales),outs=mean(s.costs),surplus=Math.round((ins-outs)*K);
    const spread=Math.sqrt(mean(s.sales.map(v=>(v-ins)**2)))/ins,losses=s.sales.filter((v,i)=>v<s.costs[i]).length;
    let run=0,high=0,dry=0;s.sales.forEach((v,i)=>{run+=v-s.costs[i];high=Math.max(high,run);dry=Math.max(dry,high-run);});
    const weathers=n>=3&&surplus>0&&s.balance>=dry;
    const checks=([['steady_receipts',spread<=.35||weathers],['positive_surplus',surplus>0],['few_loss_months',losses<=1||weathers],['no_shortfall_30d',s.lowest>=0],['bills_paid_on_time',s.late[1]<=outs*.1]] as [string,boolean][])
      .map(([check,passed])=>({check,passed,rule:''}));
    const passed=checks.filter(c=>c.passed).length,band=n<3?'N':passed===5?'A':passed===4?'B':passed>=2?'C':'D',freshness={last_record_on:back(s.quiet),days_since_last_record:s.quiet};
    const start=new Date(today.getFullYear(),today.getMonth()-n,1);
    return{name:s.name,report:{scopes:['credit_profile','monthly_cash_flow','obligations','verification'],access_expires_at:Math.floor(today.getTime()/1000)+30*86400,
      credit_profile:{...base,band,checks_passed:passed,checks,full_months:n,average_monthly_receipts_minor:Math.round(ins*K),average_monthly_expenses_minor:Math.round(outs*K),average_monthly_surplus_minor:surplus,
        suggested_max_instalment_minor:band==='N'?null:Math.max(0,Math.trunc(surplus*.4)),balance_minor:s.balance*K,forecast_30d:{minimum_balance_minor:s.lowest*K,first_shortfall_on:s.lowest<0?back(-12):null},freshness,
        to_improve:[...(n<3?[{check:'history',need_months:3-n}]:[]),...checks.filter(c=>!c.passed).map(({check})=>({check,...(check==='steady_receipts'?{now_pct:Math.round(spread*100),need_pct:35}:check==='positive_surplus'?{need_minor:1-surplus}:check==='few_loss_months'?{now_count:losses,need_count:1}:check==='no_shortfall_30d'?{need_minor:-s.lowest*K,by:back(-12)}:{need_minor:Math.round((s.late[1]-outs*.1)*K)})}))]},
      monthly_cash_flow:{...base,months:s.sales.map((v,i)=>({month:iso(new Date(start.getFullYear(),start.getMonth()+i,1)).slice(0,7),receipts_minor:v*K,expenses_minor:s.costs[i]*K,net_minor:(v-s.costs[i])*K,partial:false}))},
      obligations:{...base,open_bills_count:s.open[0],open_bills_minor:s.open[1]*K,overdue_bills_count:s.late[0],overdue_bills_minor:s.late[1]*K,oldest_overdue_days:s.late[2],owner_claimed_receipts_30d_minor:Math.round(ins*.12)*K},
      verification:{...base,audit_chain_verified:true,records_about:n*60,opening_on:iso(start),freshness}}};
  });
}
