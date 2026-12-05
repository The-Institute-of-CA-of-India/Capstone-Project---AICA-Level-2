/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Reconcile: parsed Tally export ko khuli company se compare karta hai — read-only, koi store write
 * nahi. Ye item 13 (import) ka rehearsal hai: jo vouchers company me pehle se hain, jo missing hain
 * aur jinka amount match nahi karta, sab ek report me aata hai.
 *
 * Identity decision (DEC-012): default `number-date-type`. Tally me voucher number per type aur per
 * fiscal year hota hai, isliye type ke bina do alag series ka "1" ek hi maan liya jata hai.
 * `number-date` option un files ke liye hai jahan type map nahi hota. Tally GUID abhi parse nahi hota,
 * isliye identity nahi ban sakta — jab export GUID dega tab `guid` mode add hoga.
 */
import { previewTallyExportFile, type TallyImportSummary } from "@opentally/tally-xml";
import type { CompanyHandle } from "@opentally/store";
import { defineAction, type Session } from "./registry.js";
import { ActionInputError, fields, optionalText, text } from "./input.js";

export type VoucherIdentity = "number-date-type" | "number-date";

export interface ReconcileVoucherRow {
  key: string;
  status: "matches" | "amount-differs" | "missing-in-company" | "rejected";
  type: string | null;
  number: string;
  date: string | null;
  fileAmount: number;
  companyAmount: number | null;
  /** Rejected row ke liye pehla issue code. */
  issue?: string;
}

export interface ReconcileMaster {
  name: string;
  status: "exists" | "missing-in-company";
  /** Ledger ka company group, jab mile. */
  detail?: string;
}

export interface TallyReconciliation {
  file: string;
  company: string;
  identity: VoucherIdentity;
  vouchers: ReconcileVoucherRow[];
  masters: {
    ledgers: ReconcileMaster[];
    groups: ReconcileMaster[];
    stockItems: ReconcileMaster[];
  };
  /** Company me maujood vouchers jo is file me nahi aaye. */
  companyOnly: { type: string; number: string; date: string; amount: number }[];
  counts: {
    fileVouchers: number;
    matched: number;
    amountDiffers: number;
    missingInCompany: number;
    rejected: number;
    companyOnly: number;
    mastersExisting: number;
    mastersMissing: number;
  };
}

/** Reconcile ko sirf itna company snapshot chahiye; store handle se yahi banta hai. */
export interface ReconcileCompany {
  name: string;
  ledgers: { name: string; detail?: string }[];
  groups: { name: string }[];
  stockItems: { name: string }[];
  vouchers: { type: string; number: string; date: string; amount: number }[];
}

export function reconcilePreview(
  file: string,
  summary: TallyImportSummary,
  company: ReconcileCompany,
  identity: VoucherIdentity,
): TallyReconciliation {
  const keyOf = (voucher: { type: string | null; number: string; date: string | null }): string => {
    const type = identity === "number-date-type" ? (voucher.type ?? "") : "";
    return `${type}|${voucher.number}|${voucher.date ?? ""}`;
  };

  const companyByKey = new Map(company.vouchers.map((voucher) => [keyOf(voucher), voucher]));
  const fileKeys = new Set<string>();
  const rows: ReconcileVoucherRow[] = summary.vouchers.map((voucher) => {
    if (voucher.status === "rejected") {
      return {
        key: keyOf(voucher),
        status: "rejected",
        type: voucher.type,
        number: voucher.number,
        date: voucher.date,
        fileAmount: voucher.totalPaise,
        companyAmount: null,
        ...(voucher.issues[0] ? { issue: voucher.issues[0].code } : {}),
      };
    }

    const key = keyOf(voucher);
    fileKeys.add(key);
    const existing = companyByKey.get(key);
    if (existing === undefined) {
      return {
        key,
        status: "missing-in-company",
        type: voucher.type,
        number: voucher.number,
        date: voucher.date,
        fileAmount: voucher.totalPaise,
        companyAmount: null,
      };
    }
    return {
      key,
      status: existing.amount === voucher.totalPaise ? "matches" : "amount-differs",
      type: voucher.type,
      number: voucher.number,
      date: voucher.date,
      fileAmount: voucher.totalPaise,
      companyAmount: existing.amount,
    };
  });

  const companyOnly = company.vouchers
    .filter((voucher) => !fileKeys.has(keyOf(voucher)))
    .map((voucher) => ({ type: voucher.type, number: voucher.number, date: voucher.date, amount: voucher.amount }));

  const masterRows = (
    fileNames: string[],
    existing: { name: string; detail?: string }[],
  ): ReconcileMaster[] => {
    const byName = new Map(existing.map((item) => [item.name.toLowerCase(), item]));
    return fileNames.map((name) => {
      const match = byName.get(name.toLowerCase());
      return {
        name,
        status: match === undefined ? "missing-in-company" : "exists",
        ...(match?.detail !== undefined ? { detail: match.detail } : {}),
      };
    });
  };

  const masters = {
    ledgers: masterRows(
      summary.ledgers.map((ledger) => ledger.name),
      company.ledgers,
    ),
    groups: masterRows(
      summary.groups.map((group) => group.name),
      company.groups,
    ),
    stockItems: masterRows(
      summary.stockItems.map((item) => item.name),
      company.stockItems,
    ),
  };
  const allMasters = [...masters.ledgers, ...masters.groups, ...masters.stockItems];

  return {
    file,
    company: company.name,
    identity,
    vouchers: rows,
    masters,
    companyOnly,
    counts: {
      fileVouchers: summary.vouchers.length,
      matched: rows.filter((row) => row.status === "matches").length,
      amountDiffers: rows.filter((row) => row.status === "amount-differs").length,
      missingInCompany: rows.filter((row) => row.status === "missing-in-company").length,
      rejected: rows.filter((row) => row.status === "rejected").length,
      companyOnly: companyOnly.length,
      mastersExisting: allMasters.filter((master) => master.status === "exists").length,
      mastersMissing: allMasters.filter((master) => master.status === "missing-in-company").length,
    },
  };
}

function companyOf(session: Session): CompanyHandle {
  const handle = session.current();
  if (handle === null) throw new Error("reconcile action invoked without an open company");
  return handle;
}

function snapshot(handle: CompanyHandle): ReconcileCompany {
  const groups = handle.groups.list();
  const groupNames = new Map(groups.map((group) => [group.id, group.name]));
  return {
    name: handle.company.name,
    groups: groups.map((group) => ({ name: group.name })),
    ledgers: handle.ledgers
      .list()
      .map((ledger) => ({ name: ledger.name, detail: groupNames.get(ledger.groupId) ?? "" })),
    stockItems: handle.items.list().map((item) => ({ name: item.name })),
    vouchers: handle.vouchers.list().map((voucher) => ({
      type: voucher.type,
      number: voucher.number,
      date: voucher.date,
      amount: voucher.entries.reduce((total, entry) => total + entry.dr, 0),
    })),
  };
}

export function reconcileActions() {
  return [
    defineAction<{ path: string; identity: VoucherIdentity }, TallyReconciliation>({
      name: "tally.reconcile",
      title: "Reconcile Tally XML export",
      requiresCompany: true,
      parse(raw) {
        const input = fields(raw);
        const identity = optionalText(input, "identity") ?? "number-date-type";
        if (identity !== "number-date-type" && identity !== "number-date") {
          throw new ActionInputError("identity", 'identity must be "number-date-type" or "number-date"');
        }
        return { path: text(input, "path"), identity };
      },
      run(input, session) {
        const handle = companyOf(session);
        const summary = previewTallyExportFile(input.path);
        return reconcilePreview(input.path, summary, snapshot(handle), input.identity);
      },
    }),
  ];
}
