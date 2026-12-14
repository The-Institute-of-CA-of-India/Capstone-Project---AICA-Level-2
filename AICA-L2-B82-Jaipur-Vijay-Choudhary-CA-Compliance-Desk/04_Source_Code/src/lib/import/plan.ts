/**
 * Turns the tabs into what should be created, plus a report. No database and no
 * passwords: secret columns are never looked at here.
 */
import { addMonths, type IsoDate, isoDate,monthName, parts, startOfMonth, todayInIndia } from "../dates";
import { periodStartOf } from "../due-dates";
import { normalisePhone } from "../phone";
import {
  column,
  type Field,
  type Mapping,
  monthOf,
  normalise,
  parseDate,
  parseMoney,
  parseMonth,
  parseStatus,
  type Sheet,
  statusColumns,
} from "./sheet";

export type PlannedClient = {
  key: string;
  firm_name: string;
  proprietor_name: string;
  type: string | null;
  mobile: string | null;
  email: string | null;
  gstin: string | null;
  pan: string | null;
  gst_scheme: string | null;
  enrol_month: IsoDate | null;
  roc: { due_day: number; due_month: number } | null;
};
/** `upto`: every return for a period ending in or before this month is filed. */
export type PlannedFiled = { key: string; code: string; upto?: IsoDate };
const QUARTERLY: Record<string, string> = { GSTR1: "GSTR1_Q", GSTR3B: "GSTR3B_Q" };

/** The newest period that was already due before this month, so it is not tracked. */
function lastUntracked(today: IsoDate, quarterly: boolean): IsoDate {
  const month = startOfMonth(today);
  return quarterly ? addMonths(periodStartOf(addMonths(month, -1), "quarterly"), -1) : addMonths(month, -2);
}
/** A client listed on a compliance tab gets that compliance. */
const APPLIES: Record<string, string[]> = {
  GST: ["GSTR1", "GSTR3B"],
  TDS: ["TDS_PAYMENT", "TDS_RETURN"],
  PF: ["PF"],
  ESI: ["ESI"],
  ROC: ["ROC"],
  Accounting: ["ACCOUNTING"],
};

export type PlannedPayment = { key: string; monthly_fee: number | null; net_due: number; bill_date: IsoDate | null; bill_amount: number | null };

export type ImportPlan = {
  clients: PlannedClient[];
  filed: PlannedFiled[];
  applies: PlannedFiled[];
  payments: PlannedPayment[];
  rowsRead: Record<string, number>;
  notes: { tab: string; line: number; problem: string }[];
};

export function firmKey(name: string, mapping: Mapping = {}): string {
  const key = (n: string) => normalise(n.replace(/^\s*m\/s\.?\s*/i, ""));
  const alias = Object.entries(mapping.aliases ?? {}).find(([from]) => key(from) === key(name));
  return key(alias ? alias[1] : name);
}

/** Edit distance, to suggest a likely spelling. Never used to merge. */
function distance(a: string, b: string) {
  let previous = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const current = [i];
    for (let j = 1; j <= b.length; j++) {
      current[j] = Math.min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    previous = current;
  }
  return previous[b.length];
}

const GSTIN = /^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]{3}$/;
const PAN = /^[A-Z]{5}\d{4}[A-Z]$/;

export function planImport(sheets: Sheet[], mapping: Mapping = {}, today: IsoDate = todayInIndia()): ImportPlan {
  const clients = new Map<string, PlannedClient>();
  const filed = new Map<string, PlannedFiled>();
  const applies = new Map<string, PlannedFiled>();
  const payments = new Map<string, PlannedPayment>();
  const notes: ImportPlan["notes"] = [];
  const rowsRead: Record<string, number> = {};

  // The client list comes from clintes and Calendar; other tabs only add to it.
  const rank = (s: Sheet) => (s.tab === "clintes" ? 0 : s.tab === "Calendar" ? 1 : 2);
  const ordered = [...sheets].sort((a, b) => rank(a) - rank(b));
  const masterIgnored = mapping.ignoreTabs?.includes("clintes") ?? false;
  const hasMaster = ordered.some((s) => rank(s) < 2);

  for (const sheet of ordered) {
    rowsRead[sheet.tab] = sheet.rows.length;
    const at = (field: Field) => column(sheet, field, mapping);
    const index = Object.fromEntries(
      (["firm", "proprietor", "type", "mobile", "email", "gstin", "pan", "scheme", "enrol", "billDate", "billAmount", "receipt", "opening", "netDue"] as Field[]).map(
        (f) => [f, at(f)],
      ),
    ) as Record<Field, number>;
    if (index.firm < 0) {
      notes.push({ tab: sheet.tab, line: 0, problem: "No firm-name column; tab skipped" });
      continue;
    }
    // Beside a firm-name column, a plain "NAME" column holds the person.
    const nameColumn = sheet.headings.findIndex((h) => normalise(h) === "name");
    if (index.proprietor < 0 && nameColumn !== index.firm) index.proprietor = nameColumn;
    const personNamed = nameColumn === index.firm;
    const statuses = statusColumns(sheet, mapping);
    const rocDate = sheet.headings.findIndex((h) => /roc.*date|rocdue/.test(normalise(h)));
    const seen = new Set<string>();

    for (const { line, cells } of sheet.rows) {
      const note = (problem: string) => notes.push({ tab: sheet.tab, line, problem });
      const get = (i: number) => (i >= 0 ? (cells[i] ?? "") : "");
      const firm = get(index.firm);
      if (!firm) {
        note("Blank firm name; row skipped");
        continue;
      }
      const key = firmKey(firm, mapping);
      if (seen.has(key)) {
        note(`Duplicate firm name "${firm}"; row skipped`);
        continue;
      }
      seen.add(key);

      let client = clients.get(key);
      if (!client) {
        // Without clintes, only a tab that names firms may add clients.
        if (hasMaster && rank(sheet) === 2 && (!masterIgnored || personNamed)) {
          const near = [...clients.values()].find((c) => distance(c.key, key) <= 3);
          const hint = near ? ` (did you mean "${near.firm_name}"?)` : "";
          note(
            masterIgnored
              ? `"${firm}" is a person's name; add a NAME OF FIRM column to this tab; row skipped${hint}`
              : `"${firm}" is not in the clintes or Calendar tab; row skipped${hint}`,
          );
          continue;
        }
        if (masterIgnored) {
          const near = [...clients.values()].find((c) => distance(c.key, key) <= 2);
          if (near) note(`"${firm}" looks like "${near.firm_name}"; check they are not the same client`);
        }
        client = { key, firm_name: firm, proprietor_name: "", type: null, mobile: null, email: null, gstin: null, pan: null, gst_scheme: null, enrol_month: null, roc: null };
        clients.set(key, client);
      }

      client.proprietor_name ||= get(index.proprietor);
      client.type ||= get(index.type) || null;
      client.email ||= /^\S+@\S+\.\S+$/.test(get(index.email)) ? get(index.email) : null;
      const scheme = get(index.scheme).toUpperCase();
      const quarterly = scheme.startsWith("QRMP");
      const closed = sheet.tab === "GST" && scheme === "CLOSED";
      client.gst_scheme ||= (quarterly ? "QRMP" : get(index.scheme)) || null;
      const codeFor = (code: string) => (quarterly ? (QUARTERLY[code] ?? code) : code);

      for (const [field, pattern, label] of [["gstin", GSTIN, "GSTIN"], ["pan", PAN, "PAN"]] as const) {
        const value = get(index[field]).toUpperCase().replace(/\s/g, "");
        if (!value) continue;
        if (pattern.test(value)) client[field] ||= value;
        else note(`${label} for "${firm}" is not in the right format; left blank`);
      }

      const mobile = get(index.mobile);
      if (mobile && !client.mobile) {
        const numbers = mobile.split(/[,/;&]| or /i).map(normalisePhone).filter(Boolean) as string[];
        const whole = normalisePhone(mobile);
        client.mobile = whole ?? numbers[0] ?? null;
        if (!client.mobile) note(`Bad phone number for "${firm}"; left blank`);
        else if (!whole && mobile.split(/[,/;&]| or /i).length > 1) note(`"${firm}" has several numbers; only the first was kept`);
      }

      const enrol = get(index.enrol);
      if (enrol && !client.enrol_month) {
        client.enrol_month = parseMonth(enrol);
        if (!client.enrol_month) note(`Enrol month for "${firm}" not understood; left blank`);
      }

      if (rocDate >= 0 && get(rocDate)) {
        const date = parseDate(get(rocDate));
        if (date) client.roc = { due_month: Number(date.slice(5, 7)), due_day: Number(date.slice(8)) };
        else note(`ROC date for "${firm}" not understood; set it in the app`);
      }

      if (closed) note(`GST for "${firm}" is marked closed; no GST returns switched on`);

      for (const base of closed ? [] : (APPLIES[sheet.tab] ?? [])) {
        const code = codeFor(base);
        applies.set(`${key}|${code}`, { key, code });
      }

      for (const { code: base, index: i } of closed ? [] : statuses) {
        const code = codeFor(base);
        const month = monthOf(get(i));
        if (month && mapping.monthNameMeans === "filed") {
          // The newest such month that is not in the future.
          const { year, month: now } = parts(today);
          const upto = isoDate(month.year ?? (month.month <= now ? year : year - 1), month.month, 1);
          filed.set(`${key}|${code}`, { key, code, upto });
          if (upto < lastUntracked(today, code !== base)) {
            const { year: y, month: m } = parts(upto);
            note(`${code} for "${firm}" filed only up to ${monthName(m)} ${y}; earlier returns are not tracked (check them)`);
          }
          continue;
        }
        const status = parseStatus(get(i), mapping);
        if (status === "filed") filed.set(`${key}|${code}`, { key, code });
        else if (status === "month") note(`${code} for "${firm}" holds a month name; left pending (check it)`);
        else if (status === "unknown") note(`${code} status for "${firm}" not understood; left pending`);
      }

      if (sheet.tab === "Payment Reminder") {
        const money = (field: Field) => {
          const value = parseMoney(get(index[field]));
          if (value === null || !Number.isNaN(value)) return value;
          note(`Amount in "${sheet.headings[index[field]]}" for "${firm}" is not a number`);
          return null;
        };
        const [bill, receipt, opening, net] = [money("billAmount"), money("receipt"), money("opening"), money("netDue")];
        const computed = (opening ?? 0) + (bill ?? 0) - (receipt ?? 0);
        const due = net ?? computed;
        if (net !== null && [opening, bill, receipt].some((v) => v !== null) && Math.abs(net - computed) > 0.005) {
          note(`"${firm}": net due ${net} differs from opening + bill - receipt (${computed}); net due was used`);
        }
        payments.set(key, {
          key,
          monthly_fee: bill !== null && bill > 0 ? bill : null,
          net_due: Math.round(due * 100) / 100,
          bill_date: parseDate(get(index.billDate)),
          bill_amount: bill !== null && bill > 0 ? bill : null,
        });
      }
    }
  }

  return { clients: [...clients.values()], filed: [...filed.values()], applies: [...applies.values()], payments: [...payments.values()], rowsRead, notes };
}

/**
 * Ledger rows that reproduce the Sheet's net due. If this month's fee is already
 * in that figure it is entered as this month's bill, so it cannot be billed twice.
 */
export function openingEntries(payment: PlannedPayment, today: IsoDate) {
  const month = `${today.slice(0, 7)}-01`;
  const billedThisMonth =
    payment.bill_amount !== null && payment.bill_date !== null && payment.bill_date >= month && payment.bill_date <= today;
  const opening = Math.round((payment.net_due - (billedThisMonth ? payment.bill_amount! : 0)) * 100) / 100;
  return [
    ...(opening ? [{ kind: "opening" as const, bill_date: month, amount: opening, period_start: null, description: "From the old Sheet" }] : []),
    ...(billedThisMonth
      ? [{ kind: "fee" as const, bill_date: payment.bill_date!, amount: payment.bill_amount!, period_start: month, description: "Fee (from the old Sheet)" }]
      : []),
  ];
}
