/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Reports: sirf postings se compute hote hain, koi cached figure nahi. Har report ke paas
 * apna period hota hai aur drill-down ke liye source voucher ids bhi rakhta hai.
 */
import { applyRateBp, divRoundHalfUp, type Milli, type Paise } from "./money.js";
import { movementQty } from "./posting.js";
import type { Nature, PostingsState, Voucher } from "./types.js";

export interface DateRange {
  from: string;
  to: string;
}

function inRange(date: string, range: DateRange): boolean {
  return date >= range.from && date <= range.to;
}

export interface TrialBalanceRow {
  ledgerId: string;
  name: string;
  opening: Paise;
  dr: Paise;
  cr: Paise;
  closing: Paise;
}

export interface TrialBalance {
  range: DateRange;
  rows: TrialBalanceRow[];
  totalDr: Paise;
  totalCr: Paise;
  /** 0 means the books tie. */
  difference: Paise;
}

export function trialBalance(state: PostingsState, range: DateRange): TrialBalance {
  const rows = state.ledgers.map((ledger) => {
    let dr = 0;
    let cr = 0;
    for (const voucher of state.vouchers) {
      if (!inRange(voucher.date, range)) continue;
      for (const entry of voucher.entries) {
        if (entry.ledgerId !== ledger.id) continue;
        dr += entry.dr;
        cr += entry.cr;
      }
    }
    return {
      ledgerId: ledger.id,
      name: ledger.name,
      opening: ledger.opening,
      dr,
      cr,
      closing: ledger.opening + dr - cr,
    };
  });
  const totalDr = rows.reduce((sum, row) => sum + row.dr, 0);
  const totalCr = rows.reduce((sum, row) => sum + row.cr, 0);
  return { range, rows, totalDr, totalCr, difference: totalDr - totalCr };
}

function closingByNature(state: PostingsState, range: DateRange, nature: Nature): Paise {
  const groups = new Map(state.groups.map((group) => [group.id, group]));
  let total = 0;
  for (const ledger of state.ledgers) {
    const group = groups.get(ledger.groupId);
    if (!group || group.nature !== nature) continue;
    let dr = 0;
    let cr = 0;
    for (const voucher of state.vouchers) {
      if (!inRange(voucher.date, range)) continue;
      for (const entry of voucher.entries) {
        if (entry.ledgerId !== ledger.id) continue;
        dr += entry.dr;
        cr += entry.cr;
      }
    }
    total += ledger.opening + dr - cr;
  }
  // ASSETS/EXPENSES debit-positive; LIABILITIES/INCOME credit-positive.
  const signed = nature === "ASSETS" || nature === "EXPENSES" ? total : -total;
  // -0 se strict equality aur JSON round-trip dono confuse hote hain; zero zero hi rahe.
  return signed === 0 ? 0 : signed;
}

export interface ProfitAndLoss {
  range: DateRange;
  income: Paise;
  expenses: Paise;
  netProfit: Paise;
}

export function profitAndLoss(state: PostingsState, range: DateRange): ProfitAndLoss {
  const income = closingByNature(state, range, "INCOME");
  const expenses = closingByNature(state, range, "EXPENSES");
  return { range, income, expenses, netProfit: income - expenses };
}

export interface BalanceSheet {
  asOf: string;
  assets: Paise;
  liabilities: Paise;
  netProfit: Paise;
  /** assets - liabilities - netProfit; accounting equation must make this 0. */
  difference: Paise;
}

export function balanceSheet(state: PostingsState, asOf: string): BalanceSheet {
  const range: DateRange = { from: state.company.booksBegin, to: asOf };
  const assets = closingByNature(state, range, "ASSETS");
  const liabilities = closingByNature(state, range, "LIABILITIES");
  const { netProfit } = profitAndLoss(state, range);
  return {
    asOf,
    assets,
    liabilities,
    netProfit,
    difference: assets - liabilities - netProfit,
  };
}

export interface DayBookRow {
  voucherId: string;
  date: string;
  type: string;
  number: string;
  amount: Paise;
  narration: string;
}

export function dayBook(state: PostingsState, range: DateRange): DayBookRow[] {
  return state.vouchers
    .filter((voucher) => inRange(voucher.date, range))
    .slice()
    .sort((a, b) => (a.date === b.date ? a.number.localeCompare(b.number) : a.date.localeCompare(b.date)))
    .map((voucher) => ({
      voucherId: voucher.id,
      date: voucher.date,
      type: voucher.type,
      number: voucher.number,
      amount: voucher.entries.reduce((total, entry) => total + entry.dr, 0),
      narration: voucher.narration ?? "",
    }));
}

export interface LedgerStatementRow {
  voucherId: string;
  date: string;
  type: string;
  number: string;
  dr: Paise;
  cr: Paise;
  balance: Paise;
}

export interface LedgerStatement {
  ledgerId: string;
  name: string;
  range: DateRange;
  opening: Paise;
  rows: LedgerStatementRow[];
  closing: Paise;
}

export function ledgerStatement(state: PostingsState, ledgerId: string, range: DateRange): LedgerStatement {
  const ledger = state.ledgers.find((candidate) => candidate.id === ledgerId);
  if (!ledger) throw new Error(`ledger ${ledgerId} does not exist`);

  // Opening = master opening + everything posted before the range.
  let opening = ledger.opening;
  for (const voucher of state.vouchers) {
    if (voucher.date >= range.from) continue;
    for (const entry of voucher.entries) {
      if (entry.ledgerId !== ledgerId) continue;
      opening += entry.dr - entry.cr;
    }
  }

  let balance = opening;
  const rows: LedgerStatementRow[] = [];
  const ordered = state.vouchers
    .filter((voucher) => inRange(voucher.date, range))
    .slice()
    .sort((a, b) => (a.date === b.date ? a.number.localeCompare(b.number) : a.date.localeCompare(b.date)));
  for (const voucher of ordered) {
    for (const entry of voucher.entries) {
      if (entry.ledgerId !== ledgerId) continue;
      balance += entry.dr - entry.cr;
      rows.push({
        voucherId: voucher.id,
        date: voucher.date,
        type: voucher.type,
        number: voucher.number,
        dr: entry.dr,
        cr: entry.cr,
        balance,
      });
    }
  }
  return { ledgerId, name: ledger.name, range, opening, rows, closing: balance };
}

export interface StockSummaryRow {
  itemId: string;
  name: string;
  unit: string;
  openingQty: Milli;
  inwardQty: Milli;
  outwardQty: Milli;
  closingQty: Milli;
  /** Moving-average valuation in paise. */
  closingValue: Paise;
}

export function stockSummary(state: PostingsState, asOf: string): StockSummaryRow[] {
  return state.items.map((item) => {
    let qty: Milli = item.openingQty;
    let value: Paise = item.openingQty === 0 ? 0 : divRoundHalfUp(item.openingQty * item.openingRate, 1000);
    let inward: Milli = 0;
    let outward: Milli = 0;

    for (const voucher of state.vouchers) {
      if (voucher.date > asOf) continue;
      for (const movement of voucher.stock) {
        if (movement.itemId !== item.id) continue;
        if (movement.direction === "IN") {
          inward += movement.qty;
          qty += movement.qty;
          value += divRoundHalfUp(movement.qty * movement.rate, 1000);
        } else {
          outward += movement.qty;
          const average = qty > 0 ? divRoundHalfUp(value * 1000, qty) : 0;
          const issued = divRoundHalfUp(movement.qty * average, 1000);
          qty -= movement.qty;
          value -= issued;
        }
      }
    }

    return {
      itemId: item.id,
      name: item.name,
      unit: item.unit,
      openingQty: item.openingQty,
      inwardQty: inward,
      outwardQty: outward,
      closingQty: qty,
      closingValue: value,
    };
  });
}

export interface GstSplit {
  taxable: Paise;
  cgst: Paise;
  sgst: Paise;
  igst: Paise;
}

/** Intra-state: CGST+SGST split kar ke; inter-state: poora IGST. Rate per item diya jata hai. */
export function gstSplit(taxable: Paise, rateBp: number, interState: boolean): GstSplit {
  if (interState) {
    return { taxable, cgst: 0, sgst: 0, igst: applyRateBp(taxable, rateBp) };
  }
  const half = Math.floor(rateBp / 2);
  const cgst = applyRateBp(taxable, half);
  const sgst = applyRateBp(taxable, rateBp - half);
  return { taxable, cgst, sgst, igst: 0 };
}

export function vouchersIn(state: PostingsState, range: DateRange): Voucher[] {
  return state.vouchers.filter((voucher) => inRange(voucher.date, range));
}

export function netQtyOf(state: PostingsState, itemId: string, asOf: string): Milli {
  let qty = 0;
  for (const voucher of state.vouchers) {
    if (voucher.date > asOf) continue;
    for (const movement of voucher.stock) {
      if (movement.itemId === itemId) qty += movementQty(movement);
    }
  }
  return qty;
}
