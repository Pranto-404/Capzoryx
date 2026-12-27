import {describe,expect,it} from 'vitest';
import {journal,journalCsv,plain} from '../src/journal';
import {instalment,loanResult,toImprove} from '../src/lenderDesk';
import {parseBps} from '../src/SavingsPlan';

const books={opening_on:'2026-01-01',opening_balance_minor:500_000,currency:'BDT',
  invoices:[{invoice_id:'b1',vendor_id:'rahman',invoice_number:'7',issued_on:'2026-01-03',amount_minor:120_050,source_record_id:'r1'}],
  events:[{source_record_id:'e1',direction:'inflow',status:'cleared',effective_on:'2026-01-02',amount_minor:90_000},
    {source_record_id:'e2',direction:'outflow',status:'cleared',effective_on:'2026-01-05',amount_minor:120_050,invoice_id:'b1'},
    {source_record_id:'e3',direction:'outflow',status:'cleared',effective_on:'2026-01-04',amount_minor:7},
    {source_record_id:'e4',direction:'inflow',status:'scheduled',effective_on:'2026-02-04',amount_minor:1_000_000}]};

describe('journal for an accountant',()=>{
  const lines=journal(books,{e3:'=HYPERLINK("http://bad")'});
  it('balances every entry and ends at the balance in the books',()=>{
    for(const id of new Set(lines.map(l=>l.entry))){const own=lines.filter(l=>l.entry===id);expect(own.reduce((s,l)=>s+l.debit_minor-l.credit_minor,0)).toBe(0);}
    const of=(name:string)=>lines.filter(l=>l.account===name).reduce((s,l)=>s+l.debit_minor-l.credit_minor,0);
    expect(of('Cash and bank')).toBe(500_000+90_000-120_050-7);
    expect(of('Accounts payable')).toBe(0);
    expect(of('Purchases and expenses')).toBe(120_057);
    expect(lines.some(l=>l.entry==='e4')).toBe(false);
  });
  it('writes exact amounts and never a live formula',()=>{
    expect([plain(7,2),plain(120_050,2),plain(5,0)]).toEqual(['0.07','1200.50','5']);
    const csv=journalCsv(lines,'BDT',2);
    expect(csv).toContain(`"'=HYPERLINK(""http://bad"")"`);
    expect(csv.split('\r\n')[1]).toBe('2026-01-01,opening,Cash and bank,Opening balance,5000.00,,BDT');
  });
});
describe('what a loan leaves the lender',()=>{
  const loan={principal_minor:20_000_000,rate:14,months:12};
  it('adds up and finds the loss it can bear',()=>{
    const r=loanResult(loan,{funds:8,cost_minor:150_000,loss:2});
    expect(r.interest_minor).toBeGreaterThan(1_540_000);expect(r.interest_minor).toBeLessThan(1_550_000);
    expect(Math.abs(r.interest_minor-r.funds_minor-r.cost_minor-r.loss_minor-r.left_minor)).toBeLessThanOrEqual(2);
    expect(Math.abs(loanResult(loan,{funds:8,cost_minor:150_000,loss:r.break_even_loss}).left_minor)).toBeLessThanOrEqual(2);
    expect(loanResult(loan,{funds:14,cost_minor:0,loss:0}).left_minor).toBe(0);
    expect(instalment(loan)*12).toBeGreaterThan(loan.principal_minor);
  });
});
describe('small readers',()=>{
  it('reads a yearly rate in both scripts',()=>{expect(['8','8.5','-16.75','৯.৩৫','12%'].map(parseBps)).toEqual([800,850,-1675,935,1200]);expect(()=>parseBps('abc')).toThrow();expect(()=>parseBps('1,5')).toThrow();});
  it('says what would change a lender’s answer',()=>{expect(toImprove({check:'positive_surplus',need_minor:5},n=>'BDT '+n)).toContain('BDT 5');expect(toImprove({check:'bills_paid_on_time'},String)).toBe('Fewer overdue supplier bills.');});
});
