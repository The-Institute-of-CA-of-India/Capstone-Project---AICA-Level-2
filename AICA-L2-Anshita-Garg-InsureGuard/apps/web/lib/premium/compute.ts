/**
 * Pure calculations for the Premium page. No I/O, so it can be tested alone.
 * Money stays in whole INR rupees; components format it as crore.
 */

import { crore2, toCsvText } from "../csv";
import { parseFy } from "../fy";

export type PremiumRecord = {
  fy: string;
  className: string;
  policyNo: string;
  insured: string;
  premium: number;
  sumInsured: number | null;
  deductible: number | null;
  rateOnLine: number | null;
  tax: number | null;
};

export type PremiumFilters = {
  /** Selected classes; empty means all. */
  classes: string[];
  /** Selected financial years; empty means all. */
  fys: string[];
};

export type ClassSeries = { name: string; colorIndex: number };

export type YoyCell = { fy: string; prev: number | null; curr: number | null; change: number | null };

export type Cagr = {
  fromFy: string;
  toFy: string;
  years: number;
  premium: { from: number; to: number; rate: number | null };
  sumInsured: { from: number; to: number; rate: number | null };
};

export type PremiumView = {
  options: { classes: string[]; fys: string[] };
  selected: { classes: string[]; fys: string[] };
  /** Classes shown, ordered by premium (largest first), each with a stable colour slot. */
  series: ClassSeries[];
  rows: PremiumRecord[];
  /** Chart 1: one row per FY, a key per class (rupees). */
  stacked: Record<string, number | string>[];
  /** Chart 2: one row per FY, a key per class: weighted rate on line (fraction) or null. */
  rateOnLine: Record<string, number | string | null>[];
  /** Chart 2 tooltips: premium and sum insured per FY per class (rupees). */
  classTotals: Record<string, Record<string, { premium: number; sumInsured: number }>>;
  /** Chart 3: year-on-year premium change by class, plus a total row. */
  yoy: { name: string; cells: YoyCell[] }[];
  yoyTotal: YoyCell[];
  /** Chart 4: total sum insured and premium per FY (rupees). */
  combo: { fy: string; sumInsured: number; premium: number }[];
  /** Summary strip. Null when fewer than two FYs are selected. */
  cagr: Cagr | null;
};

const byFy = (a: string, b: string) => (parseFy(a) ?? 0) - (parseFy(b) ?? 0);

/** Compound annual growth rate between two values over `years` compounding periods. */
export function cagr(from: number, to: number, years: number): number | null {
  if (years <= 0 || from <= 0 || to < 0) return null;
  return Math.pow(to / from, 1 / years) - 1;
}

/** Keep only known values, so a crafted URL cannot inject arbitrary filters. */
export function normaliseFilters(
  raw: { classes?: string | string[]; fys?: string | string[] },
  options: { classes: string[]; fys: string[] },
): PremiumFilters {
  const list = (v?: string | string[]) => (v === undefined ? [] : Array.isArray(v) ? v : [v]);
  const classes = list(raw.classes).filter((c) => options.classes.includes(c));
  const fys = list(raw.fys).filter((f) => options.fys.includes(f));
  return {
    classes: classes.length === options.classes.length ? [] : Array.from(new Set(classes)),
    fys: fys.length === options.fys.length ? [] : Array.from(new Set(fys)).sort(byFy),
  };
}

export function premiumOptions(records: PremiumRecord[]): { classes: string[]; fys: string[] } {
  const fys = Array.from(new Set(records.map((r) => r.fy))).sort(byFy);
  const latest = fys.at(-1);
  const latestPremium = new Map<string, number>();
  for (const r of records) {
    if (r.fy === latest) latestPremium.set(r.className, (latestPremium.get(r.className) ?? 0) + r.premium);
  }
  const classes = Array.from(new Set(records.map((r) => r.className))).sort(
    (a, b) => (latestPremium.get(b) ?? 0) - (latestPremium.get(a) ?? 0) || a.localeCompare(b),
  );
  return { classes, fys };
}

/** Rows matching the filters (class and FY), sorted by FY then class then policy. */
export function filterRecords(records: PremiumRecord[], filters: PremiumFilters): PremiumRecord[] {
  return records
    .filter((r) => (filters.classes.length === 0 || filters.classes.includes(r.className)))
    .filter((r) => (filters.fys.length === 0 || filters.fys.includes(r.fy)))
    .sort((a, b) => byFy(a.fy, b.fy) || a.className.localeCompare(b.className) || a.policyNo.localeCompare(b.policyNo));
}

function sumBy<T>(rows: T[], f: (r: T) => number): number {
  return rows.reduce((acc, r) => acc + f(r), 0);
}

export function buildPremiumView(records: PremiumRecord[], filters: PremiumFilters): PremiumView {
  const options = premiumOptions(records);
  const classes = filters.classes.length ? options.classes.filter((c) => filters.classes.includes(c)) : options.classes;
  const fys = filters.fys.length ? options.fys.filter((f) => filters.fys.includes(f)) : options.fys;

  // Colour slots follow the full option order so a class keeps its colour when filtering.
  const series = classes.map((name) => ({ name, colorIndex: options.classes.indexOf(name) }));

  // Totals per class per FY over ALL years (YoY needs the year before the first selected FY).
  const totals = new Map<string, Map<string, { premium: number; sumInsured: number }>>();
  for (const r of records) {
    if (!classes.includes(r.className)) continue;
    const perFy = totals.get(r.className) ?? new Map();
    const t = perFy.get(r.fy) ?? { premium: 0, sumInsured: 0 };
    t.premium += r.premium;
    t.sumInsured += r.sumInsured ?? 0;
    perFy.set(r.fy, t);
    totals.set(r.className, perFy);
  }
  const total = (cls: string, fy: string) => totals.get(cls)?.get(fy);

  const stacked = fys.map((fy) => {
    const row: Record<string, number | string> = { fy };
    for (const c of classes) row[c] = total(c, fy)?.premium ?? 0;
    return row;
  });

  const rateOnLine = fys.map((fy) => {
    const row: Record<string, number | string | null> = { fy };
    for (const c of classes) {
      const t = total(c, fy);
      row[c] = t && t.sumInsured > 0 ? t.premium / t.sumInsured : null;
    }
    return row;
  });

  const classTotals: PremiumView["classTotals"] = {};
  for (const fy of fys) {
    classTotals[fy] = {};
    for (const c of classes) {
      const t = total(c, fy);
      if (t) classTotals[fy][c] = t;
    }
  }

  const prevFy = (fy: string) => {
    const i = options.fys.indexOf(fy);
    return i > 0 ? options.fys[i - 1] : null;
  };
  const yoyCell = (fy: string, value: (fy: string) => number | undefined): YoyCell => {
    const p = prevFy(fy);
    const curr = value(fy) ?? null;
    const prev = p ? (value(p) ?? null) : null;
    return { fy, prev, curr, change: prev && curr !== null ? (curr - prev) / prev : null };
  };
  const yoy = classes.map((name) => ({
    name,
    cells: fys.map((fy) => yoyCell(fy, (f) => total(name, f)?.premium)),
  }));
  const fyPremium = (fy: string) => {
    const has = classes.some((c) => total(c, fy));
    return has ? sumBy(classes, (c) => total(c, fy)?.premium ?? 0) : undefined;
  };
  const yoyTotal = fys.map((fy) => yoyCell(fy, fyPremium));

  const combo = fys.map((fy) => ({
    fy,
    sumInsured: sumBy(classes, (c) => total(c, fy)?.sumInsured ?? 0),
    premium: sumBy(classes, (c) => total(c, fy)?.premium ?? 0),
  }));

  let growth: Cagr | null = null;
  if (combo.length >= 2) {
    const first = combo[0];
    const last = combo[combo.length - 1];
    const years = (parseFy(last.fy) ?? 0) - (parseFy(first.fy) ?? 0);
    growth = {
      fromFy: first.fy,
      toFy: last.fy,
      years,
      premium: { from: first.premium, to: last.premium, rate: cagr(first.premium, last.premium, years) },
      sumInsured: {
        from: first.sumInsured,
        to: last.sumInsured,
        rate: cagr(first.sumInsured, last.sumInsured, years),
      },
    };
  }

  return {
    options,
    selected: { classes: filters.classes, fys: filters.fys },
    series,
    rows: filterRecords(records, { classes: filters.classes, fys: filters.fys }),
    stacked,
    rateOnLine,
    classTotals,
    yoy,
    yoyTotal,
    combo,
    cagr: growth,
  };
}

// ---------------------------------------------------------------------------
// CSV
// ---------------------------------------------------------------------------

const CSV_HEADER = [
  "financial_year",
  "policy_class",
  "policy_no",
  "insured_entity",
  "premium_inr",
  "premium_cr",
  "sum_insured_inr",
  "sum_insured_cr",
  "rate_on_line",
  "deductible_inr",
  "tax_inr",
];

export function toCsv(rows: PremiumRecord[]): string {
  return toCsvText(
    CSV_HEADER,
    rows.map((r) => [
      r.fy,
      r.className,
      r.policyNo,
      r.insured,
      r.premium,
      crore2(r.premium),
      r.sumInsured,
      crore2(r.sumInsured),
      r.rateOnLine,
      r.deductible,
      r.tax,
    ]),
  );
}
