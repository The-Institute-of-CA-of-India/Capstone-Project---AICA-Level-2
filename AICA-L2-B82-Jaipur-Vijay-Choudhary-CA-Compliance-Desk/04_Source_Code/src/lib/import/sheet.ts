/** Recognising the tabs, heading rows and cell formats of the old Sheet. */
import { daysInMonth, isoDate, type IsoDate } from "../dates";

export const TABS = [
  "clintes",
  "GST",
  "PF",
  "ESI",
  "TDS",
  "ROC",
  "Accounting",
  "Payment Reminder",
  "Calendar",
] as const;
export type Tab = (typeof TABS)[number];

export const normalise = (value: string) => value.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** "clinte master - Payment Reminder.csv" -> "Payment Reminder" */
export function tabOfFile(filename: string): Tab | null {
  const name = normalise(filename.replace(/\.csv$/i, "").split(" - ").at(-1) ?? "");
  if (name === "clients") return "clintes";
  return TABS.find((t) => normalise(t) === name) ?? null;
}

export type Mapping = {
  /** Tabs to leave out. Leaving out "clintes" lets every other tab add clients. */
  ignoreTabs?: Tab[];
  /** Name as written in some tab -> name as written in the clintes tab. */
  aliases?: Record<string, string>;
  /** 1-based heading row, if it cannot be found. */
  headerRow?: Partial<Record<Tab, number>>;
  /** Field or compliance code -> exact heading text. */
  columns?: Partial<Record<Tab, Record<string, string>>>;
  /** What a month name in a status cell means. Unset: leave pending and report. */
  monthNameMeans?: "filed" | "pending";
};

const FIELDS = {
  firm: ["firmname", "nameoffirm", "firm", "clientname", "nameofclient", "client", "clintename", "clinte", "partyname", "tradename", "name"],
  proprietor: ["proprietorname", "proprietor", "propritorname", "propritor", "propreitorname", "propreitor", "proprietername", "ownername", "owner"],
  type: ["type", "clienttype"],
  mobile: ["mobile", "mobileno", "mobilenumber", "whatsapp", "whatsappno", "whatsappnumber", "phone", "phoneno", "contact", "contactno"],
  email: ["email", "emailid"],
  gstin: ["gstin", "gstno", "gstnumber", "gstinno"],
  pan: ["pan", "panno", "pannumber"],
  scheme: ["scheme", "gstscheme"],
  enrol: ["enrolmonth", "enrollmonth", "enrolmentmonth", "enrollmentmonth", "enrol"],
  billDate: ["billdate"],
  billAmount: ["currentbillamount", "currentbill", "billamount"],
  receipt: ["receiptamount", "receipt", "received"],
  opening: ["openingbalance", "opening"],
  netDue: ["netdue", "netdueamount", "netbalance", "balancedue"],
} as const;
export type Field = keyof typeof FIELDS;

/** Columns whose values the ordinary import must never read. */
export const isSecretHeading = (heading: string) =>
  /pass|pwd|userid|username|^user|loginid|login|otp|mpin|secret|securityanswer|apiuser|apikey/.test(
    normalise(heading),
  );

export type Sheet = {
  tab: Tab;
  headings: string[];
  rows: { line: number; cells: string[] }[];
};

/**
 * Finds the heading row: the first of the top rows with a firm-name heading.
 * Returns null rather than guess, so data is never mistaken for headings.
 */
export function readSheet(tab: Tab, grid: string[][], mapping: Mapping = {}): Sheet | null {
  const wanted = mapping.columns?.[tab]?.firm;
  const isFirm = (cell: string) =>
    wanted ? cell.trim() === wanted : (FIELDS.firm as readonly string[]).includes(normalise(cell));
  const at = mapping.headerRow?.[tab]
    ? mapping.headerRow[tab]! - 1
    : grid.slice(0, 10).findIndex((row) => row.some(isFirm));
  if (at < 0 || !grid[at]) return null;
  return {
    tab,
    headings: grid[at].map((h) => h.trim()),
    rows: grid
      .slice(at + 1)
      .map((cells, i) => ({ line: at + i + 2, cells: cells.map((c) => c.trim()) }))
      .filter((r) => r.cells.some(Boolean)),
  };
}

export function column(sheet: Sheet, field: Field, mapping: Mapping = {}): number {
  const wanted = mapping.columns?.[sheet.tab]?.[field];
  if (wanted) return sheet.headings.indexOf(wanted);
  for (const name of FIELDS[field]) {
    const index = sheet.headings.findIndex((h) => normalise(h) === name);
    if (index >= 0) return index;
  }
  return -1;
}

/** Which headings hold the filing status for each compliance on a tab. */
const STATUS: Partial<Record<Tab, Record<string, string[]>>> = {
  GST: { GSTR1: ["gstr1"], GSTR3B: ["gstr3b", "3b"] },
  TDS: { TDS_PAYMENT: ["payment"], TDS_RETURN: ["return"] },
  PF: { PF: ["pfreturn", "status", "pf"] },
  ESI: { ESI: ["esireturn", "status", "esi"] },
  ROC: { ROC: ["rocstatus", "status", "roc"] },
  Accounting: { ACCOUNTING: ["status", "accounting"] },
};

export function statusColumns(sheet: Sheet, mapping: Mapping = {}): { code: string; index: number }[] {
  const usable = (h: string) => !isSecretHeading(h) && !/message|msg|link|date|day|mobile|amount/.test(normalise(h));
  return Object.entries(STATUS[sheet.tab] ?? {}).flatMap(([code, names]) => {
    const wanted = mapping.columns?.[sheet.tab]?.[code];
    if (wanted) {
      const index = sheet.headings.indexOf(wanted);
      return index >= 0 ? [{ code, index }] : [];
    }
    for (const name of names) {
      const index = sheet.headings.findIndex((h) => {
        const n = normalise(h);
        // Short words must match exactly; "payment"/"gstr1" may sit inside a longer heading.
        return usable(h) && (name.length > 4 || name === "3b" ? n.includes(name) : n === name || n === `${name}status`);
      });
      if (index >= 0) return [{ code, index }];
    }
    return [];
  });
}

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const monthNumber = (word: string) =>
  /^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*$/i.test(word)
    ? MONTHS.indexOf(word.slice(0, 3).toLowerCase()) + 1
    : 0;
const fullYear = (y: string) => (y.length === 2 ? 2000 + Number(y) : Number(y));

/** Indian order (day first). Returns null for anything that is not a real date. */
export function parseDate(value: string): IsoDate | null {
  const v = value.trim();
  let y: number, m: number, d: number;
  let match: RegExpMatchArray | null;
  if ((match = v.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/))) [y, m, d] = [+match[1], +match[2], +match[3]];
  else if ((match = v.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})$/)))
    [y, m, d] = [fullYear(match[3]), +match[2], +match[1]];
  else if ((match = v.match(/^(\d{1,2})[ -]([a-z]+)[ ,-]+(\d{2}|\d{4})$/i)))
    [y, m, d] = [fullYear(match[3]), monthNumber(match[2]), +match[1]];
  else return null;
  return m >= 1 && m <= 12 && d >= 1 && d <= daysInMonth(y, m) ? isoDate(y, m, d) : null;
}

/** "April 2025", "Apr-25", "04/2025" or a full date -> first of that month. */
export function parseMonth(value: string): IsoDate | null {
  const v = value.trim();
  const named = v.match(/^([a-z]+)[ ,'/-]*(\d{2}|\d{4})$/i);
  if (named && monthNumber(named[1])) return isoDate(fullYear(named[2]), monthNumber(named[1]), 1);
  const numbered = v.match(/^(\d{1,2})[/-](\d{4})$/);
  if (numbered && +numbered[1] >= 1 && +numbered[1] <= 12) return isoDate(+numbered[2], +numbered[1], 1);
  const date = parseDate(v);
  return date ? `${date.slice(0, 7)}-01` : null;
}

/** "₹ 1,500.50" -> 1500.5. Blank or "-" -> null. Anything else -> NaN. */
export function parseMoney(value: string): number | null {
  const v = value.replace(/₹|rs\.?|inr|\/-|[,\s]/gi, "");
  if (v === "" || v === "-") return null;
  const bracketed = v.match(/^\((.*)\)$/);
  const text = bracketed ? `-${bracketed[1]}` : v;
  return /^-?\d+(\.\d+)?$/.test(text) ? Math.round(Number(text) * 100) / 100 : NaN;
}

/** "November", "Nov-26", "Nov 2026" -> the month, and the year if one is written. */
export function monthOf(value: string): { month: number; year: number | null } | null {
  const match = value.trim().match(/^([a-z]+)(?:[ '/-]*(\d{2}|\d{4}))?$/i);
  const month = match ? monthNumber(match[1]) : 0;
  return month ? { month, year: match![2] ? fullYear(match![2]) : null } : null;
}

export function parseStatus(value: string, mapping: Mapping = {}): "filed" | "pending" | "month" | "unknown" | null {
  const v = value.trim().toLowerCase();
  if (!v) return null;
  if (/^(done|filed|complete|completed)$/.test(v)) return "filed";
  if (v.startsWith("pending") || v.startsWith("due")) return "pending";
  if (monthNumber(v.split(/[ '/-]/)[0])) return mapping.monthNameMeans ?? "month";
  return "unknown";
}
