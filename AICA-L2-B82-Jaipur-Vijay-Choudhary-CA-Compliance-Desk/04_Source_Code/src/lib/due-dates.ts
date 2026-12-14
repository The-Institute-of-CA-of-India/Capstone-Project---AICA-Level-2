/**
 * Which filings should exist, and when each is due. Pure functions: no database.
 *
 * - A period starts on the 1st of a month. Quarters and years follow the Indian
 *   financial year (April to March).
 * - Due month = last month of the period + due_month_offset.
 */
import { addMonths, clampedDate, type IsoDate, monthName, parts, startOfMonth } from "./dates";

export type Frequency = "monthly" | "quarterly" | "annual" | "per_client";

export type Compliance = {
  id: string;
  frequency: Frequency;
  due_day: number | null;
  due_month_offset: number;
  active: boolean;
};

export type DueException = {
  compliance_id: string;
  /** Month in which the period starts. */
  period_month: number;
  due_day: number;
  due_month_offset: number;
};

export type ClientRule = {
  client_id: string;
  compliance_id: string;
  /** Null: follow the client's type. */
  applies: boolean | null;
  due_day: number | null;
  due_month: number | null;
};

export type ClientInfo = {
  id: string;
  type_id: string | null;
  active: boolean;
  /** Nothing due before this date is created. */
  track_from: IsoDate;
};

export type Override = {
  compliance_id: string;
  period_start: IsoDate;
  due_date: IsoDate;
  reason: string;
};

export type Expected = {
  client_id: string;
  compliance_id: string;
  period_start: IsoDate;
  rule_due_date: IsoDate;
  due_date: IsoDate;
  override_reason: string | null;
};

export const HORIZON_MONTHS = 12;

const PERIOD_MONTHS: Record<Frequency, number> = {
  monthly: 1,
  quarterly: 3,
  annual: 12,
  per_client: 12,
};

/** The start of the period containing `date`. */
export function periodStartOf(date: IsoDate, frequency: Frequency): IsoDate {
  const { month } = parts(date);
  const length = PERIOD_MONTHS[frequency];
  const monthsIn = (month - 4 + 12) % length;
  return addMonths(startOfMonth(date), -monthsIn);
}

export function periodLabel(periodStart: IsoDate, frequency: Frequency): string {
  const { year, month } = parts(periodStart);
  if (frequency === "monthly") return `${monthName(month)} ${year}`;
  if (frequency === "quarterly") return `${monthName(month)}–${monthName(month + 2)} ${year}`;
  return `FY ${year}-${String((year + 1) % 100).padStart(2, "0")}`;
}

/** Null when no date can be worked out, e.g. a per-client rule not filled in. */
export function ruleDueDate(
  compliance: Compliance,
  periodStart: IsoDate,
  exceptions: readonly DueException[] = [],
  clientRule?: ClientRule,
): IsoDate | null {
  const start = parts(periodStart);

  if (compliance.frequency === "per_client") {
    if (!clientRule?.due_day || !clientRule.due_month) return null;
    // First such date after the financial year ends.
    const year = clientRule.due_month >= 4 ? start.year + 1 : start.year + 2;
    return clampedDate(year, clientRule.due_month, clientRule.due_day);
  }

  const exception = exceptions.find(
    (e) => e.compliance_id === compliance.id && e.period_month === start.month,
  );
  const day = clientRule?.due_day ?? exception?.due_day ?? compliance.due_day;
  if (!day) return null;
  const offset = exception?.due_month_offset ?? compliance.due_month_offset;
  const lastMonth = start.month + PERIOD_MONTHS[compliance.frequency] - 1;
  return clampedDate(start.year, lastMonth + offset, day);
}

/** Compliances that apply: the client's type, then the client's own additions and removals. */
export function applicableCompliances(
  client: ClientInfo,
  compliances: readonly Compliance[],
  typeCompliances: readonly { type_id: string; compliance_id: string }[],
  clientRules: readonly ClientRule[],
): { compliance: Compliance; rule?: ClientRule }[] {
  const fromType = new Set(
    typeCompliances.filter((t) => t.type_id === client.type_id).map((t) => t.compliance_id),
  );
  return compliances.flatMap((compliance) => {
    const rule = clientRules.find(
      (r) => r.client_id === client.id && r.compliance_id === compliance.id,
    );
    const applies = rule?.applies ?? fromType.has(compliance.id);
    return compliance.active && applies ? [{ compliance, rule }] : [];
  });
}

export type Rules = {
  compliances: readonly Compliance[];
  typeCompliances: readonly { type_id: string; compliance_id: string }[];
  exceptions: readonly DueException[];
  clientRules: readonly ClientRule[];
  overrides: readonly Override[];
};

/** Every filing due from the client's tracking date to 12 months ahead. */
export function expectedFilings(client: ClientInfo, rules: Rules, today: IsoDate): Expected[] {
  if (!client.active) return [];
  const horizon = addMonths(today, HORIZON_MONTHS);
  const result: Expected[] = [];

  for (const { compliance, rule } of applicableCompliances(
    client,
    rules.compliances,
    rules.typeCompliances,
    rules.clientRules,
  )) {
    const step = PERIOD_MONTHS[compliance.frequency];
    // A due date can trail its period start by up to three years.
    let period = periodStartOf(addMonths(client.track_from, -36), compliance.frequency);
    for (; period <= horizon; period = addMonths(period, step)) {
      const ruleDate = ruleDueDate(compliance, period, rules.exceptions, rule);
      if (!ruleDate) break;
      const override = rules.overrides.find(
        (o) => o.compliance_id === compliance.id && o.period_start === period,
      );
      const due = override?.due_date ?? ruleDate;
      if (due < client.track_from || due > horizon) continue;
      result.push({
        client_id: client.id,
        compliance_id: compliance.id,
        period_start: period,
        rule_due_date: ruleDate,
        due_date: due,
        override_reason: override?.reason ?? null,
      });
    }
  }
  return result;
}
