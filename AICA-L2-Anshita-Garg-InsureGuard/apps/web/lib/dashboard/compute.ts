/**
 * Pure dashboard calculations: raw rows in, display-ready numbers out.
 * No I/O here, so it can be tested without Supabase.
 *
 * Money stays in whole INR rupees; components format it as crore.
 * Dates are ISO "YYYY-MM-DD" strings, compared as UTC calendar dates.
 */

import { fyLabel, fyStartYear, parseFy } from "../fy";

// ---------------------------------------------------------------------------
// Input rows (as selected from Supabase)
// ---------------------------------------------------------------------------

export type PolicyRow = {
  id: string;
  policy_no: string;
  insured_entity: string;
  period_start: string;
  period_end: string;
  status: string;
  class_name: string | null;
  broker_name: string | null;
};

export type PremiumRow = {
  policy_id: string;
  financial_year: string;
  premium: number;
  sum_insured: number | null;
};

export type LayerRow = {
  policy_id: string;
  role: "lead" | "follower";
  share_pct: number;
  insurer_name: string | null;
};

export type ClaimRow = {
  id: string;
  status: string;
  date_of_loss: string;
  reserve: number;
  paid: number;
};

export type DashboardRows = {
  policies: PolicyRow[];
  premiums: PremiumRow[];
  layers: LayerRow[];
  claims: ClaimRow[];
};

// ---------------------------------------------------------------------------
// Output
// ---------------------------------------------------------------------------

export type SparkPoint = { label: string; value: number };

export type Kpi = {
  value: number;
  /** Optional second figure, e.g. outstanding next to the open-claim count. */
  secondary?: number;
  /** Change vs the previous period as a fraction (0.05 = +5%), when meaningful. */
  change?: number | null;
  caption: string;
  spark: SparkPoint[];
};

export type Rag = "red" | "amber" | "green";

export type ExpiringPolicy = {
  id: string;
  policyNo: string;
  className: string;
  insured: string;
  leadInsurer: string | null;
  premium: number | null;
  sumInsured: number | null;
  periodEnd: string;
  daysLeft: number;
  rag: Rag;
};

export type DashboardData = {
  asOf: string;
  latestFy: string | null;
  kpis: {
    activePolicies: Kpi;
    sumInsured: Kpi;
    premium: Kpi;
    openClaims: Kpi;
    expiring90: Kpi;
    paid10y: Kpi;
  };
  premiumByClass: { name: string; value: number; share: number }[];
  insurerShare: { insurer: string; lead: number; follower: number; total: number; share: number }[];
  expiring: ExpiringPolicy[];
};

// ---------------------------------------------------------------------------
// Constants and date helpers
// ---------------------------------------------------------------------------

export const OPEN_CLAIM_STATUSES = new Set(["intimated", "under_survey", "open"]);
export const EXPIRY_KPI_DAYS = 90;
export const EXPIRY_TABLE_DAYS = 120;
export const DONUT_TOP_N = 5;

const DAY_MS = 86_400_000;

function utc(iso: string): number {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return Date.UTC(y, m - 1, d);
}

export function daysBetween(fromIso: string, toIso: string): number {
  return Math.round((utc(toIso) - utc(fromIso)) / DAY_MS);
}

export function addDays(iso: string, days: number): string {
  return new Date(utc(iso) + days * DAY_MS).toISOString().slice(0, 10);
}

export function ragFor(daysLeft: number): Rag {
  if (daysLeft <= 30) return "red";
  if (daysLeft <= 60) return "amber";
  return "green";
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function sumBy<T>(rows: T[], f: (r: T) => number): number {
  return rows.reduce((acc, r) => acc + f(r), 0);
}

function change(curr: number, prev: number | undefined): number | null {
  return prev ? (curr - prev) / prev : null;
}

// ---------------------------------------------------------------------------
// Main calculation
// ---------------------------------------------------------------------------

export function buildDashboard(rows: DashboardRows, asOf: string): DashboardData {
  const { policies, premiums, layers } = rows;
  const asOfFy = fyStartYear(asOf);
  // Only losses that had happened by the as-at date.
  const claims = rows.claims.filter((c) => c.date_of_loss <= asOf);

  // Premium years up to and including the FY of the as-of date.
  const premiumFys = Array.from(new Set(premiums.map((p) => p.financial_year)))
    .filter((fy) => {
      const start = parseFy(fy);
      return start !== null && start <= asOfFy;
    })
    .sort();
  const latestFy = premiumFys.at(-1) ?? null;
  const prevFy = premiumFys.at(-2);
  const byFy = new Map(premiumFys.map((fy) => [fy, premiums.filter((p) => p.financial_year === fy)]));
  const latestPremiums = latestFy ? byFy.get(latestFy)! : [];

  const fySeries = (f: (rows: PremiumRow[]) => number): SparkPoint[] =>
    premiumFys.map((fy) => ({ label: fy, value: f(byFy.get(fy)!) }));

  // 1. Active policies
  const active = policies.filter(
    (p) => p.status === "active" && p.period_start <= asOf && asOf <= p.period_end,
  );
  const policiesPerFy = fySeries((r) => new Set(r.map((p) => p.policy_id)).size);

  // 2. Sum insured and 3. premium, latest FY
  const siSeries = fySeries((r) => sumBy(r, (p) => p.sum_insured ?? 0));
  const premiumSeries = fySeries((r) => sumBy(r, (p) => p.premium));

  // 4. Open claims
  const open = claims.filter((c) => OPEN_CLAIM_STATUSES.has(c.status));
  const outstanding = (c: ClaimRow) => Math.max(c.reserve - c.paid, 0);
  const tenYears = Array.from({ length: 10 }, (_, i) => asOfFy - 9 + i);
  const claimFy = (c: ClaimRow) => fyStartYear(c.date_of_loss);
  const outstandingSeries = tenYears.map((y) => ({
    label: fyLabel(y),
    value: sumBy(open.filter((c) => claimFy(c) === y), outstanding),
  }));

  // 5. Expiring within 90 days, with expiries by month for the next 12 months
  const isLive = (p: PolicyRow) => p.status === "active" && p.period_end >= asOf;
  const expiringWithin = (days: number) =>
    policies.filter((p) => isLive(p) && p.period_end <= addDays(asOf, days));
  const [asOfYear, asOfMonth] = asOf.split("-").map(Number);
  const expirySeries = Array.from({ length: 12 }, (_, i) => {
    const m = (asOfMonth - 1 + i) % 12;
    const y = asOfYear + Math.floor((asOfMonth - 1 + i) / 12);
    const prefix = `${y}-${String(m + 1).padStart(2, "0")}`;
    return {
      label: `${MONTHS[m]} ${y}`,
      value: policies.filter((p) => isLive(p) && p.period_end.startsWith(prefix)).length,
    };
  });

  // 6. Claims paid over the last ten financial years
  const paidSeries = tenYears.map((y) => ({
    label: fyLabel(y),
    value: sumBy(claims.filter((c) => claimFy(c) === y), (c) => c.paid),
  }));

  // Donut: latest-FY premium by class, top N plus "Other"
  const policyById = new Map(policies.map((p) => [p.id, p]));
  const classTotals = new Map<string, number>();
  for (const p of latestPremiums) {
    const name = policyById.get(p.policy_id)?.class_name ?? "Unclassified";
    classTotals.set(name, (classTotals.get(name) ?? 0) + p.premium);
  }
  const latestTotal = sumBy(latestPremiums, (p) => p.premium);
  const sortedClasses = Array.from(classTotals).sort((a, b) => b[1] - a[1]);
  const donut = sortedClasses.slice(0, DONUT_TOP_N).map(([name, value]) => ({ name, value }));
  const otherValue = sumBy(sortedClasses.slice(DONUT_TOP_N), ([, v]) => v);
  if (otherValue > 0) donut.push({ name: `Other (${sortedClasses.length - DONUT_TOP_N})`, value: otherValue });
  const premiumByClass = donut.map((d) => ({ ...d, share: latestTotal ? d.value / latestTotal : 0 }));

  // Bar: latest-FY premium allocated to insurers by their share, split lead/follower.
  // Shares are normalised per policy so multi-layer policies are not double counted.
  const layersByPolicy = new Map<string, LayerRow[]>();
  for (const l of layers) layersByPolicy.set(l.policy_id, [...(layersByPolicy.get(l.policy_id) ?? []), l]);
  const insurerTotals = new Map<string, { lead: number; follower: number }>();
  for (const p of latestPremiums) {
    const ls = layersByPolicy.get(p.policy_id) ?? [];
    const totalShare = sumBy(ls, (l) => l.share_pct);
    if (!totalShare) continue;
    for (const l of ls) {
      const name = l.insurer_name ?? "Unknown insurer";
      const t = insurerTotals.get(name) ?? { lead: 0, follower: 0 };
      t[l.role] += (p.premium * l.share_pct) / totalShare;
      insurerTotals.set(name, t);
    }
  }
  const insurerShare = Array.from(insurerTotals)
    .map(([insurer, t]) => ({
      insurer,
      lead: Math.round(t.lead),
      follower: Math.round(t.follower),
      total: Math.round(t.lead + t.follower),
      share: latestTotal ? (t.lead + t.follower) / latestTotal : 0,
    }))
    .sort((a, b) => b.total - a.total);

  // Table: policies expiring within 120 days
  const latestByPolicy = new Map(latestPremiums.map((p) => [p.policy_id, p]));
  const expiring = expiringWithin(EXPIRY_TABLE_DAYS)
    .map((p): ExpiringPolicy => {
      const daysLeft = daysBetween(asOf, p.period_end);
      const lead = (layersByPolicy.get(p.id) ?? []).find((l) => l.role === "lead");
      const prem = latestByPolicy.get(p.id);
      return {
        id: p.id,
        policyNo: p.policy_no,
        className: p.class_name ?? "Unclassified",
        insured: p.insured_entity,
        leadInsurer: lead?.insurer_name ?? null,
        premium: prem?.premium ?? null,
        sumInsured: prem?.sum_insured ?? null,
        periodEnd: p.period_end,
        daysLeft,
        rag: ragFor(daysLeft),
      };
    })
    .sort((a, b) => a.daysLeft - b.daysLeft || a.policyNo.localeCompare(b.policyNo));

  const latestPremium = premiumSeries.at(-1)?.value ?? 0;
  const latestSi = siSeries.at(-1)?.value ?? 0;
  const expiring90 = expiringWithin(EXPIRY_KPI_DAYS);
  const firstFy = fyLabel(tenYears[0]);
  const lastFy = fyLabel(asOfFy);

  return {
    asOf,
    latestFy,
    kpis: {
      activePolicies: {
        value: active.length,
        caption: `in force on the as-at date · ${policies.length} in register`,
        spark: policiesPerFy,
      },
      sumInsured: {
        value: latestSi,
        change: change(latestSi, siSeries.at(-2)?.value),
        caption: latestFy ? `${latestFy} vs ${prevFy ?? "—"}` : "No premium data",
        spark: siSeries,
      },
      premium: {
        value: latestPremium,
        change: change(latestPremium, premiumSeries.at(-2)?.value),
        caption: latestFy ? `${latestFy} vs ${prevFy ?? "—"}` : "No premium data",
        spark: premiumSeries,
      },
      openClaims: {
        value: open.length,
        secondary: sumBy(open, outstanding),
        caption: "trend: outstanding by FY of loss",
        spark: outstandingSeries,
      },
      expiring90: {
        value: expiring90.length,
        caption: "expiries by month, next 12 months",
        spark: expirySeries,
      },
      paid10y: {
        value: sumBy(paidSeries, (p) => p.value),
        caption: `${firstFy} to ${lastFy} by FY of loss`,
        spark: paidSeries,
      },
    },
    premiumByClass,
    insurerShare,
    expiring,
  };
}
