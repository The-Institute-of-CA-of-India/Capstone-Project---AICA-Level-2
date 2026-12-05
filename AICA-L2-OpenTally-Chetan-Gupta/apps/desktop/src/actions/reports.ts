/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** Reports har call par live postings se bante hain (DEC-009) — yahan koi cache nahi. */
import type { CompanyHandle } from "@opentally/store";
import { previewTallyExportFile } from "@opentally/tally-xml";
import { fields, isoDate, optionalInteger, text } from "./input.js";
import { defineAction, type Session } from "./registry.js";

function companyOf(session: Session): CompanyHandle {
  const handle = session.current();
  if (handle === null) throw new Error("report action invoked without an open company");
  return handle;
}

export function reportActions() {
  return [
    defineAction<{ from: string; to: string }, ReturnType<CompanyHandle["reports"]["trialBalance"]>>({
      name: "reports.trialBalance",
      title: "Trial balance",
      requiresCompany: true,
      parse: (raw) => period(fields(raw)),
      run: (input, session) => companyOf(session).reports.trialBalance(input),
    }),
    defineAction<{ asOf: string }, ReturnType<CompanyHandle["reports"]["balanceSheet"]>>({
      name: "reports.balanceSheet",
      title: "Balance sheet",
      requiresCompany: true,
      parse: (raw) => ({ asOf: isoDate(text(fields(raw), "asOf"), "asOf") }),
      run: (input, session) => companyOf(session).reports.balanceSheet(input.asOf),
    }),
    defineAction<{ from: string; to: string }, ReturnType<CompanyHandle["reports"]["profitAndLoss"]>>({
      name: "reports.profitAndLoss",
      title: "Profit & loss",
      requiresCompany: true,
      parse: (raw) => period(fields(raw)),
      run: (input, session) => companyOf(session).reports.profitAndLoss(input),
    }),
    defineAction<{ from: string; to: string }, ReturnType<CompanyHandle["reports"]["dayBook"]>>({
      name: "reports.dayBook",
      title: "Day book",
      requiresCompany: true,
      parse: (raw) => period(fields(raw)),
      run: (input, session) => companyOf(session).reports.dayBook(input),
    }),
    defineAction<{ ledgerId: string; from: string; to: string }, ReturnType<CompanyHandle["reports"]["ledger"]>>({
      name: "reports.ledger",
      title: "Ledger statement",
      requiresCompany: true,
      parse: (raw) => {
        const input = fields(raw);
        return { ledgerId: text(input, "ledgerId"), ...period(input) };
      },
      run: (input, session) => companyOf(session).reports.ledger(input.ledgerId, input),
    }),
    defineAction<{ asOf: string }, ReturnType<CompanyHandle["reports"]["stockSummary"]>>({
      name: "reports.stockSummary",
      title: "Stock summary",
      requiresCompany: true,
      parse: (raw) => ({ asOf: isoDate(text(fields(raw), "asOf"), "asOf") }),
      run: (input, session) => companyOf(session).reports.stockSummary(input.asOf),
    }),
    defineAction<{ asOf: string }, ReturnType<CompanyHandle["reports"]["outstandingBills"]>>({
      name: "reports.outstandingBills",
      title: "Bills receivable / payable",
      requiresCompany: true,
      parse: (raw) => ({ asOf: isoDate(text(fields(raw), "asOf"), "asOf") }),
      run: (input, session) => companyOf(session).reports.outstandingBills(input.asOf),
    }),
    defineAction<void, ReturnType<CompanyHandle["reports"]["fiscalYearPeriod"]>>({
      name: "reports.fiscalYear",
      title: "Current financial year",
      requiresCompany: true,
      parse: () => undefined,
      run: (_input, session) => companyOf(session).reports.fiscalYearPeriod(),
    }),
    defineAction<{ limit?: number }, ReturnType<CompanyHandle["audit"]["list"]>>({
      name: "audit.list",
      title: "Audit trail",
      requiresCompany: true,
      parse(raw) {
        const limit = optionalInteger(fields(raw), "limit", 1);
        return limit === undefined ? {} : { limit };
      },
      run: (input, session) => companyOf(session).audit.list(input.limit),
    }),
  ];
}

function period(input: Record<string, unknown>): { from: string; to: string } {
  return { from: isoDate(text(input, "from"), "from"), to: isoDate(text(input, "to"), "to") };
}

export function tallyActions() {
  return [
    defineAction<{ path: string }, ReturnType<typeof previewTallyExportFile>>({
      name: "tally.preview",
      title: "Preview Tally XML export",
      requiresCompany: false,
      parse(raw) {
        return { path: text(fields(raw), "path") };
      },
      run: (input) => previewTallyExportFile(input.path),
    }),
  ];
}
