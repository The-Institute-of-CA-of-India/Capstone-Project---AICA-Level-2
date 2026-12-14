/**
 * Compares the filings that should exist with those that do.
 *
 * - Filed and "not applicable" rows are never changed.
 * - Pending rows follow the current rules and extensions.
 * - A pending row that no longer applies is removed only if it is not yet due and
 *   nobody has queued or sent a reminder for it. Anything already due stays
 *   visible until a person deals with it.
 */
import type { IsoDate } from "./dates";
import type { Expected } from "./due-dates";

export type Existing = {
  id: string;
  client_id: string;
  compliance_id: string;
  period_start: IsoDate;
  rule_due_date: IsoDate;
  due_date: IsoDate;
  override_reason: string | null;
  status: "pending" | "filed" | "not_applicable";
};

export type DateChange = Pick<Expected, "rule_due_date" | "due_date" | "override_reason"> & {
  ids: string[];
};

const key = (f: { client_id: string; compliance_id: string; period_start: string }) =>
  `${f.client_id}|${f.compliance_id}|${f.period_start}`;

export function reconcile(
  expected: readonly Expected[],
  existing: readonly Existing[],
  today: IsoDate,
  withReminders: ReadonlySet<string> = new Set(),
) {
  const wanted = new Map(expected.map((e) => [key(e), e]));
  const present = new Set(existing.map(key));
  const changes = new Map<string, DateChange>();
  const remove: string[] = [];

  for (const row of existing) {
    if (row.status !== "pending") continue;
    const target = wanted.get(key(row));
    if (!target) {
      if (row.due_date >= today && !withReminders.has(row.id)) remove.push(row.id);
      continue;
    }
    const { rule_due_date, due_date, override_reason } = target;
    if (
      row.rule_due_date === rule_due_date &&
      row.due_date === due_date &&
      row.override_reason === override_reason
    ) {
      continue;
    }
    const group = `${rule_due_date}|${due_date}|${override_reason}`;
    const change = changes.get(group) ?? { rule_due_date, due_date, override_reason, ids: [] };
    change.ids.push(row.id);
    changes.set(group, change);
  }

  return {
    insert: expected.filter((e) => !present.has(key(e))),
    update: [...changes.values()],
    remove,
  };
}
