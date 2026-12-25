/* The sums behind the lender desk. Everything comes from the totals an owner chose to share; nothing here is a lending decision. */
import {T} from './i18n';
export const ORGANISATION_KINDS:Record<string,string>={bank:T('Bank'),finance_company:T('Finance company'),microfinance:T('Microfinance institution'),foundation:T('SME foundation'),other:T('Other')};
export type Check={check:string;passed:boolean;rule:string};
export type Month={month:string;receipts_minor:number|null;expenses_minor:number|null;net_minor:number|null;partial:boolean};
export type Report={scopes:string[];access_expires_at:number;
  credit_profile?:{currency:string;as_of:string;band:string;checks_passed:number;checks:Check[];full_months:number;average_monthly_receipts_minor:number;
    average_monthly_expenses_minor:number;average_monthly_surplus_minor:number;suggested_max_instalment_minor:number|null;balance_minor:number;
    forecast_30d:{minimum_balance_minor:number;first_shortfall_on:string|null};freshness?:{last_record_on:string|null;days_since_last_record:number|null}};
  monthly_cash_flow?:{currency:string;as_of:string;months:Month[]};
  obligations?:{currency:string;as_of:string;open_bills_count:number;open_bills_minor:number;overdue_bills_count:number;overdue_bills_minor:number;oldest_overdue_days:number;owner_claimed_receipts_30d_minor:number};
  verification?:{currency:string;as_of:string;audit_chain_verified:boolean;records_about:number;opening_on:string;freshness:{last_record_on:string|null;days_since_last_record:number|null}}};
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
    const checks=([['steady_receipts',spread<=.35],['positive_surplus',surplus>0],['few_loss_months',losses<=1],['no_shortfall_30d',s.lowest>=0],['bills_paid_on_time',s.late[1]<=outs*.1]] as [string,boolean][])
      .map(([check,passed])=>({check,passed,rule:''}));
    const passed=checks.filter(c=>c.passed).length,band=n<3?'N':passed===5?'A':passed===4?'B':passed>=2?'C':'D',freshness={last_record_on:back(s.quiet),days_since_last_record:s.quiet};
    const start=new Date(today.getFullYear(),today.getMonth()-n,1);
    return{name:s.name,report:{scopes:['credit_profile','monthly_cash_flow','obligations','verification'],access_expires_at:Math.floor(today.getTime()/1000)+30*86400,
      credit_profile:{...base,band,checks_passed:passed,checks,full_months:n,average_monthly_receipts_minor:Math.round(ins*K),average_monthly_expenses_minor:Math.round(outs*K),average_monthly_surplus_minor:surplus,
        suggested_max_instalment_minor:band==='N'?null:Math.max(0,Math.trunc(surplus*.4)),balance_minor:s.balance*K,forecast_30d:{minimum_balance_minor:s.lowest*K,first_shortfall_on:s.lowest<0?back(-12):null},freshness},
      monthly_cash_flow:{...base,months:s.sales.map((v,i)=>({month:iso(new Date(start.getFullYear(),start.getMonth()+i,1)).slice(0,7),receipts_minor:v*K,expenses_minor:s.costs[i]*K,net_minor:(v-s.costs[i])*K,partial:false}))},
      obligations:{...base,open_bills_count:s.open[0],open_bills_minor:s.open[1]*K,overdue_bills_count:s.late[0],overdue_bills_minor:s.late[1]*K,oldest_overdue_days:s.late[2],owner_claimed_receipts_30d_minor:Math.round(ins*.12)*K},
      verification:{...base,audit_chain_verified:true,records_about:n*60,opening_on:iso(start),freshness}}};
  });
}
