/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Bill-wise store layer: allocations padhna, open balances nikalna aur posting se pehle store-level
 * checks (reference exist karta hai? outstanding se zyada settle nahi ho raha?). Report computation
 * yahan hai kyunki voucher ka status (`POSTED`/`REVERSED`/`SUPERSEDED`) sirf store jaanta hai.
 */
import type { DatabaseSync } from "node:sqlite";
import type { BillAllocation, Company, Issue, Ledger, Nature, Voucher } from "@opentally/core";
import { billEffect, validateBillAllocations } from "@opentally/core";
import { StoreError } from "./errors.js";
import { requireIsoDate } from "./validate.js";

export interface BillRow {
  ledger_id: string;
  ledger_name: string;
  nature: string;
  bill_type: string;
  reference: string;
  bill_date: string;
  due_date: string | null;
  amount_paise: number;
  voucher_id: string;
  voucher_type: string;
}

export interface BillBalance {
  ledgerId: string;
  ledgerName: string;
  nature: Nature;
  reference: string;
  billDate: string;
  dueDate?: string;
  original: number;
  settled: number;
  outstanding: number;
}

export interface OutstandingBill extends BillBalance {
  kind: "receivable" | "payable";
  overdueDays: number;
}

export interface OutstandingBillsReport {
  company: string;
  asOf: string;
  rows: OutstandingBill[];
  totals: {
    receivable: number;
    payable: number;
    overdueReceivable: number;
    overduePayable: number;
    bills: number;
  };
}

const DAY_MS = 86_400_000;

function balanceKey(ledgerId: string, reference: string): string {
  return `${ledgerId}|${reference}`;
}

function daysBetween(from: string, to: string): number {
  const start = Date.parse(`${from}T00:00:00.000Z`);
  const end = Date.parse(`${to}T00:00:00.000Z`);
  if (Number.isNaN(start) || Number.isNaN(end)) return 0;
  return Math.floor((end - start) / DAY_MS);
}

export function loadBillAllocations(db: DatabaseSync, voucherId: string): BillAllocation[] {
  const rows = db
    .prepare(
      `SELECT ledger_id, bill_type, reference, bill_date, due_date, amount_paise
       FROM bill_allocations WHERE voucher_id = ? ORDER BY rowid`,
    )
    .all(voucherId) as unknown as {
    ledger_id: string;
    bill_type: string;
    reference: string;
    bill_date: string;
    due_date: string | null;
    amount_paise: number;
  }[];

  return rows.map((row) => {
    const allocation: BillAllocation = {
      ledgerId: row.ledger_id,
      type: asBillType(row.bill_type),
      reference: row.reference,
      billDate: row.bill_date,
      amount: row.amount_paise,
    };
    if (row.due_date !== null) allocation.dueDate = row.due_date;
    return allocation;
  });
}

/** Voucher as-of date par asar me hai? Uska reversal lag chuka ho aur khud asar me ho to nahi. */
function effectiveAt(db: DatabaseSync, asOf: string | undefined): (voucherId: string) => boolean {
  const rows = db
    .prepare("SELECT id, reverses_id, date FROM vouchers WHERE reverses_id IS NOT NULL AND status <> 'SUPERSEDED'")
    .all() as unknown as { id: string; reverses_id: string; date: string }[];
  const reversalOf = new Map(rows.map((row) => [row.reverses_id, row]));
  const inEffect = (voucherId: string): boolean => {
    const reversal = reversalOf.get(voucherId);
    if (reversal === undefined || (asOf !== undefined && reversal.date > asOf)) return true;
    return !inEffect(reversal.id);
  };
  return inEffect;
}

/**
 * Alter/reverse ke baad koi bill apne se zyada settled na bache. `before` change se pehle ke
 * balances hain; sirf is change se bani ya badhi galti reject hoti hai aur transaction rollback.
 */
export function assertSettlementsCovered(db: DatabaseSync, before: ReadonlyMap<string, BillBalance>): void {
  for (const [key, balance] of billBalances(db)) {
    const previous = Math.min(0, before.get(key)?.outstanding ?? 0);
    if (balance.outstanding < previous) {
      throw new StoreError(
        "bill.settled",
        `bill ${balance.reference} of ${balance.ledgerName} has settlements against it; reverse or alter those first`,
        { field: "bills" },
      );
    }
  }
}

/**
 * Per-reference bill balance. Superseded revision ke bill rows kabhi nahi ginte. Reversed voucher ke
 * rows sirf tab hatte hain jab uska reversal as-of date tak lag chuka ho — warna pichli date ki
 * report ledger se mismatch karti. Reversal ka reversal bill ko wapas zinda karta hai.
 */
export function billBalances(
  db: DatabaseSync,
  options: { excludeVoucherId?: string; asOf?: string } = {},
): Map<string, BillBalance> {
  const clauses = ["v.status <> 'SUPERSEDED'"];
  const params: string[] = [];
  if (options.excludeVoucherId !== undefined) {
    clauses.push("b.voucher_id <> ?");
    params.push(options.excludeVoucherId);
  }
  if (options.asOf !== undefined) {
    clauses.push("v.date <= ?");
    params.push(options.asOf);
  }

  const rows = db
    .prepare(
      `SELECT b.ledger_id, l.name AS ledger_name, g.nature, b.bill_type, b.reference,
              b.bill_date, b.due_date, b.amount_paise, b.voucher_id, v.type AS voucher_type
       FROM bill_allocations b
       JOIN vouchers v ON v.id = b.voucher_id
       JOIN ledgers l ON l.id = b.ledger_id
       JOIN groups g ON g.id = l.group_id
       WHERE ${clauses.join(" AND ")}
       ORDER BY v.date ASC, b.rowid ASC`,
    )
    .all(...params) as unknown as BillRow[];

  const inEffect = effectiveAt(db, options.asOf);
  const balances = new Map<string, BillBalance>();
  const opened = new Set<string>();
  for (const row of rows) {
    if (!inEffect(row.voucher_id)) continue;
    const key = balanceKey(row.ledger_id, row.reference);
    let balance = balances.get(key);
    if (balance === undefined) {
      balance = {
        ledgerId: row.ledger_id,
        ledgerName: row.ledger_name,
        nature: asNature(row.nature),
        reference: row.reference,
        billDate: row.bill_date,
        original: 0,
        settled: 0,
        outstanding: 0,
      };
      balances.set(key, balance);
    }
    const effect = billEffect({ type: asBillType(row.bill_type), amount: row.amount_paise });
    // Bill date aur due date sirf bill kholne wali allocation tay karti hai; settlement ki apni
    // dates original bill ki ageing nahi badal sakti.
    if (effect >= 0) {
      if (!opened.has(key)) balance.billDate = row.bill_date;
      opened.add(key);
      if (row.due_date !== null && (balance.dueDate === undefined || row.due_date < balance.dueDate)) {
        balance.dueDate = row.due_date;
      }
    }
    if (effect >= 0) balance.original += effect;
    else balance.settled += -effect;
    balance.outstanding = balance.original - balance.settled;
  }
  return balances;
}

/**
 * Posting se pehle bill checks: core shape rules + open reference hona chahiye aur settle amount
 * us bill ke outstanding se zyada nahi ho sakta. `excludeVoucherId` alter ke liye hai — purana
 * revision abhi SUPERSEDED nahi hua hota, isliye uske bills ginti me nahi aane chahiye.
 */
export function billIssues(db: DatabaseSync, voucher: Voucher, ledgers: readonly Ledger[], excludeVoucherId?: string): Issue[] {
  const issues = validateBillAllocations(voucher, ledgers);
  if (issues.length > 0) return issues;

  const bills = voucher.bills ?? [];
  if (bills.length === 0) return issues;

  const balances = billBalances(db, excludeVoucherId === undefined ? {} : { excludeVoucherId });
  for (const [index, bill] of bills.entries()) {
    if (bill.type !== "AGAINST_REF") continue;
    const balance = balances.get(balanceKey(bill.ledgerId, bill.reference));
    if (balance === undefined) {
      issues.push({
        code: "bill.not-found",
        message: `bill ${index + 1}: no bill ${bill.reference} exists for this ledger`,
        field: `bills.${index}.reference`,
      });
      continue;
    }
    if (bill.amount > balance.outstanding) {
      issues.push({
        code: "bill.over-settled",
        message: `bill ${index + 1}: ${bill.reference} has only ${balance.outstanding} paise outstanding`,
        field: `bills.${index}.amount`,
      });
    }
  }
  return issues;
}

/** Ek naya bill create karte waqt same reference ka open bill pehle se na ho. */
export function duplicateBillIssues(db: DatabaseSync, voucher: Voucher, excludeVoucherId?: string): Issue[] {
  const issues: Issue[] = [];
  const balances = billBalances(db, excludeVoucherId === undefined ? {} : { excludeVoucherId });
  for (const [index, bill] of (voucher.bills ?? []).entries()) {
    if (bill.type === "AGAINST_REF") continue;
    const balance = balances.get(balanceKey(bill.ledgerId, bill.reference));
    if (balance !== undefined && balance.outstanding > 0) {
      issues.push({
        code: "bill.duplicate",
        message: `bill ${index + 1}: ${bill.reference} is already open for this ledger`,
        field: `bills.${index}.reference`,
      });
    }
  }
  return issues;
}

export function buildOutstandingBillsReport(db: DatabaseSync, company: Company, asOf: string): OutstandingBillsReport {
  const date = requireIsoDate(asOf, "report", "asOf");
  const balances = [...billBalances(db, { asOf: date }).values()];

  const rows: OutstandingBill[] = balances
    .filter((balance) => balance.outstanding > 0)
    .map((balance) => {
      const kind: "receivable" | "payable" = balance.nature === "LIABILITIES" ? "payable" : "receivable";
      const overdueDays =
        balance.dueDate !== undefined && balance.outstanding > 0 ? Math.max(0, daysBetween(balance.dueDate, date)) : 0;
      return { ...balance, kind, overdueDays };
    })
    .sort((a, b) => {
      if (a.kind !== b.kind) return a.kind === "receivable" ? -1 : 1;
      if (a.ledgerName !== b.ledgerName) return a.ledgerName.localeCompare(b.ledgerName);
      return a.billDate === b.billDate ? a.reference.localeCompare(b.reference) : a.billDate.localeCompare(b.billDate);
    });

  const total = (kind: "receivable" | "payable", overdueOnly = false): number =>
    rows
      .filter((row) => row.kind === kind && (!overdueOnly || row.overdueDays > 0))
      .reduce((sum, row) => sum + row.outstanding, 0);

  return {
    company: company.name,
    asOf: date,
    rows,
    totals: {
      receivable: total("receivable"),
      payable: total("payable"),
      overdueReceivable: total("receivable", true),
      overduePayable: total("payable", true),
      bills: rows.length,
    },
  };
}

function asBillType(value: string): BillAllocation["type"] {
  const types = ["NEW", "AGAINST_REF", "ADVANCE", "ON_ACCOUNT", "OPENING"] as const;
  const match = types.find((candidate) => candidate === value);
  if (!match) throw new StoreError("schema.corrupt", `bill_allocations.bill_type has unknown value "${value}"`);
  return match;
}

function asNature(value: string): Nature {
  const natures = ["ASSETS", "LIABILITIES", "INCOME", "EXPENSES"] as const;
  const match = natures.find((candidate) => candidate === value);
  if (!match) throw new StoreError("schema.corrupt", `groups.nature has unknown value "${value}"`);
  return match;
}
