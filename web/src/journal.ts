/** The books as a double-entry journal in CSV, for an accountant or for accounting software. Every entry balances. */
export type JournalBooks={opening_on:string;opening_balance_minor:number;currency:string;
  invoices:{invoice_id:string;vendor_id:string;invoice_number:string;issued_on:string;amount_minor:number;source_record_id:string}[];
  events:{source_record_id:string;direction:string;status:string;effective_on:string;amount_minor:number;invoice_id?:string|null}[]};
export type JournalLine={date:string;entry:string;account:string;description:string;debit_minor:number;credit_minor:number};
export const HEADER=['Date','Entry','Account','Description','Debit','Credit','Currency'];

export function journal(ds:JournalBooks,notes:Record<string,string>={}):JournalLine[]{
  const lines:JournalLine[]=[],bills=new Map(ds.invoices.map(i=>[i.invoice_id,i]));
  const post=(date:string,entry:string,debit:string,credit:string,description:string,minor:number)=>{if(minor)lines.push({date,entry,account:debit,description,debit_minor:minor,credit_minor:0},{date,entry,account:credit,description,debit_minor:0,credit_minor:minor});};
  post(ds.opening_on,'opening','Cash and bank','Owner’s equity','Opening balance',ds.opening_balance_minor);
  for(const i of ds.invoices)post(i.issued_on,i.source_record_id,'Purchases and expenses','Accounts payable',`Bill ${i.invoice_number}, ${i.vendor_id}`,i.amount_minor);
  for(const e of ds.events){
    if(e.status!=='cleared')continue;  // planned money has not moved
    const bill=e.invoice_id?bills.get(e.invoice_id):undefined,note=notes[e.source_record_id]||(bill?`Paid bill ${bill.invoice_number}, ${bill.vendor_id}`:e.direction==='inflow'?'Money in':'Money out');
    if(e.direction==='inflow')post(e.effective_on,e.source_record_id,'Cash and bank','Sales and receipts',note,e.amount_minor);
    else post(e.effective_on,e.source_record_id,bill?'Accounts payable':'Purchases and expenses','Cash and bank',note,e.amount_minor);
  }
  return lines.sort((a,b)=>a.date<b.date?-1:a.date>b.date?1:0);
}
/** Whole units and decimals from an integer, so no floating point touches an amount. */
export const plain=(minor:number,digits:number)=>{const s=String(minor).padStart(digits+1,'0');return digits?s.slice(0,-digits)+'.'+s.slice(-digits):s;};
// A text that starts like a formula would run when a spreadsheet opens it, so it is turned into plain text.
const cell=(v:string)=>{const safe=/^[=+\-@\t\r]/.test(v)?"'"+v:v;return /[",\r\n]/.test(safe)?'"'+safe.replaceAll('"','""')+'"':safe;};
export const journalCsv=(lines:JournalLine[],currency:string,digits:number)=>'\ufeff'+[HEADER.join(','),...lines.map(l=>[l.date,cell(l.entry),l.account,cell(l.description),l.debit_minor?plain(l.debit_minor,digits):'',l.credit_minor?plain(l.credit_minor,digits):'',currency].join(','))].join('\r\n')+'\r\n';
