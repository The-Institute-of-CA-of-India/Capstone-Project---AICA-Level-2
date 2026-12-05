/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Read-only Tally XML dry run: envelope padhta hai aur batata hai kya import ho sakta hai.
 * Yahan koi store write nahi hota — summary pura preview hai (ready/rejected + reasons).
 *
 * Masters ke sirf woh facts padhte hain jo observe kiye ja chuke hain: entity tag aur naam.
 * PARENT / OPENINGBALANCE / BASEUNITS / GSTRATE jaisi field mapping tab tak nahi karte jab tak
 * ek real "Export Data" masters file na mile (DEC-010) — warna guess kiya hua mapping ban jata hai.
 */
import { parseRupees, type Paise, type VoucherTypeId } from "@opentally/core";
import type { XmlDocument, XmlElement, XmlLimits } from "./parser.js";
import { parseTallyXml, readTallyExportFile } from "./parser.js";

export interface TallyIssue {
  severity: "error" | "warning";
  code: string;
  message: string;
  entityType?: string;
  entityName?: string;
}

export interface TallyEntryPreview {
  ledgerName: string;
  dr: Paise;
  cr: Paise;
}

export interface TallyVoucherPreview {
  status: "ready" | "rejected";
  tallyType: string;
  type: VoucherTypeId | null;
  date: string | null;
  number: string;
  narration: string;
  party: string;
  entries: TallyEntryPreview[];
  totalPaise: Paise;
  balanced: boolean;
  inventoryLines: number;
  missingLedgers: string[];
  issues: TallyIssue[];
}

/** Master preview sirf identity ke liye hai: naam, duplicate check aur rejection reasons. */
export interface TallyMasterPreview {
  status: "ready" | "rejected";
  name: string;
  issues: TallyIssue[];
}

export interface TallyCounts {
  total: number;
  ready: number;
  rejected: number;
}

export interface TallyImportSummary {
  request: string;
  kind: "import" | "export" | "unknown";
  reportName: string | null;
  currentCompany: string | null;
  companies: string[];
  vouchers: TallyVoucherPreview[];
  ledgers: TallyMasterPreview[];
  groups: TallyMasterPreview[];
  stockItems: TallyMasterPreview[];
  unsupportedTags: string[];
  missingLedgerNames: string[];
  issues: TallyIssue[];
  counts: {
    vouchers: TallyCounts;
    ledgers: TallyCounts;
    groups: TallyCounts;
    stockItems: TallyCounts;
  };
  stats: { bytes: number; elements: number; maxDepth: number };
}

const ENTITY_NAMES = new Set(["VOUCHER", "LEDGER", "GROUP", "STOCKITEM", "COMPANY"]);

const TYPE_BY_NAME: Readonly<Record<string, VoucherTypeId>> = {
  sales: "SALES",
  purchase: "PURCHASE",
  payment: "PAYMENT",
  receipt: "RECEIPT",
  contra: "CONTRA",
  journal: "JOURNAL",
  creditnote: "CREDIT_NOTE",
  debitnote: "DEBIT_NOTE",
  stockjournal: "STOCK_JOURNAL",
};

export function previewTallyExport(xml: string, limits: Partial<XmlLimits> = {}): TallyImportSummary {
  const document = parseTallyXml(xml, limits);
  return summarize(document, document.bytes);
}

export function previewTallyExportFile(path: string, limits: Partial<XmlLimits> = {}): TallyImportSummary {
  const file = readTallyExportFile(path, limits);
  return summarize(file.document, file.bytes);
}

function summarize(document: XmlDocument, bytes: number): TallyImportSummary {
  const { root } = document;
  const { entities, unsupportedTags } = collectEntities(root);

  const request = (findFirst(root, "TALLYREQUEST")?.text ?? "").trim();
  const kind: TallyImportSummary["kind"] = /import/i.test(request)
    ? "import"
    : /export/i.test(request)
      ? "export"
      : "unknown";

  const issues: TallyIssue[] = [];
  if (kind === "unknown") {
    issues.push({
      severity: "error",
      code: "tally.request",
      message: `unsupported TALLYREQUEST "${request || "(missing)"}"`,
    });
  }
  if (entities.length === 0) {
    issues.push({ severity: "error", code: "tally.empty", message: "file has no TALLYMESSAGE entities to import" });
  }

  const of = (name: string): XmlElement[] => entities.filter((element) => element.name === name);
  const ledgers = previewMasters(of("LEDGER"), "ledger");
  const groups = previewMasters(of("GROUP"), "group");
  const stockItems = previewMasters(of("STOCKITEM"), "stock item");
  const declaredLedgers = new Set(
    ledgers.filter((ledger) => ledger.status === "ready").map((ledger) => ledger.name.toLowerCase()),
  );

  const vouchers = of("VOUCHER").map((element) => previewVoucher(element, declaredLedgers));
  const companies = unique(
    of("COMPANY").map(companyName).filter((name): name is string => name !== null),
  );

  return {
    request,
    kind,
    reportName: findFirst(root, "REPORTNAME")?.text.trim() || null,
    currentCompany: findFirst(root, "SVCURRENTCOMPANY")?.text.trim() || null,
    companies,
    vouchers,
    ledgers,
    groups,
    stockItems,
    unsupportedTags,
    missingLedgerNames: unique(vouchers.flatMap((voucher) => voucher.missingLedgers)),
    issues,
    counts: {
      vouchers: countStatuses(vouchers),
      ledgers: countStatuses(ledgers),
      groups: countStatuses(groups),
      stockItems: countStatuses(stockItems),
    },
    stats: { bytes, elements: document.elements, maxDepth: document.maxDepth },
  };
}

function previewVoucher(voucher: XmlElement, declaredLedgers: Set<string>): TallyVoucherPreview {
  const issues: TallyIssue[] = [];
  const number = (textOf(voucher, "VOUCHERNUMBER") ?? "").trim();
  const label = number || "(unnumbered)";
  const push = (severity: TallyIssue["severity"], code: string, message: string): void => {
    issues.push({ severity, code, message, entityType: "voucher", entityName: label });
  };

  const tallyType = (textOf(voucher, "VOUCHERTYPENAME") ?? voucher.attributes.VCHTYPE ?? "").trim();
  const type = TYPE_BY_NAME[normalizeType(tallyType)] ?? null;
  if (!tallyType) push("error", "tally.voucher-type", "voucher has no VOUCHERTYPENAME");
  else if (!type) push("error", "tally.voucher-type", `unsupported voucher type "${tallyType}"`);

  const dateText = textOf(voucher, "DATE");
  const date = parseTallyDate(dateText);
  if (!date) {
    push(
      "error",
      "tally.voucher-date",
      dateText === null ? "voucher has no DATE" : `invalid Tally date "${dateText}"`,
    );
  }

  if (isYes(textOf(voucher, "ISCANCELLED")) || isYes(textOf(voucher, "ISDELETED"))) {
    push("error", "tally.voucher-cancelled", "voucher is cancelled or deleted in Tally");
  }

  const entries = readEntries(voucher, push);
  const totalDr = entries.reduce((total, entry) => total + entry.dr, 0);
  const totalCr = entries.reduce((total, entry) => total + entry.cr, 0);
  const balanced = entries.length > 0 && totalDr === totalCr;

  if (entries.length === 0) {
    push("error", "tally.voucher-entries", "voucher has no accounting ledger entries");
  } else if (!balanced) {
    push("error", "tally.unbalanced", `debits ${totalDr} paise and credits ${totalCr} paise do not match`);
  }

  const inventoryLines = voucher.children.filter(
    (child) => child.name === "ALLINVENTORYENTRIES.LIST" || child.name === "INVENTORYENTRIES.LIST",
  ).length;
  if (inventoryLines > 0) {
    push("warning", "tally.inventory-not-imported", `${inventoryLines} inventory line(s) counted but not imported yet`);
  }

  const party = (textOf(voucher, "PARTYLEDGERNAME") ?? "").trim();
  const missingLedgers = unique([party, ...entries.map((entry) => entry.ledgerName)])
    .filter((name) => name.length > 0)
    .filter((name) => !declaredLedgers.has(name.toLowerCase()));
  for (const name of missingLedgers) {
    push("warning", "tally.ledger-missing", `ledger "${name}" is not declared in this file`);
  }

  return {
    status: issues.some((issue) => issue.severity === "error") ? "rejected" : "ready",
    tallyType,
    type,
    date,
    number,
    narration: (textOf(voucher, "NARRATION") ?? "").trim(),
    party,
    entries,
    totalPaise: totalDr,
    balanced,
    inventoryLines,
    missingLedgers,
    issues,
  };
}

function readEntries(
  voucher: XmlElement,
  push: (severity: TallyIssue["severity"], code: string, message: string) => void,
): TallyEntryPreview[] {
  const entries: TallyEntryPreview[] = [];

  for (const line of voucher.children) {
    if (line.name !== "ALLLEDGERENTRIES.LIST" && line.name !== "LEDGERENTRIES.LIST") continue;

    const ledgerName = (textOf(line, "LEDGERNAME") ?? "").trim();
    if (!ledgerName) {
      push("error", "tally.ledger-name", "ledger entry has no LEDGERNAME");
      continue;
    }

    const amountText = textOf(line, "AMOUNT");
    if (amountText === null) {
      push("error", "tally.amount", `ledger entry "${ledgerName}" has no AMOUNT`);
      continue;
    }

    let amount: Paise;
    try {
      amount = parseRupees(amountText);
    } catch {
      push("error", "tally.amount", `ledger entry "${ledgerName}" has invalid amount "${amountText}"`);
      continue;
    }

    const deemed = textOf(line, "ISDEEMEDPOSITIVE");
    const debit = deemed === null ? amount < 0 : isYes(deemed);
    const paise = Math.abs(amount);
    entries.push({ ledgerName, dr: debit ? paise : 0, cr: debit ? 0 : paise });
  }

  return entries;
}

/**
 * Ek hi loop teeno master types ke liye: sirf naam, duplicate aur rejection reasons.
 * Issues sirf master ke andar rehte hain (voucher ki tarah) — summary.issues me dobara nahi,
 * warna print/consume karte waqt wahi issue do baar aata hai.
 */
function previewMasters(elements: XmlElement[], noun: string): TallyMasterPreview[] {
  const seen = new Set<string>();
  const previews: TallyMasterPreview[] = [];

  for (const element of elements) {
    const name = masterName(element);
    const local: TallyIssue[] = [];

    if (!name) {
      local.push({
        severity: "error",
        code: "tally.master-name",
        message: `${noun} has no NAME`,
        entityType: noun,
        entityName: `(unnamed ${noun})`,
      });
    } else if (seen.has(name.toLowerCase())) {
      local.push({
        severity: "error",
        code: "tally.duplicate",
        message: `${noun} "${name}" appears more than once`,
        entityType: noun,
        entityName: name,
      });
    } else {
      seen.add(name.toLowerCase());
    }

    previews.push({
      status: local.some((issue) => issue.severity === "error") ? "rejected" : "ready",
      name: name ?? "",
      issues: local,
    });
  }

  return previews;
}

/**
 * Ek traversal me entities aur unsupported tags dono. Sirf TALLYMESSAGE ke direct children hi
 * entities maane jate hain — yahi shape observed import envelope me hai.
 */
function collectEntities(root: XmlElement): { entities: XmlElement[]; unsupportedTags: string[] } {
  const entities: XmlElement[] = [];
  const unsupported = new Set<string>();

  const visit = (element: XmlElement, parent: string | null): void => {
    if (parent === "TALLYMESSAGE") {
      if (ENTITY_NAMES.has(element.name)) entities.push(element);
      else unsupported.add(element.name);
    }
    for (const child of element.children) visit(child, element.name);
  };
  visit(root, null);

  return { entities, unsupportedTags: [...unsupported].sort() };
}

function findFirst(node: XmlElement, name: string): XmlElement | null {
  if (node.name === name) return node;
  for (const child of node.children) {
    const match = findFirst(child, name);
    if (match !== null) return match;
  }
  return null;
}

function textOf(element: XmlElement, name: string): string | null {
  const child = element.children.find((candidate) => candidate.name === name);
  return child ? child.text : null;
}

function masterName(element: XmlElement): string | null {
  const attribute = element.attributes.NAME?.trim();
  if (attribute) return attribute;
  const text = textOf(element, "NAME")?.trim();
  return text || null;
}

function companyName(element: XmlElement): string | null {
  const remote = findFirst(element, "REMOTECMPNAME")?.text.trim();
  if (remote) return remote;
  return masterName(element);
}

function parseTallyDate(value: string | null): string | null {
  if (value === null) return null;
  const trimmed = value.trim();
  if (!/^\d{8}$/.test(trimmed)) return null;
  const iso = `${trimmed.slice(0, 4)}-${trimmed.slice(4, 6)}-${trimmed.slice(6, 8)}`;
  const parsed = new Date(`${iso}T00:00:00.000Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== iso) return null;
  return iso;
}

function isYes(value: string | null): boolean {
  return value !== null && /^yes$/i.test(value.trim());
}

function normalizeType(value: string): string {
  return value.toLowerCase().replace(/[^a-z]/g, "");
}

function unique(values: string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const value of values) {
    const key = value.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(value);
  }
  return out;
}

function countStatuses(items: { status: "ready" | "rejected" }[]): TallyCounts {
  const ready = items.filter((item) => item.status === "ready").length;
  return { total: items.length, ready, rejected: items.length - ready };
}
