import {T} from './i18n';
import type {Session} from './types';

/** Every page of the workspace, in menu order: the six things people came for, then everything else under More. */
export const PAGES=[
  {id:'Overview',label:T('Today'),sub:T('Your cash this morning')},
  {id:'Data',label:T('Add records'),sub:T('Speak, snap, type or forward an SMS')},
  {id:'Assistant',label:T('Ask your books'),sub:T('Ask in Bangla, Banglish or English')},
  {id:'Cash flow',label:T('Look ahead'),sub:T('The next 30 days, and how to fix a gap')},
  {id:'Customers',label:T('Customers'),sub:T('Who owes you, and when they really pay')},
  {id:'Research',label:T('Research'),sub:T('Your market, and how to earn more')},
  {id:'Counter',label:T('Shop counter'),sub:T('Hear who paid, and keep home money apart')},
  {id:'Goals',label:T('Goal boxes'),sub:T('Save a few notes at a time')},
  {id:'Stock',label:T('Stock'),sub:T('What runs out first, and can you refill it')},
  {id:'Story',label:T('Your month'),sub:T('The month in a few cards')},
  {id:'Invoices',label:T('Bills to pay'),sub:T('Supplier bills and wallet payments')},
  {id:'Approvals',label:T('Approvals'),sub:T('Check a payment before it is recorded')},
  {id:'Payroll',label:T('Salaries'),sub:T('Staff pay, bonuses and payslips')},
  {id:'Financing',label:T('Loans'),sub:T('Every offer at its true yearly cost')},
  {id:'Watch',label:T('Money watch'),sub:T('Entries that do not look right')},
  {id:'Abroad',label:T('Pay abroad'),sub:T('What each way really costs')},
  {id:'Plan',label:T('Savings plan'),sub:T('A goal, three ways, and the risk')},
  {id:'Insights',label:T('Insights'),sub:T('Margins and prices from your own numbers')},
  {id:'Passport',label:T('Passport'),sub:T('Turn honest books into fairer credit')},
  {id:'Alerts',label:T('Alerts'),sub:T('What Capzoryx tells you, and when')},
  {id:'Audit',label:T('Activity'),sub:T('A signed record of every change')},
  {id:'Business',label:T('Business setup'),sub:T('What you sell, your market and your goals')},
  {id:'Settings',label:T('Settings'),sub:T('Team, privacy, data and connections')},
] as const;
export type Tab=typeof PAGES[number]['id'];
export const page=(id:Tab)=>PAGES.find(p=>p.id===id)!;

/** The six that are always in sight. */
const FIRST:readonly Tab[]=['Overview','Data','Assistant','Cash flow','Customers','Research'];
const OWNER_ONLY:readonly Tab[]=['Customers','Research','Counter','Goals','Stock','Story','Payroll','Insights','Passport','Business','Watch','Abroad','Plan'];

/** What this person may open. Others on the team keep the pages they always had. */
export const pagesFor=(role:Session['role'])=>PAGES.filter(p=>role==='owner'||!OWNER_ONLY.includes(p.id));
export const isFirst=(id:Tab)=>FIRST.includes(id);
/** On a phone: two on each side of the one thing people do most. */
export const dockFor=(role:Session['role']):Tab[]=>role==='owner'?['Overview','Cash flow','Data','Customers']
  :role==='bookkeeper'?['Overview','Cash flow','Data','Invoices']:['Overview','Cash flow','Approvals','Assistant'];
