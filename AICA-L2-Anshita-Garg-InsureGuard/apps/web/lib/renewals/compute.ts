/**
 * Pure calculations for /renewals. No Supabase or React imports, so the logic
 * can be tested against SQL outside Next.js.
 *
 *   * Days remaining = period_end minus the as-at date (0 = expires today).
 *   * RAG: red ≤ 30 days, amber ≤ 60, yellow ≤ 90, green beyond. A policy past
 *     its end date whose checklist is not complete is "lapsed".
 *   * The window is the next 12 months (0–365 days), plus lapsed policies.
 *     Cancelled and renewed policies are left out.
 *   * Each checklist step has a target date a fixed number of days before
 *     expiry; an open step past that date is overdue.
 */

import { daysBetween } from "../claims/compute";
import type { LayerRecord, PolicyRecord, PremiumRecord } from "../policies/compute";

export const WINDOW_DAYS = 365;
export const NOTE_MAX = 500;

export const RENEWAL_STEPS = [
  {
    key: "info_to_broker",
    label: "Information to broker",
    hint: "Renewal proposal, exposure values and 5-year claims history sent to the broker.",
    daysBefore: 90,
  },
  {
    key: "quotes_received",
    label: "Quotes received",
    hint: "Quotes in from the lead and follow markets.",
    daysBefore: 45,
  },
  {
    key: "terms_finalised",
    label: "Terms finalised",
    hint: "Rate, deductible, sub-limits and panel shares agreed.",
    daysBefore: 30,
  },
  {
    key: "approval",
    label: "Approval",
    hint: "Internal sign-off on terms and premium.",
    daysBefore: 21,
  },
  {
    key: "cover_note",
    label: "Cover note",
    hint: "Cover note or confirmation of cover received from the lead insurer.",
    daysBefore: 7,
  },
  {
    key: "premium_paid",
    label: "Premium paid",
    hint: "Premium must reach insurers before cover starts (Insurance Act, s. 64VB).",
    daysBefore: 0,
  },
] as const;

export type StepKey = (typeof RENEWAL_STEPS)[number]["key"];
export const STEP_KEYS = RENEWAL_STEPS.map((s) => s.key) as StepKey[];
export const isStepKey = (v: unknown): v is StepKey => typeof v === "string" && (STEP_KEYS as string[]).includes(v);

export type RenewalRag = "lapsed" | "red" | "amber" | "yellow" | "green";
export const RAG_ORDER: RenewalRag[] = ["lapsed", "red", "amber", "yellow", "green"];

export function renewalRag(days: number): RenewalRag {
  if (days < 0) return "lapsed";
  if (days <= 30) return "red";
  if (days <= 60) return "amber";
  if (days <= 90) return "yellow";
  return "green";
}

/** Policies that no longer need renewing. */
const EXCLUDED_STATUSES = new Set(["cancelled", "renewed"]);

export type TaskRecord = {
  policyId: string;
  termEnd: string;
  step: string;
  done: boolean;
  doneAt: string | null;
  note: string | null;
  updatedAt: string | null;
};

export type StepState = {
  key: StepKey;
  label: string;
  hint: string;
  dueDate: string;
  /** Days from the as-at date to the target date (negative = past). */
  dueInDays: number;
  done: boolean;
  doneAt: string | null;
  note: string | null;
  overdue: boolean;
};

export type RenewalRow = {
  id: string;
  policyNo: string;
  className: string;
  insuredEntity: string;
  brokerName: string | null;
  leadInsurer: string | null;
  status: string;
  termEnd: string;
  daysLeft: number;
  rag: RenewalRag;
  latestFy: string | null;
  premium: number | null;
  sumInsured: number | null;
  steps: StepState[];
  doneCount: number;
  overdueCount: number;
  complete: boolean;
  nextStep: StepState | null;
};

function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + days)).toISOString().slice(0, 10);
}

export function buildSteps(termEnd: string, tasks: TaskRecord[], asOf: string): StepState[] {
  const byStep = new Map(tasks.filter((t) => t.termEnd === termEnd).map((t) => [t.step, t]));
  return RENEWAL_STEPS.map((s) => {
    const t = byStep.get(s.key);
    const dueDate = addDays(termEnd, -s.daysBefore);
    const done = t?.done ?? false;
    return {
      key: s.key,
      label: s.label,
      hint: s.hint,
      dueDate,
      dueInDays: daysBetween(asOf, dueDate),
      done,
      doneAt: t?.doneAt ?? null,
      note: t?.note ?? null,
      overdue: !done && dueDate < asOf,
    };
  });
}

export function buildRenewals(
  policies: PolicyRecord[],
  layers: LayerRecord[],
  premiums: PremiumRecord[],
  tasks: TaskRecord[],
  asOf: string,
): RenewalRow[] {
  const tasksBy = new Map<string, TaskRecord[]>();
  for (const t of tasks) tasksBy.set(t.policyId, [...(tasksBy.get(t.policyId) ?? []), t]);

  const rows: RenewalRow[] = [];
  for (const p of policies) {
    if (EXCLUDED_STATUSES.has(p.status)) continue;
    const days = daysBetween(asOf, p.periodEnd);
    if (days > WINDOW_DAYS) continue;

    const steps = buildSteps(p.periodEnd, tasksBy.get(p.id) ?? [], asOf);
    const doneCount = steps.filter((s) => s.done).length;
    const complete = doneCount === steps.length;
    // Past its end date with the checklist complete = renewed; nothing to chase.
    if (days < 0 && complete) continue;

    const latest = premiums.filter((x) => x.policyId === p.id).sort((a, b) => a.fy.localeCompare(b.fy)).at(-1) ?? null;
    const lead = layers.filter((l) => l.policyId === p.id && l.role === "lead").sort((a, b) => a.layerFrom - b.layerFrom)[0];
    rows.push({
      id: p.id,
      policyNo: p.policyNo,
      className: p.className,
      insuredEntity: p.insuredEntity,
      brokerName: p.brokerName,
      leadInsurer: lead?.insurer ?? null,
      status: p.status,
      termEnd: p.periodEnd,
      daysLeft: days,
      rag: renewalRag(days),
      latestFy: latest?.fy ?? null,
      premium: latest?.premium ?? null,
      sumInsured: latest?.sumInsured ?? null,
      steps,
      doneCount,
      overdueCount: steps.filter((s) => s.overdue).length,
      complete,
      nextStep: steps.find((s) => !s.done) ?? null,
    });
  }
  return rows.sort((a, b) => a.daysLeft - b.daysLeft || a.policyNo.localeCompare(b.policyNo));
}

export type RenewalSummary = {
  counts: Record<RenewalRag, number>;
  total: number;
  /** Expiring premium (latest FY) of policies due within 90 days. */
  premiumWithin90: number;
  countWithin90: number;
  overdueSteps: number;
  /** Policies due within 90 days whose checklist is complete. */
  readyWithin90: number;
};

export function summarise(rows: RenewalRow[]): RenewalSummary {
  const counts = Object.fromEntries(RAG_ORDER.map((r) => [r, 0])) as Record<RenewalRag, number>;
  for (const r of rows) counts[r.rag]++;
  const within90 = rows.filter((r) => r.daysLeft >= 0 && r.daysLeft <= 90);
  return {
    counts,
    total: rows.length,
    premiumWithin90: within90.reduce((a, r) => a + (r.premium ?? 0), 0),
    countWithin90: within90.length,
    overdueSteps: rows.reduce((a, r) => a + r.overdueCount, 0),
    readyWithin90: within90.filter((r) => r.complete).length,
  };
}

// ---------------------------------------------------------------------------
// Timeline and calendar layout
// ---------------------------------------------------------------------------

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export type MonthTick = { key: string; label: string; short: string; offset: number };

/** First day of each month inside the window, as a fraction of the 365-day track. */
export function monthTicks(asOf: string): MonthTick[] {
  const [y, m] = asOf.split("-").map(Number);
  const ticks: MonthTick[] = [];
  for (let i = 1; i <= 13; i++) {
    const d = new Date(Date.UTC(y, m - 1 + i, 1));
    const iso = d.toISOString().slice(0, 10);
    const off = daysBetween(asOf, iso);
    if (off > WINDOW_DAYS) break;
    ticks.push({
      key: iso.slice(0, 7),
      label: `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`,
      short: `${MONTHS[d.getUTCMonth()].slice(0, 3)}${d.getUTCMonth() === 0 ? ` ${String(d.getUTCFullYear()).slice(2)}` : ""}`,
      offset: off / WINDOW_DAYS,
    });
  }
  return ticks;
}

export type CalendarDay = { day: number; iso: string; inWindow: boolean; isAsOf: boolean; rows: RenewalRow[] };

export type CalendarMonth = {
  key: string;
  label: string;
  /** Blank cells before day 1 in a Monday-first week. */
  lead: number;
  days: CalendarDay[];
  rows: RenewalRow[];
};

/** Every calendar month touched by the window, from the as-at month on. */
export function calendarMonths(rows: RenewalRow[], asOf: string): CalendarMonth[] {
  const end = addDays(asOf, WINDOW_DAYS);
  const byDate = new Map<string, RenewalRow[]>();
  for (const r of rows) if (r.daysLeft >= 0) byDate.set(r.termEnd, [...(byDate.get(r.termEnd) ?? []), r]);

  const [y, m] = asOf.split("-").map(Number);
  const months: CalendarMonth[] = [];
  for (let i = 0; ; i++) {
    const first = new Date(Date.UTC(y, m - 1 + i, 1));
    const firstIso = first.toISOString().slice(0, 10);
    if (firstIso > end) break;
    const year = first.getUTCFullYear();
    const month = first.getUTCMonth();
    const count = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
    const days: CalendarDay[] = [];
    for (let d = 1; d <= count; d++) {
      const iso = `${firstIso.slice(0, 8)}${String(d).padStart(2, "0")}`;
      days.push({ day: d, iso, inWindow: iso >= asOf && iso <= end, isAsOf: iso === asOf, rows: byDate.get(iso) ?? [] });
    }
    months.push({
      key: firstIso.slice(0, 7),
      label: `${MONTHS[month]} ${year}`,
      lead: (first.getUTCDay() + 6) % 7,
      days,
      rows: days.flatMap((d) => d.rows),
    });
  }
  return months;
}
