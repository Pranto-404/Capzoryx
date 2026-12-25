import {describe,expect,it,vi} from 'vitest';
vi.mock('../src/i18n',()=>({t:(s:string)=>s,T:(s:string)=>s}));
import {draftFromBill, linesMakeTotal, mostlyBangla} from '../src/billPhoto';

describe('reading a bill photo on the device',()=>{
  it('reads a paid receipt with "Total Paid", its date and number',()=>{
    const d=draftFromBill('Invoice PAID\nInvoice No. Invoice Date\nINV-001 24 Nov 2026\nPaid by Mahin\nDescription Amount\nBiriyani BDT 500.00\nTotal Paid BDT 500.00\nSample invoice','BDT')!;
    expect(d.amount_minor).toBe(50000);expect(d.kind).toBe('cash');expect(d.direction).toBe('outflow');
    expect(d.effective_on).toBe('2026-11-24');expect(d.memo).toContain('INV-001');
  });
  it('works when the photo text comes back as one line',()=>{
    expect(draftFromBill('Invoice PAID Invoice No. INV-001 24 Nov 2026 Biriyani BDT 500.00 Total Paid BDT 500.00','BDT')?.amount_minor).toBe(50000);
  });
  it('prefers grand total over subtotal and VAT, and keeps an unpaid bill as a bill',()=>{
    const d=draftFromBill('Subtotal 10,000\nVAT 500\nGrand Total Tk 10,500/-\nDue date 30/11/2026','BDT')!;
    expect(d.amount_minor).toBe(1050000);expect(d.kind).toBe('invoice');
  });
  it('reads Bangla digits and labels',()=>{expect(draftFromBill('মোট টাকা ১,২৫০','BDT')?.amount_minor).toBe(125000);});
  it('guesses nothing when two plain totals disagree or the currency is different',()=>{
    expect(draftFromBill('Total 500\nTotal 700','BDT')).toBeNull();
    expect(draftFromBill('Total USD 50','BDT')).toBeNull();
  });
  it('never takes the due date or an impossible date as the bill date, and fills in the printed due date',()=>{
    const d=draftFromBill('Bill date 20/11/2026\nDue date 30/11/2026\nTotal 1,200','BDT')!;
    expect(d.effective_on).toBe('2026-11-20');expect(d.kind==='invoice'&&d.due_on).toBe('2026-11-30');
    expect(draftFromBill('Date 31/02/2026 Total 1,200','BDT')!.warnings).toContain('No date was found on the bill, so today is used.');
  });
});

it('a bill mostly in Bangla is read again with the Bangla reader', () => {
  expect(mostlyBangla('বিল নং: ১২৫ চাল ৫০ কেজি So TE মোট: 8,400 টাকা')).toBe(true);
  expect(mostlyBangla('Dhaka Packaging Ltd. Grand Total: BDT 12,450.00')).toBe(false);
  expect(mostlyBangla('Invoice DP-2291 ঢাকা Grand Total 12,450')).toBe(false);
});
it('a total the lines do not add up to is not trusted', () => {
  const bill=(total:string)=>`Meghna Wholesale\nInvoice MW-20488 Date 23/12/2026\nRice 2 1,850 3,700\nOil 4 880 3,520\nSugar 20 128 2,560\nGrand total ${total}`;
  expect(linesMakeTotal(bill('9,780'),978000,'BDT')).toBe(true);
  expect(linesMakeTotal(bill('9,700'),970000,'BDT')).toBe(false);  // one digit misread
  expect(linesMakeTotal('চাল ২ ৩,২০০ ৬,৪০০\nতেল ৫ ১৯০ ৯৫০\nমোট ৭,৩৫০',735000,'BDT')).toBe(true);
});
it('a number split by the photo reader is joined, and half a number is never used', () => {
  expect(draftFromBill('মোট: ১২, ৮৫০ টাকা','BDT')?.amount_minor).toBe(1285000);
  expect(draftFromBill('মোট: ১, ৭৫, ০০০ টাকা','BDT')?.amount_minor).toBe(17500000);
  expect(draftFromBill('Grand Total: BDT 9 ,450.00','BDT')?.amount_minor).toBe(945000);
  expect(draftFromBill('মোট: ১২, টাকা','BDT')).toBeNull();
  expect(draftFromBill('Total: 500, 12 items','BDT')?.amount_minor).not.toBe(5001200);
});
