/**
 * Pure calculations for /policies and /policies/[id]. No Supabase or React
 * imports, so the logic can be tested against SQL outside Next.js.
 *
 * Conventions:
 *   * Amounts are whole INR rupees; the UI formats them in crore.
 *   * "Latest" premium, sum insured and deductible come from the policy's most
 *     recent premium_history financial year.
 *   * Days to expiry = period_end minus the as-at date (negative once expired).
 *   * Claims count only when their date of loss is on or before the as-at date,
 *     the same rule as /claims and /dashboard.
 */

import {
  daysBetween,
  incurredOf,
  lossFy,
  OPEN_STATUSES,
  outstandingOf,
  toRegisterRow,
  type ClaimRecord,
  type RegisterRow,
} from "../claims/compute";

// ---------------------------------------------------------------------------
// Input records (mapped from Supabase rows in data.ts)
// ---------------------------------------------------------------------------

export type PolicyRecord = {
  id: string;
  policyNo: string;
  className: string;
  insuredEntity: string;
  brokerName: string | null;
  periodStart: string;
  periodEnd: string;
  status: string;
  currency: string;
  territory: string | null;
  description: string | null;
};

export type LayerRecord = {
  policyId: string;
  insurer: string;
  insurerType: string | null;
  role: "lead" | "follower";
  sharePct: number;
  layerFrom: number;
  layerTo: number;
};

export type PremiumRecord = {
  policyId: string;
  fy: string;
  premium: number;
  sumInsured: number | null;
  deductible: number | null;
  rateOnLine: number | null;
};

export type DocumentRecord = {
  id: string;
  name: string;
  docType: string | null;
  storagePath: string;
  createdAt: string;
  /** Claim number when the document belongs to one of the policy's claims. */
  claimNo: string | null;
};

export type AnalysisRecord = {
  id: string;
  createdAt: string;
  verified: boolean;
  extracted: Record<string, unknown>;
};

// ---------------------------------------------------------------------------
// Constants and small helpers
// ---------------------------------------------------------------------------

export const POLICY_STATUSES = ["draft", "active", "expired", "cancelled", "renewed"];

export const EXPIRY_WINDOWS = [
  { value: "expired", label: "Already expired" },
  { value: "30", label: "Within 30 days" },
  { value: "60", label: "Within 60 days" },
  { value: "90", label: "Within 90 days" },
  { value: "120", label: "Within 120 days" },
  { value: "180", label: "Within 180 days" },
  { value: "later", label: "More than 180 days" },
] as const;

export type ExpiryWindow = (typeof EXPIRY_WINDOWS)[number]["value"];

/** Same RAG bands as the dashboard renewals table, plus "expired". */
export type ExpiryRag = "expired" | "red" | "amber" | "green";

export function expiryRag(days: number): ExpiryRag {
  if (days < 0) return "expired";
  if (days <= 30) return "red";
  if (days <= 60) return "amber";
  return "green";
}

export function matchesExpiry(days: number, window: ExpiryWindow | null): boolean {
  if (!window) return true;
  if (window === "expired") return days < 0;
  if (window === "later") return days > 180;
  return days >= 0 && days <= Number(window);
}

const byFy = (a: { fy: string }, b: { fy: string }) => a.fy.localeCompare(b.fy);
const sum = <T,>(rows: T[], f: (r: T) => number) => rows.reduce((acc, r) => acc + f(r), 0);

function groupBy<T>(rows: T[], key: (r: T) => string): Map<string, T[]> {
  const map = new Map<string, T[]>();
  for (const r of rows) {
    const k = key(r);
    const list = map.get(k);
    if (list) list.push(r);
    else map.set(k, [r]);
  }
  return map;
}

/** Lead first, then larger shares, then insurer name. */
function sortLayers<T extends { role: string; sharePct: number; insurer: string; layerFrom: number }>(rows: T[]): T[] {
  return [...rows].sort(
    (a, b) =>
      a.layerFrom - b.layerFrom ||
      (a.role === "lead" ? 0 : 1) - (b.role === "lead" ? 0 : 1) ||
      b.sharePct - a.sharePct ||
      a.insurer.localeCompare(b.insurer),
  );
}

// ---------------------------------------------------------------------------
// List page
// ---------------------------------------------------------------------------

export type PolicyFilters = {
  q: string;
  classes: string[];
  insurers: string[];
  statuses: string[];
  expiry: ExpiryWindow | null;
};

export type PolicyOptions = { classes: string[]; insurers: string[]; statuses: string[] };

export type PolicyListRow = {
  id: string;
  policyNo: string;
  insuredEntity: string;
  className: string;
  status: string;
  leadInsurer: string | null;
  insurers: string[];
  latestFy: string | null;
  sumInsured: number | null;
  premium: number | null;
  periodStart: string;
  periodEnd: string;
  daysToExpiry: number;
  rag: ExpiryRag;
};

export function policyOptions(policies: PolicyRecord[], layers: LayerRecord[]): PolicyOptions {
  const uniq = (xs: string[]) => Array.from(new Set(xs)).sort((a, b) => a.localeCompare(b));
  return {
    classes: uniq(policies.map((p) => p.className)),
    insurers: uniq(layers.map((l) => l.insurer)),
    statuses: POLICY_STATUSES,
  };
}

type RawParam = string | string[] | undefined;
const list = (v: RawParam) => (v === undefined ? [] : Array.isArray(v) ? v : [v]);
const first = (v: RawParam) => (Array.isArray(v) ? v[0] : v);

/** Drops unknown values; a full selection is stored as [] ("all"). */
export function normalisePolicyFilters(
  raw: { q?: RawParam; classes?: RawParam; insurers?: RawParam; statuses?: RawParam; expiry?: RawParam },
  options: PolicyOptions,
): PolicyFilters {
  const pick = (values: RawParam, all: string[]) => {
    const wanted = new Set(list(values));
    const chosen = all.filter((v) => wanted.has(v));
    return chosen.length === all.length ? [] : chosen;
  };
  const expiry = first(raw.expiry);
  return {
    q: (first(raw.q) ?? "").replace(/\s+/g, " ").trim().slice(0, 100),
    classes: pick(raw.classes, options.classes),
    insurers: pick(raw.insurers, options.insurers),
    statuses: pick(raw.statuses, options.statuses),
    expiry: EXPIRY_WINDOWS.some((w) => w.value === expiry) ? (expiry as ExpiryWindow) : null,
  };
}

/** Every word of the search must appear in the policy number or insured entity. */
export function matchesSearch(row: { policyNo: string; insuredEntity: string }, q: string): boolean {
  if (!q) return true;
  const hay = `${row.policyNo} ${row.insuredEntity}`.toLowerCase();
  return q
    .toLowerCase()
    .split(" ")
    .filter(Boolean)
    .every((word) => hay.includes(word));
}

export function buildPolicyRows(
  policies: PolicyRecord[],
  layers: LayerRecord[],
  premiums: PremiumRecord[],
  asOf: string,
): PolicyListRow[] {
  const layersBy = groupBy(layers, (l) => l.policyId);
  const premiumsBy = groupBy(premiums, (p) => p.policyId);

  return policies
    .map((p) => {
      const own = sortLayers(layersBy.get(p.id) ?? []);
      const latest = [...(premiumsBy.get(p.id) ?? [])].sort(byFy).at(-1) ?? null;
      const days = daysBetween(asOf, p.periodEnd);
      return {
        id: p.id,
        policyNo: p.policyNo,
        insuredEntity: p.insuredEntity,
        className: p.className,
        status: p.status,
        leadInsurer: own.find((l) => l.role === "lead")?.insurer ?? null,
        insurers: Array.from(new Set(own.map((l) => l.insurer))),
        latestFy: latest?.fy ?? null,
        sumInsured: latest?.sumInsured ?? null,
        premium: latest?.premium ?? null,
        periodStart: p.periodStart,
        periodEnd: p.periodEnd,
        daysToExpiry: days,
        rag: expiryRag(days),
      };
    })
    .sort((a, b) => a.periodEnd.localeCompare(b.periodEnd) || a.policyNo.localeCompare(b.policyNo));
}

export function filterPolicyRows(rows: PolicyListRow[], f: PolicyFilters): PolicyListRow[] {
  return rows.filter(
    (r) =>
      matchesSearch(r, f.q) &&
      (!f.classes.length || f.classes.includes(r.className)) &&
      (!f.insurers.length || r.insurers.some((i) => f.insurers.includes(i))) &&
      (!f.statuses.length || f.statuses.includes(r.status)) &&
      matchesExpiry(r.daysToExpiry, f.expiry),
  );
}

export function policyTotals(rows: PolicyListRow[]) {
  return {
    count: rows.length,
    sumInsured: sum(rows, (r) => r.sumInsured ?? 0),
    premium: sum(rows, (r) => r.premium ?? 0),
  };
}

// ---------------------------------------------------------------------------
// Detail page
// ---------------------------------------------------------------------------

export type LayerRow = LayerRecord & {
  /** This insurer's part of the layer, in rupees: share % × (to − from). */
  limitShare: number;
  /** This insurer's part of the latest premium, in rupees. */
  premiumShare: number | null;
};

export type LayerBand = { from: number; to: number; totalShare: number; rows: LayerRow[] };

export type HistoryRow = {
  fy: string;
  premium: number;
  sumInsured: number | null;
  deductible: number | null;
  rateOnLine: number | null;
  /** Premium change against the previous FY, as a fraction. */
  premiumChange: number | null;
  /** Claims incurred with a date of loss in this FY. */
  incurred: number;
  claimCount: number;
  lossRatio: number | null;
};

export type SubLimit = {
  key: string;
  label: string;
  value: unknown;
  sourceClause: string;
  page: number;
  extractedOn: string;
  verified: boolean;
};

export type PolicyDetail = {
  policy: PolicyRecord;
  daysToExpiry: number;
  rag: ExpiryRag;
  latest: HistoryRow | null;
  leadInsurer: string | null;
  bands: LayerBand[];
  history: HistoryRow[];
  deductible: {
    current: number | null;
    /** Deductible as a fraction of the latest sum insured. */
    pctOfSumInsured: number | null;
    changes: { fy: string; from: number | null; to: number | null }[];
  };
  subLimits: SubLimit[];
  claims: RegisterRow[];
  claimTotals: { count: number; open: number; paid: number; outstanding: number; incurred: number; delayed: number };
  /** Incurred ÷ premium over the FYs that have premium. */
  lossRatio: { ratio: number | null; incurred: number; premium: number; from: string | null; to: string | null };
  documents: DocumentRecord[];
};

/** Any extracted key named sub_limit… / sublimit… / sub-limits… is a sub-limit. */
const SUB_LIMIT_KEY = /^sub[\s_.:-]?limits?(?:[\s_.:-]+(.*))?$/i;

function humanise(s: string): string {
  const t = s.replace(/[_.:-]+/g, " ").replace(/\s+/g, " ").trim();
  return t ? t.charAt(0).toUpperCase() + t.slice(1) : "Sub-limit";
}

/**
 * Sub-limits from AI analyses. Each extracted value carries its source clause
 * and page (enforced by the has_value_provenance check). The most recent
 * analysis wins for each key.
 */
export function extractSubLimits(analyses: AnalysisRecord[]): SubLimit[] {
  const out = new Map<string, SubLimit>();
  const newestFirst = [...analyses].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  for (const a of newestFirst) {
    for (const [key, raw] of Object.entries(a.extracted ?? {})) {
      const m = SUB_LIMIT_KEY.exec(key);
      if (!m || out.has(key.toLowerCase())) continue;
      if (!raw || typeof raw !== "object") continue;
      const v = raw as { value?: unknown; source_clause?: unknown; page?: unknown };
      if (typeof v.source_clause !== "string" || typeof v.page !== "number") continue;
      out.set(key.toLowerCase(), {
        key,
        label: humanise(m[1] ?? ""),
        value: v.value ?? null,
        sourceClause: v.source_clause,
        page: v.page,
        extractedOn: a.createdAt.slice(0, 10),
        verified: a.verified,
      });
    }
  }
  return Array.from(out.values()).sort((a, b) => a.label.localeCompare(b.label));
}

export function buildPolicyDetail(input: {
  policy: PolicyRecord;
  layers: LayerRecord[];
  premiums: PremiumRecord[];
  claims: ClaimRecord[];
  documents: DocumentRecord[];
  analyses: AnalysisRecord[];
  asOf: string;
}): PolicyDetail {
  const { policy, asOf } = input;
  const claims = input.claims.filter((c) => c.dateOfLoss <= asOf);
  const premiums = input.premiums.filter((p) => p.policyId === policy.id).sort(byFy);

  // History with the claims of each FY of loss.
  const claimsByFy = groupBy(claims, lossFy);
  const history: HistoryRow[] = premiums.map((p, i) => {
    const fyClaims = claimsByFy.get(p.fy) ?? [];
    const incurred = sum(fyClaims, incurredOf);
    const prev = premiums[i - 1];
    return {
      fy: p.fy,
      premium: p.premium,
      sumInsured: p.sumInsured,
      deductible: p.deductible,
      rateOnLine: p.rateOnLine,
      premiumChange: prev && prev.premium ? (p.premium - prev.premium) / prev.premium : null,
      incurred,
      claimCount: fyClaims.length,
      lossRatio: p.premium ? incurred / p.premium : null,
    };
  });
  const latest = history.at(-1) ?? null;

  // Layers grouped into bands (from–to), lead first in each band.
  const layers = sortLayers(input.layers.filter((l) => l.policyId === policy.id));
  const bandMap = new Map<string, LayerBand>();
  for (const l of layers) {
    const key = `${l.layerFrom}-${l.layerTo}`;
    const band = bandMap.get(key) ?? { from: l.layerFrom, to: l.layerTo, totalShare: 0, rows: [] };
    band.rows.push({
      ...l,
      limitShare: Math.round(((l.layerTo - l.layerFrom) * l.sharePct) / 100),
      premiumShare: latest ? Math.round((latest.premium * l.sharePct) / 100) : null,
    });
    band.totalShare = Math.round((band.totalShare + l.sharePct) * 100) / 100;
    bandMap.set(key, band);
  }
  // Premium share only makes sense per insurer when there is a single band.
  const bands = Array.from(bandMap.values());
  if (bands.length > 1) for (const b of bands) for (const r of b.rows) r.premiumShare = null;

  // Deductible and its changes over the years.
  const changes: PolicyDetail["deductible"]["changes"] = [];
  for (let i = 1; i < premiums.length; i++) {
    if (premiums[i].deductible !== premiums[i - 1].deductible) {
      changes.push({ fy: premiums[i].fy, from: premiums[i - 1].deductible, to: premiums[i].deductible });
    }
  }

  // Claims, newest loss first.
  const register = claims.map(toRegisterRow).sort((a, b) => b.dateOfLoss.localeCompare(a.dateOfLoss) || a.claimNo.localeCompare(b.claimNo));
  const premiumFys = new Set(premiums.map((p) => p.fy));
  const lrIncurred = sum(claims.filter((c) => premiumFys.has(lossFy(c))), incurredOf);
  const lrPremium = sum(premiums, (p) => p.premium);

  return {
    policy,
    daysToExpiry: daysBetween(asOf, policy.periodEnd),
    rag: expiryRag(daysBetween(asOf, policy.periodEnd)),
    latest,
    leadInsurer: layers.find((l) => l.role === "lead")?.insurer ?? null,
    bands,
    history,
    deductible: {
      current: latest?.deductible ?? null,
      pctOfSumInsured: latest?.deductible != null && latest.sumInsured ? latest.deductible / latest.sumInsured : null,
      changes,
    },
    subLimits: extractSubLimits(input.analyses),
    claims: register,
    claimTotals: {
      count: claims.length,
      open: claims.filter((c) => OPEN_STATUSES.includes(c.status)).length,
      paid: sum(claims, (c) => c.paid),
      outstanding: sum(claims, outstandingOf),
      incurred: sum(claims, incurredOf),
      delayed: register.filter((r) => r.delayed).length,
    },
    lossRatio: {
      ratio: lrPremium ? lrIncurred / lrPremium : null,
      incurred: lrIncurred,
      premium: lrPremium,
      from: premiums[0]?.fy ?? null,
      to: premiums.at(-1)?.fy ?? null,
    },
    documents: [...input.documents].sort((a, b) => b.createdAt.localeCompare(a.createdAt) || a.name.localeCompare(b.name)),
  };
}
