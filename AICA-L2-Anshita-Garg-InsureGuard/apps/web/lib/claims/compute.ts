/**
 * Pure calculations for the Claims page. No I/O, so it can be tested alone.
 *
 * Money stays in whole INR rupees; components format it as crore.
 * Outstanding = max(reserve − paid, 0) because reserve is the total incurred
 * estimate; incurred = paid + outstanding (same as v_loss_ratio_by_year).
 */

import { crore2, toCsvText } from "../csv";
import { fyLabel, fyStartYear, parseFy } from "../fy";

// ---------------------------------------------------------------------------
// Inputs
// ---------------------------------------------------------------------------

export type ClaimRecord = {
  id: string;
  claimNo: string;
  className: string;
  policyNo: string;
  dateOfLoss: string;
  intimationDate: string;
  cause: string | null;
  location: string | null;
  status: string;
  surveyor: string | null;
  reserve: number;
  paid: number;
  closedDate: string | null;
};

export type PremiumByClass = { fy: string; className: string; premium: number };

export type ClaimsFilters = {
  /** Empty = all classes. */
  classes: string[];
  /** FY range of the date of loss; null = default (last 10 FYs). */
  from: string | null;
  to: string | null;
  /** Empty = all statuses. */
  statuses: string[];
};

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

/** Intimated more than this many days after the loss = delayed. */
export const DELAY_DAYS = 7;
export const DEFAULT_FY_SPAN = 10;
export const CAUSE_TOP_N = 12;
export const TOP_LOSSES = 10;

export const STATUSES = ["intimated", "under_survey", "open", "settled", "closed", "repudiated", "withdrawn"];
export const OPEN_STATUSES = ["intimated", "under_survey", "open"];
export const NIL_STATUSES = ["repudiated", "withdrawn"];

export const AGE_BUCKETS = [
  { label: "0–90 days", max: 90 },
  { label: "91–180 days", max: 180 },
  { label: "181–365 days", max: 365 },
  { label: "365+ days", max: Infinity },
] as const;

export function statusLabel(s: string): string {
  const t = s.replace(/_/g, " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const DAY_MS = 86_400_000;
const utc = (iso: string) => {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};
export const daysBetween = (from: string, to: string) => Math.round((utc(to) - utc(from)) / DAY_MS);

export const outstandingOf = (c: { reserve: number; paid: number }) => Math.max(c.reserve - c.paid, 0);
export const incurredOf = (c: { reserve: number; paid: number }) => c.paid + outstandingOf(c);
export const lossFy = (c: { dateOfLoss: string }) => fyLabel(fyStartYear(c.dateOfLoss));

const sumBy = <T,>(rows: T[], f: (r: T) => number) => rows.reduce((a, r) => a + f(r), 0);
const byFy = (a: string, b: string) => (parseFy(a) ?? 0) - (parseFy(b) ?? 0);

// ---------------------------------------------------------------------------
// Options and filters
// ---------------------------------------------------------------------------

export type ClaimsOptions = { classes: string[]; fys: string[]; statuses: string[] };

/**
 * Classes by total incurred (largest first), including classes that have
 * premium but no claims yet; every FY from the first loss to the as-at FY.
 */
export function claimsOptions(records: ClaimRecord[], asOf: string, premiums: PremiumByClass[] = []): ClaimsOptions {
  const inScope = records.filter((c) => c.dateOfLoss <= asOf);
  const totals = new Map<string, number>();
  for (const p of premiums) totals.set(p.className, totals.get(p.className) ?? 0);
  for (const c of inScope) totals.set(c.className, (totals.get(c.className) ?? 0) + incurredOf(c));
  const classes = Array.from(totals.keys()).sort((a, b) => totals.get(b)! - totals.get(a)! || a.localeCompare(b));

  const last = fyStartYear(asOf);
  const first = inScope.length ? Math.min(...inScope.map((c) => fyStartYear(c.dateOfLoss))) : last;
  const fys = Array.from({ length: last - first + 1 }, (_, i) => fyLabel(first + i));
  return { classes, fys, statuses: STATUSES };
}

/** Default range: the last 10 FYs (or all, if fewer). */
export function defaultRange(fys: string[]): { from: string; to: string } {
  return { from: fys[Math.max(0, fys.length - DEFAULT_FY_SPAN)], to: fys[fys.length - 1] };
}

/** Keep only known values; swap a reversed range; "all" and the default range become empty/null. */
export function normaliseClaimsFilters(
  raw: { classes?: string | string[]; from?: string | string[]; to?: string | string[]; statuses?: string | string[] },
  options: ClaimsOptions,
): ClaimsFilters {
  const list = (v?: string | string[]) => (v === undefined ? [] : Array.isArray(v) ? v : [v]);
  const one = (v?: string | string[]) => list(v)[0];
  const classes = Array.from(new Set(list(raw.classes).filter((c) => options.classes.includes(c))));
  const statuses = Array.from(new Set(list(raw.statuses).filter((s) => options.statuses.includes(s))));

  const def = options.fys.length ? defaultRange(options.fys) : { from: null, to: null };
  let from = options.fys.includes(one(raw.from) ?? "") ? one(raw.from)! : def.from;
  let to = options.fys.includes(one(raw.to) ?? "") ? one(raw.to)! : def.to;
  if (from && to && byFy(from, to) > 0) [from, to] = [to, from];
  const isDefault = from === def.from && to === def.to;

  return {
    classes: classes.length === options.classes.length ? [] : classes,
    from: isDefault ? null : from,
    to: isDefault ? null : to,
    statuses: statuses.length === options.statuses.length ? [] : statuses,
  };
}

/** The FYs inside the filter range. */
export function rangeFys(options: ClaimsOptions, filters: ClaimsFilters): string[] {
  if (!options.fys.length) return [];
  const def = defaultRange(options.fys);
  const from = filters.from ?? def.from;
  const to = filters.to ?? def.to;
  return options.fys.filter((fy) => byFy(fy, from) >= 0 && byFy(fy, to) <= 0);
}

// ---------------------------------------------------------------------------
// View
// ---------------------------------------------------------------------------

export type RegisterRow = {
  id: string;
  claimNo: string;
  className: string;
  policyNo: string;
  fy: string;
  dateOfLoss: string;
  intimationDate: string;
  daysToIntimate: number;
  delayed: boolean;
  cause: string;
  location: string;
  status: string;
  surveyor: string;
  paid: number;
  outstanding: number;
  incurred: number;
  closedDate: string | null;
};

export type ClaimsView = {
  options: ClaimsOptions;
  filters: ClaimsFilters;
  fys: string[];
  kpis: {
    count: number;
    incurred: number;
    paid: number;
    outstanding: number;
    openCount: number;
    delayedCount: number;
    largest: { claimNo: string; className: string; fy: string; incurred: number } | null;
  };
  paidOutstanding: { fy: string; paid: number; outstanding: number; count: number }[];
  byCause: { cause: string; incurred: number; count: number }[];
  topLosses: RegisterRow[];
  scatter: { fy: string; count: number; nonNilCount: number; avgSeverity: number | null; incurred: number }[];
  ageing: { label: string; count: number; outstanding: number; claims: string[] }[];
  lossRatio: { fy: string; premium: number; incurred: number; ratio: number }[];
  /** FYs in the range that have no premium, so no loss ratio. */
  noPremiumFys: string[];
  register: RegisterRow[];
};

export function toRegisterRow(c: ClaimRecord): RegisterRow {
  const days = daysBetween(c.dateOfLoss, c.intimationDate);
  return {
    id: c.id,
    claimNo: c.claimNo,
    className: c.className,
    policyNo: c.policyNo,
    fy: lossFy(c),
    dateOfLoss: c.dateOfLoss,
    intimationDate: c.intimationDate,
    daysToIntimate: days,
    delayed: days > DELAY_DAYS,
    cause: c.cause ?? "Not recorded",
    location: c.location ?? "",
    status: c.status,
    surveyor: c.surveyor ?? "",
    paid: c.paid,
    outstanding: outstandingOf(c),
    incurred: incurredOf(c),
    closedDate: c.closedDate,
  };
}

export function buildClaimsView(
  records: ClaimRecord[],
  premiums: PremiumByClass[],
  filters: ClaimsFilters,
  asOf: string,
): ClaimsView {
  const options = claimsOptions(records, asOf, premiums);
  const fys = rangeFys(options, filters);
  const classOk = (cls: string) => filters.classes.length === 0 || filters.classes.includes(cls);

  // Base set: class + FY range (used for the loss ratio, which needs every claim).
  const base = records.filter((c) => c.dateOfLoss <= asOf && classOk(c.className) && fys.includes(lossFy(c)));
  // Filtered set: base + status.
  const filtered = base.filter((c) => filters.statuses.length === 0 || filters.statuses.includes(c.status));
  const register = filtered
    .map(toRegisterRow)
    .sort((a, b) => b.dateOfLoss.localeCompare(a.dateOfLoss) || a.claimNo.localeCompare(b.claimNo));

  // 1. KPIs
  const largestRow = register.reduce<RegisterRow | null>(
    (best, r) => (!best || r.incurred > best.incurred || (r.incurred === best.incurred && r.claimNo < best.claimNo) ? r : best),
    null,
  );
  const kpis = {
    count: register.length,
    incurred: sumBy(register, (r) => r.incurred),
    paid: sumBy(register, (r) => r.paid),
    outstanding: sumBy(register, (r) => r.outstanding),
    openCount: register.filter((r) => OPEN_STATUSES.includes(r.status)).length,
    delayedCount: register.filter((r) => r.delayed).length,
    largest:
      largestRow && largestRow.incurred > 0
        ? { claimNo: largestRow.claimNo, className: largestRow.className, fy: largestRow.fy, incurred: largestRow.incurred }
        : null,
  };

  // 2. Paid and outstanding by FY of loss
  const paidOutstanding = fys.map((fy) => {
    const rows = register.filter((r) => r.fy === fy);
    return { fy, paid: sumBy(rows, (r) => r.paid), outstanding: sumBy(rows, (r) => r.outstanding), count: rows.length };
  });

  // 3. Incurred by cause (top N + Other)
  const causes = new Map<string, { incurred: number; count: number }>();
  for (const r of register) {
    const t = causes.get(r.cause) ?? { incurred: 0, count: 0 };
    t.incurred += r.incurred;
    t.count += 1;
    causes.set(r.cause, t);
  }
  const sortedCauses = Array.from(causes, ([cause, t]) => ({ cause, ...t })).sort(
    (a, b) => b.incurred - a.incurred || b.count - a.count || a.cause.localeCompare(b.cause),
  );
  const byCause = sortedCauses.slice(0, CAUSE_TOP_N);
  const rest = sortedCauses.slice(CAUSE_TOP_N);
  if (rest.length) {
    byCause.push({ cause: `Other (${rest.length} causes)`, incurred: sumBy(rest, (r) => r.incurred), count: sumBy(rest, (r) => r.count) });
  }

  // 4. Top losses
  const topLosses = [...register]
    .filter((r) => r.incurred > 0)
    .sort((a, b) => b.incurred - a.incurred || a.claimNo.localeCompare(b.claimNo))
    .slice(0, TOP_LOSSES);

  // 5. Frequency vs severity (average over non-nil claims)
  const scatter = fys.map((fy) => {
    const rows = register.filter((r) => r.fy === fy);
    const nonNil = rows.filter((r) => !NIL_STATUSES.includes(r.status));
    const nonNilIncurred = sumBy(nonNil, (r) => r.incurred);
    return {
      fy,
      count: rows.length,
      nonNilCount: nonNil.length,
      avgSeverity: nonNil.length ? nonNilIncurred / nonNil.length : null,
      incurred: sumBy(rows, (r) => r.incurred),
    };
  });

  // 6. Open-claim ageing (days from loss to the as-at date)
  const open = register.filter((r) => OPEN_STATUSES.includes(r.status));
  const ageing = AGE_BUCKETS.map((b, i) => {
    const min = i === 0 ? -Infinity : AGE_BUCKETS[i - 1].max;
    const rows = open
      .map((r) => ({ r, age: daysBetween(r.dateOfLoss, asOf) }))
      .filter(({ age }) => age > min && age <= b.max)
      .sort((x, y) => x.age - y.age);
    return {
      label: b.label,
      count: rows.length,
      outstanding: sumBy(rows, ({ r }) => r.outstanding),
      claims: rows.map(({ r, age }) => `${r.claimNo} (${age}d)`),
    };
  });

  // 7. Loss ratio: FYs with premium, selected classes, all statuses
  const premiumByFy = new Map<string, number>();
  for (const p of premiums) {
    if (!classOk(p.className) || !fys.includes(p.fy)) continue;
    premiumByFy.set(p.fy, (premiumByFy.get(p.fy) ?? 0) + p.premium);
  }
  const lossRatio = fys
    .filter((fy) => (premiumByFy.get(fy) ?? 0) > 0)
    .map((fy) => {
      const premium = premiumByFy.get(fy)!;
      const incurred = sumBy(base.filter((c) => lossFy(c) === fy), incurredOf);
      return { fy, premium, incurred, ratio: incurred / premium };
    });
  const noPremiumFys = fys.filter((fy) => !((premiumByFy.get(fy) ?? 0) > 0)).sort(byFy);

  return {
    options,
    filters,
    fys,
    kpis,
    paidOutstanding,
    byCause,
    topLosses,
    scatter,
    ageing,
    lossRatio,
    noPremiumFys,
    register,
  };
}

// ---------------------------------------------------------------------------
// CSV
// ---------------------------------------------------------------------------

const CSV_HEADER = [
  "claim_no",
  "policy_class",
  "policy_no",
  "fy_of_loss",
  "date_of_loss",
  "intimation_date",
  "days_to_intimate",
  "delayed_intimation",
  "cause_of_loss",
  "location",
  "status",
  "surveyor",
  "paid_inr",
  "paid_cr",
  "outstanding_inr",
  "outstanding_cr",
  "incurred_inr",
  "incurred_cr",
  "closed_date",
];

export function claimsCsv(rows: RegisterRow[]): string {
  return toCsvText(
    CSV_HEADER,
    rows.map((r) => [
      r.claimNo,
      r.className,
      r.policyNo,
      r.fy,
      r.dateOfLoss,
      r.intimationDate,
      r.daysToIntimate,
      r.delayed ? "Y" : "N",
      r.cause,
      r.location,
      r.status,
      r.surveyor,
      r.paid,
      crore2(r.paid),
      r.outstanding,
      crore2(r.outstanding),
      r.incurred,
      crore2(r.incurred),
      r.closedDate,
    ]),
  );
}
