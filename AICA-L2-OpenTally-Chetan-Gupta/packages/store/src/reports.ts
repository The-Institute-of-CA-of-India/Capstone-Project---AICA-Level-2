/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Report service: store se postings load karta hai aur core ke report functions chalata hai.
 * Har report ka ek typed entry point hai; period/as-of yahin validate hote hain, taki galat
 * range se chup-chaap adhoora report na bane.
 */
import type { DatabaseSync } from "node:sqlite";
import type {
  BalanceSheet,
  Company,
  DateRange,
  DayBookRow,
  LedgerStatement,
  PostingsState,
  ProfitAndLoss,
  StockSummaryRow,
  TrialBalance,
} from "@opentally/core";
import {
  balanceSheet as computeBalanceSheet,
  dayBook as computeDayBook,
  ledgerStatement as computeLedgerStatement,
  profitAndLoss as computeProfitAndLoss,
  stockSummary as computeStockSummary,
  trialBalance as computeTrialBalance,
} from "@opentally/core";
import { buildOutstandingBillsReport, type OutstandingBillsReport } from "./bills.js";
import { StoreError } from "./errors.js";
import { listGodowns, listGroups, listLedgers, listStockItems } from "./repository.js";
import { requireIsoDate } from "./validate.js";
import { fiscalYearOf, listVouchers } from "./vouchers.js";

/** Poora master + live voucher snapshot; reports isi par chalte hain (koi cache nahi). */
export function loadPostings(db: DatabaseSync, company: Company): PostingsState {
  return {
    company,
    groups: listGroups(db),
    ledgers: listLedgers(db),
    items: listStockItems(db),
    godowns: listGodowns(db),
    vouchers: listVouchers(db),
  };
}

// Period pehle validate hota hai, phir postings load — galat request DB ko chhuye bina fail ho.
export function trialBalance(db: DatabaseSync, company: Company, period: DateRange): TrialBalance {
  const range = requirePeriod(period);
  return computeTrialBalance(loadPostings(db, company), range);
}

export function balanceSheet(db: DatabaseSync, company: Company, asOf: string): BalanceSheet {
  const date = requireAsOf(asOf);
  return computeBalanceSheet(loadPostings(db, company), date);
}

export function profitAndLoss(db: DatabaseSync, company: Company, period: DateRange): ProfitAndLoss {
  const range = requirePeriod(period);
  return computeProfitAndLoss(loadPostings(db, company), range);
}

export function dayBook(db: DatabaseSync, company: Company, period: DateRange): DayBookRow[] {
  const range = requirePeriod(period);
  return computeDayBook(loadPostings(db, company), range);
}

export function ledgerStatement(
  db: DatabaseSync,
  company: Company,
  ledgerId: string,
  period: DateRange,
): LedgerStatement {
  const range = requirePeriod(period);
  const state = loadPostings(db, company);
  // Core generic Error throw karta hai; store typed error deta hai taki UI ledger field highlight kare.
  if (!state.ledgers.some((ledger) => ledger.id === ledgerId)) {
    throw new StoreError("ledger.not-found", `ledger ${ledgerId} does not exist`, { field: "ledgerId" });
  }
  return computeLedgerStatement(state, ledgerId, range);
}

export function stockSummary(db: DatabaseSync, company: Company, asOf: string): StockSummaryRow[] {
  const date = requireAsOf(asOf);
  return computeStockSummary(loadPostings(db, company), date);
}

/** Bills Receivable/Payable: live POSTED vouchers ke allocations se, koi cached figure nahi. */
export function outstandingBills(db: DatabaseSync, company: Company, asOf: string): OutstandingBillsReport {
  return buildOutstandingBillsReport(db, company, asOf);
}

/** Company ka current fiscal year, period selector ka default. */
export function fiscalYearPeriod(company: Company): DateRange {
  const window = fiscalYearOf(company.fyStart, company.fyStart);
  return { from: window.from, to: window.to };
}

function requirePeriod(period: DateRange): DateRange {
  if (typeof period !== "object" || period === null) {
    throw new StoreError("report.period", "a period with from and to is required", { field: "from" });
  }
  const from = requireIsoDate(period.from, "report", "from");
  const to = requireIsoDate(period.to, "report", "to");
  if (from > to) {
    throw new StoreError("report.period", `period starts ${from} after it ends ${to}`, { field: "from" });
  }
  return { from, to };
}

function requireAsOf(asOf: string): string {
  return requireIsoDate(asOf, "report", "asOf");
}
