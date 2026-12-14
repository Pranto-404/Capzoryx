import {describe,expect,it} from 'vitest';
import {instalment,judge,largestLoan,sampleShops,type Report} from '../src/lenderDesk';

const shop=(band:string,surplus:number,ceiling:number|null):Report=>({scopes:[],access_expires_at:0,credit_profile:{currency:'BDT',as_of:'2026-12-14',band,checks_passed:5,checks:[],full_months:6,
  average_monthly_receipts_minor:0,average_monthly_expenses_minor:0,average_monthly_surplus_minor:surplus,suggested_max_instalment_minor:ceiling,balance_minor:0,forecast_30d:{minimum_balance_minor:0,first_shortfall_on:null}}});
describe('lender desk',()=>{
  it('works out an equal monthly payment and its reverse',()=>{
    expect(instalment({principal_minor:20_000_000,rate:12,months:12})).toBe(1_777_000); // Tk 200,000 at 12% over a year: Tk 17,769.76 a month
    expect(instalment({principal_minor:12_000_000,rate:0,months:12})).toBe(1_000_000);
    const each=1_777_000,most=largestLoan(each,12,12);
    expect(most).toBe(20_000_000);expect(instalment({principal_minor:most,rate:12,months:12})).toBeLessThanOrEqual(each);
    expect(largestLoan(0,12,12)).toBe(0);
    // A positive rate too small for 1 + r to differ from 1 must not produce an infinite payment.
    expect(instalment({principal_minor:12_000_000,rate:1e-14,months:12})).toBe(1_000_000);
    expect(largestLoan(1_000_100,1e-14,12)).toBe(12_000_000);
  });
  it('sorts shops by what their surplus can carry',()=>{
    expect(judge(shop('A',5_000_000,2_000_000),2_000_000).verdict).toBe('fits');
    expect(judge(shop('A',5_000_000,2_000_000),2_000_100).verdict).toBe('look');
    const short=shop('A',5_000_000,2_000_000);short.credit_profile!.forecast_30d.first_shortfall_on='2026-12-26';
    expect(judge(short,100).verdict).toBe('look');
    const quiet=shop('A',5_000_000,2_000_000);quiet.credit_profile!.freshness={last_record_on:null,days_since_last_record:15};
    expect(judge(quiet,100).verdict).toBe('look');
    expect(judge(shop('C',5_000_000,2_000_000),1_000_000).verdict).toBe('look');
    expect(judge(shop('B',5_000_000,2_000_000),5_000_100).verdict).toBe('no');
    expect(judge(shop('D',-1,0),100)).toMatchObject({verdict:'no',cover:0});
    expect(judge(shop('N',5_000_000,null),100).verdict).toBe('early');
    expect(judge({scopes:[],access_expires_at:0},100).verdict).toBe('unknown');
    const dollars=shop('A',5_000_000,2_000_000);dollars.credit_profile!.currency='USD';
    expect(judge(dollars,100).verdict).toBe('unknown');
  });
  it('gives the sample desk one shop of every kind',()=>{
    const each=instalment({principal_minor:20_000_000,rate:14,months:12}),kinds=sampleShops(new Date(2026,11,14)).map(s=>s.report.credit_profile!.band+' '+judge(s.report,each).verdict);
    expect(kinds).toEqual(['A fits','A fits','B look','B look','D no','N early']);
  });
});
