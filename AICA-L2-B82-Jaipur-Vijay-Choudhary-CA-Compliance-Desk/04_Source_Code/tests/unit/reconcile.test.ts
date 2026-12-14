import { describe, expect, it } from "vitest";
import type { Expected } from "@/lib/due-dates";
import { type Existing, reconcile } from "@/lib/reconcile";

const expected = (period_start: string, due_date: string, over: Partial<Expected> = {}): Expected => ({
  client_id: "c1",
  compliance_id: "gstr1",
  period_start,
  rule_due_date: due_date,
  due_date,
  override_reason: null,
  ...over,
});

const row = (id: string, e: Expected, status: Existing["status"] = "pending"): Existing => ({
  ...e,
  id,
  status,
});

const today = "2026-12-10";
const nov = expected("2026-11-01", "2026-12-11");
const oct = expected("2026-10-01", "2026-11-11");

describe("reconcile", () => {
  it("does nothing the second time", () => {
    const result = reconcile([nov], [row("a", nov)], today);
    expect(result).toEqual({ insert: [], update: [], remove: [] });
  });

  it("inserts only what is missing", () => {
    expect(reconcile([oct, nov], [row("a", oct, "filed")], today).insert).toEqual([nov]);
  });

  it("never touches filed or not-applicable rows", () => {
    const changed = expected("2026-11-01", "2026-12-20");
    for (const status of ["filed", "not_applicable"] as const) {
      expect(reconcile([changed], [row("a", nov, status)], today).update).toEqual([]);
      expect(reconcile([], [row("a", nov, status)], today).remove).toEqual([]);
    }
  });

  it("moves pending rows to an extended date, overdue ones included", () => {
    const extended = { ...oct, due_date: "2026-12-31", override_reason: "Extended" };
    expect(reconcile([extended], [row("a", oct)], today).update).toEqual([
      { rule_due_date: "2026-11-11", due_date: "2026-12-31", override_reason: "Extended", ids: ["a"] },
    ]);
  });

  it("removes only future rows that no longer apply and have no reminders", () => {
    const rows = [row("overdue", oct), row("future", nov)];
    expect(reconcile([], rows, today).remove).toEqual(["future"]);
    expect(reconcile([], rows, today, new Set(["future"])).remove).toEqual([]);
  });
});
