/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Posting rules: ek voucher tabhi post hota hai jab woh balance ho aur uske saare references
 * valid hon. Validation form boundary par chalti hai, store transaction se pehle.
 */
import { assertPaise, type Milli, type Paise } from "./money.js";
import type { PostingsState, Voucher, VoucherTypeId } from "./types.js";

export interface Issue {
  code: string;
  message: string;
  field?: string;
}

export const VOUCHER_TYPES: readonly VoucherTypeId[] = [
  "SALES",
  "PURCHASE",
  "PAYMENT",
  "RECEIPT",
  "CONTRA",
  "JOURNAL",
  "CREDIT_NOTE",
  "DEBIT_NOTE",
  "STOCK_JOURNAL",
];

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export function validateVoucher(voucher: Voucher, state: PostingsState): Issue[] {
  const issues: Issue[] = [];
  const ledgerIds = new Set(state.ledgers.map((l) => l.id));
  const itemIds = new Set(state.items.map((i) => i.id));
  const godownIds = new Set(state.godowns.map((g) => g.id));

  if (!VOUCHER_TYPES.includes(voucher.type)) {
    issues.push({ code: "voucher.type", message: `unknown voucher type ${voucher.type}`, field: "type" });
  }
  if (!ISO_DATE.test(voucher.date) || Number.isNaN(Date.parse(voucher.date))) {
    issues.push({ code: "voucher.date", message: "date must be YYYY-MM-DD", field: "date" });
  } else if (voucher.date < state.company.booksBegin) {
    issues.push({
      code: "voucher.period",
      message: `date ${voucher.date} is before books beginning ${state.company.booksBegin}`,
      field: "date",
    });
  }
  if (voucher.number.trim() === "") {
    issues.push({ code: "voucher.number", message: "voucher number is required", field: "number" });
  }

  if (voucher.entries.length === 0 && voucher.stock.length === 0) {
    issues.push({ code: "voucher.empty", message: "voucher has neither ledger entries nor stock movements" });
  }

  let totalDr = 0;
  let totalCr = 0;
  voucher.entries.forEach((entry, index) => {
    if (!ledgerIds.has(entry.ledgerId)) {
      issues.push({
        code: "entry.ledger",
        message: `entry ${index + 1}: ledger ${entry.ledgerId} does not exist`,
        field: `entries.${index}.ledgerId`,
      });
    }
    if (!Number.isSafeInteger(entry.dr) || !Number.isSafeInteger(entry.cr)) {
      issues.push({ code: "entry.integer", message: `entry ${index + 1}: amounts must be integer paise` });
      return;
    }
    if (entry.dr < 0 || entry.cr < 0) {
      issues.push({ code: "entry.negative", message: `entry ${index + 1}: amounts cannot be negative` });
    }
    if (entry.dr > 0 && entry.cr > 0) {
      issues.push({ code: "entry.both-sides", message: `entry ${index + 1}: set either debit or credit, not both` });
    }
    if (entry.dr === 0 && entry.cr === 0) {
      issues.push({ code: "entry.zero", message: `entry ${index + 1}: amount is zero` });
    }
    totalDr += entry.dr;
    totalCr += entry.cr;
  });

  if (voucher.entries.length > 0 && totalDr !== totalCr) {
    issues.push({
      code: "voucher.unbalanced",
      message: `debits ${totalDr} and credits ${totalCr} do not match by ${totalDr - totalCr} paise`,
    });
  }

  voucher.stock.forEach((movement, index) => {
    if (!itemIds.has(movement.itemId)) {
      issues.push({ code: "stock.item", message: `stock line ${index + 1}: item does not exist` });
    }
    if (!godownIds.has(movement.godownId)) {
      issues.push({ code: "stock.godown", message: `stock line ${index + 1}: godown does not exist` });
    }
    if (!Number.isSafeInteger(movement.qty) || movement.qty <= 0) {
      issues.push({ code: "stock.qty", message: `stock line ${index + 1}: quantity must be a positive integer` });
    }
    if (!Number.isSafeInteger(movement.rate) || movement.rate < 0) {
      issues.push({ code: "stock.rate", message: `stock line ${index + 1}: rate must be non-negative integer paise` });
    }
  });

  return issues;
}

export interface LedgerEffect {
  ledgerId: string;
  dr: Paise;
  cr: Paise;
}

/** Voucher ke ledger effects, akela voucher dekh ke — store isse hi post karta hai. */
export function ledgerEffects(voucher: Voucher): LedgerEffect[] {
  return voucher.entries.map((entry) => ({
    ledgerId: entry.ledgerId,
    dr: assertPaise(entry.dr),
    cr: assertPaise(entry.cr),
  }));
}

export function voucherTotal(voucher: Voucher): Paise {
  return voucher.entries.reduce((total, entry) => total + entry.dr, 0);
}

export function stockDirectionSign(direction: "IN" | "OUT"): 1 | -1 {
  return direction === "IN" ? 1 : -1;
}

export function movementQty(movement: { direction: "IN" | "OUT"; qty: Milli }): Milli {
  return stockDirectionSign(movement.direction) * movement.qty;
}
