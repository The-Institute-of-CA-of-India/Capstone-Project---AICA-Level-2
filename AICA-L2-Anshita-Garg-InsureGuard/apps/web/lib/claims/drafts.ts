/**
 * Draft claims: made by the n8n incident intake workflow from incident report
 * emails, not yet notified to insurers. Pure functions, no I/O.
 *
 * A draft has status 'draft', no intimation date, reserve 0 and the first
 * estimate in estimated_loss. notification_deadline = date of loss +
 * notification days of the matched policy. "Mark as intimated" turns a draft
 * into an ordinary claim (status 'intimated') with its intimation date, final
 * claim number and opening reserve.
 */

import { fyOf } from "../fy";

export type DraftAiItem = {
  value: unknown;
  sourceText: string;
  page: number;
  check: string | null;
  asWritten: string | null;
};

export type DraftRecord = {
  id: string;
  claimNo: string;
  policyId: string;
  policyNo: string;
  className: string;
  insured: string;
  dateOfLoss: string;
  cause: string | null;
  location: string | null;
  description: string | null;
  estimatedLoss: number | null;
  notificationDays: number | null;
  notificationBasis: string | null;
  notificationDeadline: string | null;
  createdAt: string;
  ai: Record<string, DraftAiItem>;
};

export type DraftUrgency = "overdue" | "urgent" | "soon" | "ok" | "unknown";

export type DraftRow = DraftRecord & {
  /** Days from the as-at date to the deadline; negative when passed. */
  daysLeft: number | null;
  urgency: DraftUrgency;
  /** Next free number in the register's style, e.g. CLM/2025-26/OFF/007. */
  suggestedClaimNo: string;
};

/** Deadline within this many days = urgent. */
export const URGENT_DAYS = 3;
/** Deadline within this many days = soon. */
export const SOON_DAYS = 7;
export const CLAIM_NO_MAX = 40;
/** Largest opening reserve accepted, in crore (a typing-error guard). */
export const MAX_RESERVE_CRORE = 1_00_000;

/** Labels for the AI items, in display order. */
export const AI_FIELDS: { key: string; label: string }[] = [
  { key: "date_of_loss", label: "Date of loss" },
  { key: "location", label: "Location" },
  { key: "cause", label: "Cause" },
  { key: "description", label: "Description" },
  { key: "estimated_loss", label: "Estimated loss" },
  { key: "policy_reference", label: "Policy quoted" },
];

const ISO = /^\d{4}-\d{2}-\d{2}$/;
const toUtc = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};
export const isIsoDate = (s: unknown): s is string =>
  typeof s === "string" && ISO.test(s) && new Date(toUtc(s)).toISOString().slice(0, 10) === s;
const daysBetween = (from: string, to: string) => Math.round((toUtc(to) - toUtc(from)) / 86_400_000);

export function draftUrgency(daysLeft: number | null): DraftUrgency {
  if (daysLeft === null) return "unknown";
  if (daysLeft < 0) return "overdue";
  if (daysLeft <= URGENT_DAYS) return "urgent";
  if (daysLeft <= SOON_DAYS) return "soon";
  return "ok";
}

/** Policy class code from a policy number: "IG/OFF/2025-26/0001" → "OFF". */
export function classCode(policyNo: string): string {
  const part = policyNo.split("/")[1];
  return part && /^[A-Z0-9]{1,8}$/i.test(part) ? part.toUpperCase() : "GEN";
}

/**
 * Next free claim number in the register's style CLM/<FY>/<class>/<nnn>, where
 * FY is the financial year of the date of loss without the "FY" prefix.
 */
export function suggestClaimNo(policyNo: string, dateOfLoss: string, taken: Set<string> | string[]): string {
  const prefix = `CLM/${fyOf(dateOfLoss).slice(2)}/${classCode(policyNo)}/`;
  let max = 0;
  const used = new Set<string>();
  for (const no of Array.from(taken)) {
    used.add(no);
    if (no.startsWith(prefix)) {
      const n = Number(no.slice(prefix.length));
      if (Number.isInteger(n) && n > max) max = n;
    }
  }
  let next = max + 1;
  while (used.has(`${prefix}${String(next).padStart(3, "0")}`)) next += 1;
  return `${prefix}${String(next).padStart(3, "0")}`;
}

/**
 * Rows for the drafts list, most urgent first (no deadline last). Each draft
 * gets its own suggested number; two drafts for the same class and FY get
 * consecutive numbers.
 */
export function buildDraftRows(drafts: DraftRecord[], asOf: string, takenClaimNos: string[]): DraftRow[] {
  const taken = new Set(takenClaimNos);
  const rows = drafts.map((d) => {
    const daysLeft = d.notificationDeadline && isIsoDate(d.notificationDeadline) ? daysBetween(asOf, d.notificationDeadline) : null;
    return { ...d, daysLeft, urgency: draftUrgency(daysLeft), suggestedClaimNo: "" };
  });
  rows.sort((a, b) => (a.daysLeft ?? Infinity) - (b.daysLeft ?? Infinity) || a.dateOfLoss.localeCompare(b.dateOfLoss) || a.claimNo.localeCompare(b.claimNo));
  for (const r of rows) {
    r.suggestedClaimNo = suggestClaimNo(r.policyNo, r.dateOfLoss, taken);
    taken.add(r.suggestedClaimNo);
  }
  return rows;
}

/** claims.ai_extraction → typed items; anything malformed is skipped. */
export function parseAiExtraction(raw: unknown): Record<string, DraftAiItem> {
  const out: Record<string, DraftAiItem> = {};
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
  for (const [key, v] of Object.entries(raw as Record<string, unknown>)) {
    if (!v || typeof v !== "object") continue;
    const item = v as Record<string, unknown>;
    if (typeof item.source_clause !== "string" || !item.source_clause.trim()) continue;
    out[key] = {
      value: item.value ?? null,
      sourceText: item.source_clause,
      page: typeof item.page === "number" ? item.page : 1,
      check: typeof item.provenance_check === "string" ? item.provenance_check : null,
      asWritten: typeof item.as_written === "string" ? item.as_written : null,
    };
  }
  return out;
}

// ---------------------------------------------------------------------------
// "Mark as intimated" input checks (used by the form and the server action)
// ---------------------------------------------------------------------------

export type IntimateInput = {
  claimId: string;
  claimNo: string;
  intimationDate: string;
  /** Opening reserve in crore, as typed. */
  reserveCrore: string;
};

export type IntimateChecked =
  | { ok: true; claimNo: string; intimationDate: string; reserveRupees: number }
  | { ok: false; field: "claimNo" | "intimationDate" | "reserveCrore" | "claimId"; error: string };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const CLAIM_NO = /^[A-Za-z0-9][A-Za-z0-9/._-]*$/;

/**
 * Checks the form. dateOfLoss is the draft's; today is the real date in India
 * (an intimation cannot be in the future, whatever as-at date the page uses).
 */
export function checkIntimation(input: IntimateInput, dateOfLoss: string, today: string): IntimateChecked {
  if (!input || typeof input.claimId !== "string" || !UUID.test(input.claimId)) {
    return { ok: false, field: "claimId", error: "Unknown draft claim." };
  }
  const claimNo = String(input.claimNo ?? "").trim();
  if (!claimNo) return { ok: false, field: "claimNo", error: "Enter the claim number." };
  if (claimNo.length > CLAIM_NO_MAX) return { ok: false, field: "claimNo", error: `Use at most ${CLAIM_NO_MAX} characters.` };
  if (!CLAIM_NO.test(claimNo)) return { ok: false, field: "claimNo", error: "Use letters, digits and / . _ - only." };
  if (claimNo.toUpperCase().startsWith("DRAFT")) return { ok: false, field: "claimNo", error: "Give the claim its final number, not the draft one." };

  const date = String(input.intimationDate ?? "").trim();
  if (!isIsoDate(date)) return { ok: false, field: "intimationDate", error: "Enter a valid date." };
  if (date < dateOfLoss) return { ok: false, field: "intimationDate", error: "The intimation date cannot be before the date of loss." };
  if (date > today) return { ok: false, field: "intimationDate", error: "The intimation date cannot be in the future." };

  const text = String(input.reserveCrore ?? "").trim().replace(/,/g, "");
  if (!/^\d+(\.\d{1,7})?$/.test(text)) return { ok: false, field: "reserveCrore", error: "Enter the reserve in crore, e.g. 6.5 (0 if not known yet)." };
  const crore = Number(text);
  if (crore > MAX_RESERVE_CRORE) return { ok: false, field: "reserveCrore", error: "That reserve looks too large. Check the figure (it is in crore)." };
  return { ok: true, claimNo, intimationDate: date, reserveRupees: Math.round(crore * 10_000_000) };
}

/** Rupees → crore text for the reserve box (no grouping, up to 2 decimals). */
export function croreInput(rupees: number | null): string {
  if (rupees === null || !Number.isFinite(rupees)) return "0";
  return String(Math.round((rupees / 10_000_000) * 100) / 100);
}
