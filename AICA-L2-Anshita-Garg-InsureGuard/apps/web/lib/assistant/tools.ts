/**
 * Read-only tools for the /assistant chat, the same as the MCP server's
 * (services/mcp-server/insureguard_mcp/tools.py) plus two list tools for the
 * starter questions. Plain functions over a TableSource, so they can be tested
 * on the seed data without a network.
 *
 * Conventions (as in the web app and db/checks.sql):
 * - Money is stored in INR rupees and reported in crore (fields ending `_cr`).
 * - FY runs 1 April to 31 March (FY2024-25); a claim belongs to the FY of its date of loss.
 * - outstanding = max(reserve - paid, 0); incurred = paid + outstanding.
 * - Draft claims (from incident emails, not yet notified) are left out of totals.
 * - Days left and ages are measured to the as-at date.
 *
 * Bad input throws InputError (returned to the model as a tool error). Something
 * that does not exist returns { found: false, ... } with suggestions.
 */

import { fyLabel, fyStartYear, parseFy } from "../fy";

export type Row = Record<string, unknown>;
export type TableName =
  | "policies" | "policy_classes" | "brokers" | "insurers" | "policy_layers" | "premium_history"
  | "claims" | "claim_payments" | "policy_analyses" | "renewal_tasks";
export type TableSource = { table(name: TableName): Promise<Row[]> };

export class InputError extends Error {}

export const CRORE = 10_000_000;
const OPEN = ["intimated", "under_survey", "open"];
const DELAY_DAYS = 7;
export const MAX_EXPIRY_DAYS = 730;
export const MAX_TREND_YEARS = 10;
const MAX_FY_SPAN = 15;
export const MAX_LIST = 25;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const str = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const num = (v: unknown) => (v === null || v === undefined || v === "" ? 0 : Number(v));
export const cr = (rupees: unknown): number | null => (rupees === null || rupees === undefined || rupees === "" ? null : Math.round((Number(rupees) / CRORE) * 100) / 100);
const day = (v: unknown) => str(v).slice(0, 10);
const toUtc = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
};
export const daysBetween = (from: string, to: string) => Math.round((toUtc(to) - toUtc(from)) / 86_400_000);
const addDays = (iso: string, n: number) => new Date(toUtc(iso) + n * 86_400_000).toISOString().slice(0, 10);
const fyOfIso = (iso: string) => fyLabel(fyStartYear(iso));
const norm = (s: unknown) => str(s).replace(/\s+/g, "").toUpperCase();
const pct = (n: number | null, o: number | null) => (n === null || !o ? null : Math.round(((n - o) / o) * 1000) / 10);
const outstanding = (c: Row) => Math.max(num(c.reserve) - num(c.paid), 0);
const incurred = (c: Row) => num(c.paid) + outstanding(c);

/** Accepts "FY2024-25" or "2024-25"; throws InputError otherwise. */
export function readFy(text: unknown, arg: string): number {
  const m = /^(?:FY)?\s*(\d{4})\s*-\s*(\d{2})$/i.exec(str(text).trim());
  const start = m ? parseFy(`FY${m[1]}-${m[2]}`) : null;
  if (start === null) throw new InputError(`${arg} must be a financial year like FY2024-25 (1 Apr 2024 to 31 Mar 2025); got "${str(text)}".`);
  return start;
}

/** Similar strings, best first (a simple normalised edit distance). */
function similar(query: string, options: string[], n: number, cutoff: number): string[] {
  const q = query.toUpperCase();
  const dist = (a: string, b: string) => {
    const dp = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      let prev = dp[0];
      dp[0] = i;
      for (let j = 1; j <= b.length; j++) {
        const tmp = dp[j];
        dp[j] = Math.min(dp[j] + 1, dp[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1));
        prev = tmp;
      }
    }
    return dp[b.length];
  };
  return options
    .map((o) => ({ o, s: 1 - dist(q, o.toUpperCase()) / Math.max(q.length, o.length, 1) }))
    .filter((x) => x.s >= cutoff)
    .sort((a, b) => b.s - a.s || a.o.localeCompare(b.o))
    .slice(0, n)
    .map((x) => x.o);
}

function rag(daysLeft: number): string {
  if (daysLeft < 0) return "lapsed";
  if (daysLeft <= 30) return "red";
  if (daysLeft <= 60) return "amber";
  if (daysLeft <= 90) return "yellow";
  return "green";
}

class Lookup {
  policies: Row[] = [];
  policyById = new Map<string, Row>();
  classById = new Map<string, string>();
  brokerById = new Map<string, string>();
  insurerById = new Map<string, string>();
  layers: Row[] = [];
  premiums: Row[] = [];

  static async load(src: TableSource, extra: { layers?: boolean; premiums?: boolean } = {}): Promise<Lookup> {
    const lk = new Lookup();
    const [policies, classes, brokers, insurers, layers, premiums] = await Promise.all([
      src.table("policies"),
      src.table("policy_classes"),
      src.table("brokers"),
      src.table("insurers"),
      extra.layers ? src.table("policy_layers") : Promise.resolve([]),
      extra.premiums ? src.table("premium_history") : Promise.resolve([]),
    ]);
    lk.policies = policies;
    for (const p of policies) lk.policyById.set(str(p.id), p);
    for (const c of classes) lk.classById.set(str(c.id), str(c.name));
    for (const b of brokers) lk.brokerById.set(str(b.id), str(b.name));
    for (const i of insurers) lk.insurerById.set(str(i.id), str(i.name));
    lk.layers = layers;
    lk.premiums = premiums;
    return lk;
  }

  className(p: Row | undefined): string {
    return (p && this.classById.get(str(p.class_id))) || "Unclassified";
  }

  leadInsurer(policyId: string): string | null {
    const leads = this.layers.filter((l) => l.policy_id === policyId && l.role === "lead").sort((a, b) => num(a.layer_from) - num(b.layer_from));
    return leads.length ? this.insurerById.get(str(leads[0].insurer_id)) ?? null : null;
  }

  latestPremium(policyId: string): Row | null {
    const rows = this.premiums.filter((p) => p.policy_id === policyId);
    return rows.length ? rows.reduce((a, b) => (str(b.financial_year) > str(a.financial_year) ? b : a)) : null;
  }
}

function checkInt(value: unknown, min: number, max: number, arg: string): number {
  if (typeof value !== "number" || !Number.isInteger(value) || value < min || value > max) {
    throw new InputError(`${arg} must be a whole number from ${min} to ${max}; got ${JSON.stringify(value)}.`);
  }
  return value;
}

// ---------------------------------------------------------------------------
// 1. get_expiring_policies
// ---------------------------------------------------------------------------

export async function getExpiringPolicies(src: TableSource, args: { days: number }, asOf: string) {
  const days = checkInt(args.days, 1, MAX_EXPIRY_DAYS, "days");
  const [lk, tasks] = await Promise.all([Lookup.load(src, { layers: true, premiums: true }), src.table("renewal_tasks")]);
  const until = addDays(asOf, days);
  const done = new Map<string, number>();
  for (const t of tasks) if (t.done) done.set(`${t.policy_id}|${day(t.term_end)}`, (done.get(`${t.policy_id}|${day(t.term_end)}`) ?? 0) + 1);

  const rows = lk.policies
    .filter((p) => p.status === "active" && day(p.period_end) >= asOf && day(p.period_end) <= until)
    .map((p) => {
      const end = day(p.period_end);
      const left = daysBetween(asOf, end);
      const prem = lk.latestPremium(str(p.id));
      return {
        policy_no: str(p.policy_no),
        policy_id: str(p.id),
        class: lk.className(p),
        insured: str(p.insured_entity),
        period_end: end,
        days_left: left,
        rag: rag(left),
        lead_insurer: lk.leadInsurer(str(p.id)),
        broker: lk.brokerById.get(str(p.broker_id)) ?? "direct",
        latest_premium_cr: prem ? cr(prem.premium) : null,
        premium_fy: prem ? str(prem.financial_year) : null,
        renewal_checklist_done: `${done.get(`${p.id}|${end}`) ?? 0}/6`,
      };
    })
    .sort((a, b) => a.period_end.localeCompare(b.period_end) || a.policy_no.localeCompare(b.policy_no));
  const lapsed = lk.policies.filter((p) => p.status === "active" && day(p.period_end) < asOf).length;
  return {
    as_of: asOf,
    window: `${asOf} to ${until}`,
    count: rows.length,
    total_premium_cr: Math.round(rows.reduce((s, r) => s + (r.latest_premium_cr ?? 0), 0) * 100) / 100,
    policies: rows,
    ...(rows.length ? {} : { message: `No active policy expires in the next ${days} days.` }),
    ...(lapsed ? { note: `${lapsed} active polic${lapsed === 1 ? "y has" : "ies have"} already passed the end date and ${lapsed === 1 ? "is" : "are"} not listed.` } : {}),
  };
}

// ---------------------------------------------------------------------------
// 2. get_claim_status
// ---------------------------------------------------------------------------

const STATUS_TEXT: Record<string, string> = {
  draft: "Draft (from an incident email; not yet notified to insurers)",
  intimated: "Intimated", under_survey: "Under survey", open: "Open", settled: "Settled",
  closed: "Closed", repudiated: "Repudiated", withdrawn: "Withdrawn",
};

export async function getClaimStatus(src: TableSource, args: { claim_no: string }, asOf: string) {
  const text = str(args.claim_no).trim();
  if (!/^[A-Za-z0-9][A-Za-z0-9/._ -]{0,59}$/.test(text)) {
    throw new InputError("claim_no must be a claim number like CLM/2025-26/OFF/006 (letters, digits and / . _ -, up to 60 characters).");
  }
  const claims = await src.table("claims");
  const claim = claims.find((c) => norm(c.claim_no) === norm(text));
  if (!claim) {
    return {
      found: false,
      claim_no: text,
      message: `No claim has the number ${text}.`,
      similar_claim_numbers: similar(text, claims.map((c) => str(c.claim_no)), 5, 0.6),
    };
  }
  const lk = await Lookup.load(src);
  const policy = lk.policyById.get(str(claim.policy_id));
  const loss = day(claim.date_of_loss);
  const status = str(claim.status);
  const base = {
    found: true,
    as_of: asOf,
    claim_no: str(claim.claim_no),
    status,
    status_text: STATUS_TEXT[status] ?? status,
    policy_no: policy ? str(policy.policy_no) : null,
    class: lk.className(policy),
    insured: policy ? str(policy.insured_entity) : null,
    date_of_loss: loss,
    fy_of_loss: fyOfIso(loss),
    cause: claim.cause_of_loss ?? null,
    location: claim.location ?? null,
  };
  if (status === "draft") {
    const deadline = claim.notification_deadline ? day(claim.notification_deadline) : null;
    return {
      ...base,
      estimated_loss_cr: cr(claim.estimated_loss),
      notification_deadline: deadline,
      days_to_deadline: deadline ? daysBetween(asOf, deadline) : null,
      deadline_basis: claim.notification_basis ?? null,
      next_step: "Check the draft, send the intimation to the insurer yourself, then mark it intimated on /claims.",
    };
  }
  const pays = (await src.table("claim_payments")).filter((p) => p.claim_id === claim.id).sort((a, b) => day(a.payment_date).localeCompare(day(b.payment_date)));
  const intimated = claim.intimation_date ? day(claim.intimation_date) : null;
  const dti = intimated ? daysBetween(loss, intimated) : null;
  const last = pays.at(-1);
  return {
    ...base,
    intimation_date: intimated,
    days_to_intimate: dti,
    delayed_intimation: dti !== null && dti > DELAY_DAYS,
    surveyor: claim.surveyor ?? null,
    reserve_cr: cr(claim.reserve),
    paid_cr: cr(claim.paid),
    outstanding_cr: cr(outstanding(claim)),
    incurred_cr: cr(incurred(claim)),
    payments: pays.length,
    last_payment: last ? { date: day(last.payment_date), type: str(last.type), amount_cr: cr(last.amount) } : null,
    closed_date: claim.closed_date ? day(claim.closed_date) : null,
    ...(OPEN.includes(status) ? { days_open: daysBetween(loss, asOf) } : {}),
  };
}

// ---------------------------------------------------------------------------
// 3. premium_trend
// ---------------------------------------------------------------------------

function matchClass(lk: Lookup, text: string): { name: string | null; candidates: string[] } {
  const names = Array.from(new Set(lk.classById.values())).sort();
  const q = text.trim().toLowerCase();
  const exact = names.find((n) => n.toLowerCase() === q);
  if (exact) return { name: exact, candidates: [] };
  const byCode = new Map<string, Set<string>>();
  for (const p of lk.policies) {
    const code = str(p.policy_no).split("/")[1]?.toLowerCase();
    if (code) byCode.set(code, (byCode.get(code) ?? new Set()).add(lk.className(p)));
  }
  const codeHit = byCode.get(q);
  if (codeHit && codeHit.size === 1) return { name: Array.from(codeHit)[0], candidates: [] };
  const partial = names.filter((n) => n.toLowerCase().includes(q));
  if (partial.length === 1) return { name: partial[0], candidates: [] };
  return { name: null, candidates: partial.length ? partial : names };
}

type FyAgg = { premium: number; sumInsured: number; deductible: number };

function classByFy(lk: Lookup, className: string): Map<string, FyAgg> {
  const ids = new Set(lk.policies.filter((p) => lk.className(p) === className).map((p) => str(p.id)));
  const byFy = new Map<string, FyAgg>();
  for (const r of lk.premiums) {
    if (!ids.has(str(r.policy_id))) continue;
    const a = byFy.get(str(r.financial_year)) ?? { premium: 0, sumInsured: 0, deductible: 0 };
    a.premium += num(r.premium);
    a.sumInsured += num(r.sum_insured);
    a.deductible += num(r.deductible);
    byFy.set(str(r.financial_year), a);
  }
  return byFy;
}

export async function premiumTrend(src: TableSource, args: { policy_class: string; years: number }) {
  const text = str(args.policy_class).trim();
  if (!text || text.length > 60) throw new InputError("policy_class must be a class name such as 'Marine Cargo' or a code such as 'MC'.");
  const years = checkInt(args.years, 1, MAX_TREND_YEARS, "years");
  const lk = await Lookup.load(src, { premiums: true });
  const { name, candidates } = matchClass(lk, text);
  if (!name) {
    const several = candidates.length > 1 && candidates.length < new Set(lk.classById.values()).size;
    return {
      found: false,
      policy_class: text,
      message: `${several ? `'${text}' matches several policy classes.` : `No policy class is called '${text}'.`} Use one of the names below.`,
      classes: candidates,
    };
  }
  const byFy = classByFy(lk, name);
  const fys = Array.from(byFy.keys()).sort().slice(-years);
  if (!fys.length) return { found: true, class: name, message: `No premium history is recorded for ${name}.`, years: [] };
  let prev: number | null = null;
  const rows = fys.map((fy) => {
    const a = byFy.get(fy)!;
    const row = {
      fy,
      premium_cr: cr(a.premium),
      sum_insured_cr: a.sumInsured ? cr(a.sumInsured) : null,
      rate_on_si_pct: a.sumInsured ? Math.round((a.premium / a.sumInsured) * 100 * 10_000) / 10_000 : null,
      deductible_cr: a.deductible ? cr(a.deductible) : null,
      change_vs_prior_pct: pct(a.premium, prev),
    };
    prev = a.premium;
    return row;
  });
  const first = byFy.get(fys[0])!.premium;
  const last = byFy.get(fys.at(-1)!)!.premium;
  const span = fys.length - 1;
  return {
    found: true,
    class: name,
    years_shown: fys.length,
    years: rows,
    summary: {
      from: fys[0],
      to: fys.at(-1),
      premium_change_pct: pct(last, first),
      cagr_pct: span && first > 0 && last > 0 ? Math.round(((last / first) ** (1 / span) - 1) * 1000) / 10 : null,
      policies_in_class: lk.policies.filter((p) => lk.className(p) === name).length,
    },
    ...(fys.length < years ? { note: `Only ${fys.length} financial year${fys.length === 1 ? "" : "s"} of premium history exist for ${name}.` } : {}),
  };
}

// ---------------------------------------------------------------------------
// 4. claims_summary
// ---------------------------------------------------------------------------

export async function claimsSummary(src: TableSource, args: { from_fy: string; to_fy: string }, asOf: string) {
  const start = readFy(args.from_fy, "from_fy");
  const end = readFy(args.to_fy, "to_fy");
  if (start > end) throw new InputError(`from_fy (${fyLabel(start)}) is after to_fy (${fyLabel(end)}). Put the earlier year first.`);
  if (end - start + 1 > MAX_FY_SPAN) throw new InputError(`Ask for at most ${MAX_FY_SPAN} financial years at a time.`);
  const [lk, all] = await Promise.all([Lookup.load(src, { premiums: true }), src.table("claims")]);
  const inRange = (c: Row) => {
    const y = fyStartYear(day(c.date_of_loss));
    return y >= start && y <= end;
  };
  const drafts = all.filter((c) => c.status === "draft" && inRange(c));
  const claims = all.filter((c) => c.status !== "draft" && inRange(c) && day(c.date_of_loss) <= asOf);
  const fys = Array.from({ length: end - start + 1 }, (_, i) => fyLabel(start + i));
  const premiumByFy = new Map<string, number>();
  for (const r of lk.premiums) premiumByFy.set(str(r.financial_year), (premiumByFy.get(str(r.financial_year)) ?? 0) + num(r.premium));
  const agg = (rows: Row[]) => {
    const paid = rows.reduce((s, c) => s + num(c.paid), 0);
    const out = rows.reduce((s, c) => s + outstanding(c), 0);
    return { count: rows.length, paid_cr: cr(paid), outstanding_cr: cr(out), incurred_cr: cr(paid + out), inc: paid + out };
  };
  const byFy = fys.map((fy) => {
    const a = agg(claims.filter((c) => fyOfIso(day(c.date_of_loss)) === fy));
    const prem = premiumByFy.get(fy) ?? 0;
    return { fy, count: a.count, paid_cr: a.paid_cr, outstanding_cr: a.outstanding_cr, incurred_cr: a.incurred_cr, premium_cr: prem ? cr(prem) : null, loss_ratio_pct: prem ? Math.round((a.inc / prem) * 1000) / 10 : null };
  });
  const groups = new Map<string, Row[]>();
  for (const c of claims) {
    const k = lk.className(lk.policyById.get(str(c.policy_id)));
    groups.set(k, [...(groups.get(k) ?? []), c]);
  }
  const byClass = Array.from(groups.entries())
    .map(([k, v]) => {
      const { inc: _inc, ...rest } = agg(v);
      void _inc;
      return { class: k, ...rest };
    })
    .sort((a, b) => (b.incurred_cr ?? 0) - (a.incurred_cr ?? 0) || a.class.localeCompare(b.class));
  const byStatus: Record<string, number> = {};
  for (const c of claims) byStatus[str(c.status)] = (byStatus[str(c.status)] ?? 0) + 1;
  const total = agg(claims);
  const largest = claims.reduce<Row | null>((m, c) => (!m || incurred(c) > incurred(m) ? c : m), null);
  const withPrem = byFy.filter((r) => r.premium_cr);
  const premTotal = withPrem.reduce((s, r) => s + (premiumByFy.get(r.fy) ?? 0), 0);
  const incWithPrem = claims.filter((c) => premiumByFy.get(fyOfIso(day(c.date_of_loss)))).reduce((s, c) => s + incurred(c), 0);
  return {
    as_of: asOf,
    range: `${fys[0]} to ${fys.at(-1)}`,
    totals: {
      count: total.count,
      open: claims.filter((c) => OPEN.includes(str(c.status))).length,
      paid_cr: total.paid_cr,
      outstanding_cr: total.outstanding_cr,
      incurred_cr: total.incurred_cr,
      delayed_intimations: claims.filter((c) => c.intimation_date && daysBetween(day(c.date_of_loss), day(c.intimation_date)) > DELAY_DAYS).length,
      loss_ratio_pct: premTotal ? Math.round((incWithPrem / premTotal) * 1000) / 10 : null,
      loss_ratio_years: withPrem.length ? `${withPrem[0].fy} to ${withPrem.at(-1)!.fy}` : null,
      largest_loss: largest ? { claim_no: str(largest.claim_no), class: lk.className(lk.policyById.get(str(largest.policy_id))), incurred_cr: cr(incurred(largest)) } : null,
    },
    by_fy: byFy,
    by_class: byClass,
    by_status: Object.fromEntries(Object.entries(byStatus).sort(([a], [b]) => a.localeCompare(b))),
    ...(drafts.length
      ? { drafts_not_counted: { count: drafts.length, estimated_loss_cr: cr(drafts.reduce((s, c) => s + num(c.estimated_loss), 0)), note: "Draft claims from incident emails, not yet notified to insurers." } }
      : {}),
    ...(claims.length ? {} : { message: `No claims with a date of loss in ${fys[0]} to ${fys.at(-1)}${end >= fyStartYear(asOf) ? ` up to ${asOf}.` : "."}` }),
  };
}

// ---------------------------------------------------------------------------
// 5. analyse_policy_gap
// ---------------------------------------------------------------------------

function indianGroup(n: number, decimals: number): string {
  const [whole, frac] = Math.abs(n).toFixed(decimals).split(".");
  const tail = whole.slice(-3);
  let head = whole.slice(0, -3);
  const groups: string[] = [];
  while (head.length > 2) {
    groups.unshift(head.slice(-2));
    head = head.slice(0, -2);
  }
  if (head) groups.unshift(head);
  return (n < 0 ? "-" : "") + (groups.length ? `${groups.join(",")},${tail}` : tail) + (frac ? `.${frac}` : "");
}

export function moneyText(rupees: number): string {
  if (Math.abs(rupees) >= CRORE) {
    const v = rupees / CRORE;
    return `INR ${indianGroup(v, Math.abs(v) >= 1000 ? 0 : 2)} Cr`;
  }
  if (Math.abs(rupees) >= 100_000) return `INR ${indianGroup(rupees / 100_000, 2)} lakh`;
  return `INR ${indianGroup(rupees, 0)}`;
}

type Extracted = Record<string, Row>;
const n0 = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

export async function analysePolicyGap(src: TableSource, args: { policy_id: string }, asOf: string) {
  const ref = str(args.policy_id).trim();
  if (!ref || ref.length > 60) throw new InputError("policy_id must be a policy UUID or a policy number such as IG/OFF/2025-26/0001.");
  const lk = await Lookup.load(src, { premiums: true });
  const isUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(ref);
  const policy = isUuid ? lk.policyById.get(ref.toLowerCase()) : lk.policies.find((p) => norm(p.policy_no) === norm(ref));
  if (!policy) {
    const numbers = lk.policies.map((p) => str(p.policy_no));
    const close = similar(ref, numbers, 5, 0.5);
    return { found: false, policy_id: ref, message: `No policy has the id or number ${ref}.`, similar_policy_numbers: close.length ? close : numbers.slice(0, 12) };
  }
  const analyses = (await src.table("policy_analyses")).filter((a) => a.policy_id === policy.id).sort((a, b) => str(a.created_at).localeCompare(str(b.created_at)));
  const head = {
    found: true,
    as_of: asOf,
    policy: {
      policy_no: str(policy.policy_no),
      policy_id: str(policy.id),
      class: lk.className(policy),
      insured: str(policy.insured_entity),
      period: `${day(policy.period_start)} to ${day(policy.period_end)}`,
      status: str(policy.status),
    },
  };
  if (!analyses.length) return { ...head, analysis: null, message: "This policy has no AI analysis yet. Upload its wording on /analyser to create one." };

  const a = analyses.at(-1)!;
  const ex = (a.extracted ?? {}) as Extracted;
  const gaps: { severity: "High" | "Medium" | "Low"; area: string; finding: string; source_clause?: unknown; page?: unknown }[] = [];
  const gap = (severity: "High" | "Medium" | "Low", area: string, finding: string, item?: Row) =>
    gaps.push({ severity, area, finding, ...(item ? { source_clause: item.source_clause ?? null, page: item.page ?? null } : {}) });

  if (!a.verified) gap("Medium", "Review", "The latest AI analysis has not been verified by a reviewer; check it against the wording.");
  for (const [key, item] of Object.entries(ex)) {
    if (item?.provenance_check === "not_found") gap("High", key, "The quoted source text was not found in the wording; treat this value as unsupported.", item);
  }
  const prem = lk.latestPremium(str(policy.id));
  const si = ex.sum_insured;
  if (!si) gap("Low", "sum_insured", "Not covered by the latest analysis.");
  else if (prem && num(prem.sum_insured) && n0(si.value) !== null) {
    const reg = num(prem.sum_insured);
    const w = n0(si.value)!;
    if (Math.abs(w - reg) > 0.01 * reg) gap("High", "sum_insured", `Wording says ${moneyText(w)}; the register (${prem.financial_year}) has ${moneyText(reg)}.`, si);
  }
  const ded = ex.deductible;
  if (!ded) gap("Low", "deductible", "No deductible in the latest analysis.");
  else if (prem && num(prem.deductible) && n0(ded.value) !== null) {
    const reg = num(prem.deductible);
    const w = n0(ded.value)!;
    if (Math.abs(w - reg) > 0.01 * reg) gap("High", "deductible", `Wording says ${moneyText(w)}; the register (${prem.financial_year}) has ${moneyText(reg)}.`, ded);
  }
  const period = ex.period;
  if (period) {
    const ws = period.start_date ? str(period.start_date) : null;
    const we = period.end_date ? str(period.end_date) : null;
    const rs = day(policy.period_start);
    const re = day(policy.period_end);
    if ((ws && ws !== rs) || (we && we !== re)) gap("High", "period", `Wording period ${ws} to ${we} differs from the register ${rs} to ${re}.`, period);
  }
  const notif = ex.claim_notification_period;
  const regDays = policy.claim_notification_days ? num(policy.claim_notification_days) : null;
  if (!notif) gap("Medium", "claim_notification_period", "No claim notification period in the latest analysis; the deadline for notifying a loss is unknown.");
  else {
    const d = n0(notif.value);
    if (d !== null && regDays && Math.trunc(d) !== Math.trunc(regDays)) gap("Medium", "claim_notification_period", `Wording allows ${Math.trunc(d)} days; the register has ${regDays} days. Draft-claim deadlines use the register.`, notif);
    if (d !== null && d <= 14) gap("Medium", "claim_notification_period", `Only ${Math.trunc(d)} days to notify a loss: a late notice can defeat a claim.`, notif);
  }
  const siValue = si ? n0(si.value) : prem && num(prem.sum_insured) ? num(prem.sum_insured) : null;
  const subLimits = Object.entries(ex)
    .filter(([k]) => k.startsWith("sub_limit_"))
    .map(([k, item]) => {
      const v = n0(item.value);
      if (v !== null && siValue && v > siValue) gap("Low", k, "Sub-limit is larger than the sum insured.", item);
      return { name: k.slice("sub_limit_".length).replace(/_/g, " "), limit_cr: v !== null ? cr(v) : null, limit_text: v !== null ? null : item.value ?? null, source_clause: item.source_clause ?? null, page: item.page ?? null };
    });
  const exclusions = Object.entries(ex)
    .filter(([k]) => k.startsWith("exclusion_"))
    .map(([k, item]) => ({ title: item.title ? str(item.title) : k.slice("exclusion_".length).replace(/_/g, " "), summary: item.value ?? null, page: item.page ?? null }));
  const order = { High: 0, Medium: 1, Low: 2 };
  gaps.sort((x, y) => order[x.severity] - order[y.severity]);
  return {
    ...head,
    analysis: {
      id: str(a.id),
      created_at: str(a.created_at).slice(0, 19),
      verified: Boolean(a.verified),
      verified_by: a.verified_by ?? null,
      items_extracted: Object.keys(ex).length,
      analyses_on_file: analyses.length,
    },
    gap_count: { high: gaps.filter((g) => g.severity === "High").length, medium: gaps.filter((g) => g.severity === "Medium").length, low: gaps.filter((g) => g.severity === "Low").length },
    gaps,
    sub_limits: subLimits,
    exclusions,
    note: "Findings compare the AI-extracted wording with the policy register. AI output must be checked against the original wording.",
  };
}

// ---------------------------------------------------------------------------
// 6. list_claims (assistant only: largest open claims, late intimations)
// ---------------------------------------------------------------------------

export const CLAIM_STATUS_FILTERS = ["open", "closed", "all"] as const;
export const CLAIM_SORTS = ["incurred", "date_of_loss", "days_to_intimate"] as const;

export async function listClaims(
  src: TableSource,
  args: { status?: string; delayed_only?: boolean; sort_by?: string; from_fy?: string; to_fy?: string; policy_class?: string; limit?: number },
  asOf: string,
) {
  const status = args.status ?? "all";
  if (!(CLAIM_STATUS_FILTERS as readonly string[]).includes(status)) throw new InputError(`status must be one of ${CLAIM_STATUS_FILTERS.join(", ")}.`);
  const sortBy = args.sort_by ?? "incurred";
  if (!(CLAIM_SORTS as readonly string[]).includes(sortBy)) throw new InputError(`sort_by must be one of ${CLAIM_SORTS.join(", ")}.`);
  const limit = checkInt(args.limit ?? 10, 1, MAX_LIST, "limit");
  const start = args.from_fy ? readFy(args.from_fy, "from_fy") : null;
  const end = args.to_fy ? readFy(args.to_fy, "to_fy") : null;
  if (start !== null && end !== null && start > end) throw new InputError("from_fy is after to_fy. Put the earlier year first.");
  const [lk, all] = await Promise.all([Lookup.load(src), src.table("claims")]);
  let className: string | null = null;
  if (args.policy_class) {
    const m = matchClass(lk, str(args.policy_class));
    if (!m.name) return { found: false, policy_class: args.policy_class, message: `No single policy class matches '${args.policy_class}'.`, classes: m.candidates };
    className = m.name;
  }
  const rows = all
    .filter((c) => c.status !== "draft" && day(c.date_of_loss) <= asOf)
    .filter((c) => (status === "open" ? OPEN.includes(str(c.status)) : status === "closed" ? !OPEN.includes(str(c.status)) : true))
    .filter((c) => {
      const y = fyStartYear(day(c.date_of_loss));
      return (start === null || y >= start) && (end === null || y <= end);
    })
    .filter((c) => !className || lk.className(lk.policyById.get(str(c.policy_id))) === className)
    .map((c) => {
      const loss = day(c.date_of_loss);
      const dti = c.intimation_date ? daysBetween(loss, day(c.intimation_date)) : null;
      return {
        claim_no: str(c.claim_no),
        class: lk.className(lk.policyById.get(str(c.policy_id))),
        status: str(c.status),
        date_of_loss: loss,
        fy_of_loss: fyOfIso(loss),
        cause: c.cause_of_loss ?? null,
        days_to_intimate: dti,
        delayed_intimation: dti !== null && dti > DELAY_DAYS,
        paid_cr: cr(c.paid),
        outstanding_cr: cr(outstanding(c)),
        incurred_cr: cr(incurred(c)),
        _inc: incurred(c),
        ...(OPEN.includes(str(c.status)) ? { days_open: daysBetween(loss, asOf) } : {}),
      };
    })
    .filter((r) => !args.delayed_only || r.delayed_intimation);
  const sorted = rows.sort((a, b) =>
    sortBy === "incurred" ? b._inc - a._inc : sortBy === "date_of_loss" ? b.date_of_loss.localeCompare(a.date_of_loss) : (b.days_to_intimate ?? -1) - (a.days_to_intimate ?? -1),
  );
  return {
    as_of: asOf,
    filters: { status, delayed_only: Boolean(args.delayed_only), sort_by: sortBy, from_fy: start !== null ? fyLabel(start) : null, to_fy: end !== null ? fyLabel(end) : null, policy_class: className },
    matching: sorted.length,
    total_incurred_cr: cr(sorted.reduce((s, r) => s + r._inc, 0)),
    claims: sorted.slice(0, limit).map(({ _inc, ...r }) => {
      void _inc;
      return r;
    }),
    note: `Delayed = intimated more than ${DELAY_DAYS} days after the loss. Draft claims are not included.`,
  };
}

// ---------------------------------------------------------------------------
// 7. compare_premium_rates (assistant only: rate change across classes)
// ---------------------------------------------------------------------------

export async function comparePremiumRates(src: TableSource, args: { years: number }) {
  const years = checkInt(args.years, 1, MAX_TREND_YEARS, "years");
  const lk = await Lookup.load(src, { premiums: true });
  const names = Array.from(new Set(lk.classById.values())).sort();
  const rows = names.map((name) => {
    const byFy = classByFy(lk, name);
    const fys = Array.from(byFy.keys()).sort();
    if (fys.length < 2) return { class: name, from: fys[0] ?? null, to: fys[0] ?? null, rate_change_pct: null, premium_change_pct: null, note: "Not enough premium history." };
    const to = fys.at(-1)!;
    const from = fys[Math.max(0, fys.length - 1 - years)];
    const a = byFy.get(from)!;
    const b = byFy.get(to)!;
    const rate = (x: FyAgg) => (x.sumInsured ? x.premium / x.sumInsured : null);
    const ra = rate(a);
    const rb = rate(b);
    return {
      class: name,
      from,
      to,
      rate_from_pct: ra !== null ? Math.round(ra * 100 * 10_000) / 10_000 : null,
      rate_to_pct: rb !== null ? Math.round(rb * 100 * 10_000) / 10_000 : null,
      rate_change_pct: ra !== null && rb !== null ? pct(rb, ra) : null,
      premium_from_cr: cr(a.premium),
      premium_to_cr: cr(b.premium),
      premium_change_pct: pct(b.premium, a.premium),
      sum_insured_change_pct: a.sumInsured && b.sumInsured ? pct(b.sumInsured, a.sumInsured) : null,
    };
  });
  rows.sort((x, y) => (y.rate_change_pct ?? -Infinity) - (x.rate_change_pct ?? -Infinity) || x.class.localeCompare(y.class));
  return {
    years,
    basis: `Rate = premium ÷ sum insured for the class. Change from the FY ${years} year${years === 1 ? "" : "s"} before the latest to the latest FY.`,
    classes: rows,
  };
}
