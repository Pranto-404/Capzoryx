// The sample shop the landing journey walks through. Every figure is fictional and fixed, and the page says so.
// It follows the same story as the in-app sample business: a big material bill lands on day 6, the export order pays on day 25.

export const RESERVE = 50_000;
export const START_CASH = 150_000;

export type Movement = { day: number; amount: number };

/** What happens if the owner does nothing: the customer who usually pays late pays late. */
export const realistic: Movement[] = [
  { day: 2, amount: -5_000 }, { day: 6, amount: -420_000 }, { day: 10, amount: -35_000 }, { day: 12, amount: 80_000 },
  { day: 15, amount: -60_000 }, { day: 18, amount: 120_000 }, { day: 25, amount: 600_000 },
];

/** The plan's three steps, each on or off: collect one due early, split the material bill, borrow the cheapest offer that fits. */
export function planWith([early, split, loan]: readonly boolean[]): Movement[] {
  const moves = realistic.filter((m) => !(early && m.day === 12) && !(split && m.day === 6));
  if (early) moves.push({ day: 5, amount: 80_000 });
  if (split) moves.push({ day: 6, amount: -210_000 }, { day: 26, amount: -210_000 });
  if (loan) moves.push({ day: 6, amount: 198_000 });
  return moves;
}
export const planA = planWith([true, true, true]);

export function project(moves: Movement[], days = 30): number[] {
  const out: number[] = [];
  let bal = START_CASH;
  for (let d = 0; d <= days; d++) { for (const m of moves) if (m.day === d) bal += m.amount; out.push(bal); }
  return out;
}

export function dayDate(offset: number): Date { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() + offset); return d; }

/** A flat-rate loan repaid monthly: the yearly cost really paid, worked out from the instalments themselves. */
export function flatLoan(amount: number, flat: number, months: number) {
  const interest = amount * (flat / 100) * (months / 12), pay = (amount + interest) / months;
  let lo = 0, hi = 0.2;
  for (let i = 0; i < 60; i++) { const r = (lo + hi) / 2, pv = r === 0 ? pay * months : (pay * (1 - (1 + r) ** -months)) / r; if (pv > amount) lo = r; else hi = r; }
  return { interest, pay, yearly: ((1 + (lo + hi) / 2) ** 12 - 1) * 100 };
}
