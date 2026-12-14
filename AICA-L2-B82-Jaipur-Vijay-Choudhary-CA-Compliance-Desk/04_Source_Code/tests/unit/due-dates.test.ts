import { describe, expect, it } from "vitest";
import { addMonths, dayNote, formatDate, todayInIndia } from "@/lib/dates";
import {
  type ClientInfo,
  type Compliance,
  expectedFilings,
  periodLabel,
  periodStartOf,
  ruleDueDate,
  type Rules,
} from "@/lib/due-dates";

const monthly = (id: string, due_day: number): Compliance => ({
  id,
  frequency: "monthly",
  due_day,
  due_month_offset: 1,
  active: true,
});

const client: ClientInfo = { id: "c1", type_id: "t1", active: true, track_from: "2026-12-01" };

const rules = (over: Partial<Rules> = {}): Rules => ({
  compliances: [monthly("gstr1", 11)],
  typeCompliances: [{ type_id: "t1", compliance_id: "gstr1" }],
  exceptions: [],
  clientRules: [],
  overrides: [],
  ...over,
});

describe("rule due dates", () => {
  it("falls in the month after the period", () => {
    expect(ruleDueDate(monthly("a", 11), "2026-11-01")).toBe("2026-12-11");
    expect(ruleDueDate(monthly("a", 20), "2026-12-01")).toBe("2027-01-20");
  });

  it("clamps to month ends, February and leap years", () => {
    const day31 = monthly("a", 31);
    expect(ruleDueDate(day31, "2026-03-01")).toBe("2026-04-30");
    expect(ruleDueDate(day31, "2027-01-01")).toBe("2027-02-28");
    expect(ruleDueDate(day31, "2028-01-01")).toBe("2028-02-29");
    expect(ruleDueDate(monthly("a", 30), "2100-01-01")).toBe("2100-02-28");
    expect(ruleDueDate(monthly("a", 29), "2000-01-01")).toBe("2000-02-29");
  });

  it("returns to the full day after a short month", () => {
    expect(ruleDueDate(monthly("a", 30), "2027-02-01")).toBe("2027-03-30");
  });

  it("applies a month exception", () => {
    const exceptions = [{ compliance_id: "a", period_month: 3, due_day: 30, due_month_offset: 1 }];
    expect(ruleDueDate(monthly("a", 7), "2027-03-01", exceptions)).toBe("2027-04-30");
    expect(ruleDueDate(monthly("a", 7), "2027-02-01", exceptions)).toBe("2027-03-07");
  });

  it("handles quarters, including a later January-March date", () => {
    const quarterly: Compliance = { ...monthly("q", 31), frequency: "quarterly" };
    const exceptions = [{ compliance_id: "q", period_month: 1, due_day: 31, due_month_offset: 2 }];
    expect(ruleDueDate(quarterly, "2026-04-01", exceptions)).toBe("2026-07-31");
    expect(ruleDueDate(quarterly, "2026-10-01", exceptions)).toBe("2027-01-31");
    expect(ruleDueDate(quarterly, "2027-01-01", exceptions)).toBe("2027-05-31");
  });

  it("dates a per-client rule after the financial year ends", () => {
    const roc: Compliance = { ...monthly("roc", 1), frequency: "per_client", due_day: null };
    const rule = { client_id: "c1", compliance_id: "roc", applies: true, due_day: 30, due_month: 10 };
    expect(ruleDueDate(roc, "2025-04-01", [], rule)).toBe("2026-10-30");
    expect(ruleDueDate(roc, "2025-04-01", [], { ...rule, due_month: 2 })).toBe("2027-02-28");
    expect(ruleDueDate(roc, "2025-04-01")).toBeNull();
  });

  it("follows the Indian financial year", () => {
    expect(periodStartOf("2027-02-15", "quarterly")).toBe("2027-01-01");
    expect(periodStartOf("2026-12-10", "quarterly")).toBe("2026-10-01");
    expect(periodStartOf("2027-02-15", "annual")).toBe("2026-04-01");
    expect(periodLabel("2026-11-01", "monthly")).toBe("Nov 2026");
    expect(periodLabel("2026-10-01", "quarterly")).toBe("Oct–Dec 2026");
    expect(periodLabel("2026-04-01", "annual")).toBe("FY 2026-27");
  });
});

describe("generating filings", () => {
  it("covers a rolling 12 months from the tracking date", () => {
    const filings = expectedFilings(client, rules(), "2026-12-10");
    expect(filings[0]).toMatchObject({ period_start: "2026-11-01", due_date: "2026-12-11" });
    expect(filings.at(-1)).toMatchObject({ due_date: "2027-11-11" });
    expect(filings).toHaveLength(12);
  });

  it("rolls forward as time passes", () => {
    const later = expectedFilings(client, rules(), "2027-01-12");
    expect(later.at(-1)?.due_date).toBe("2028-01-11");
    expect(later[0].due_date).toBe("2026-12-11");
  });

  it("does not move a date that falls on a weekend or holiday", () => {
    const december = expectedFilings(client, rules({ compliances: [monthly("gstr1", 13)] }), "2026-12-10")[0];
    expect(december.due_date).toBe("2026-12-13");
    expect(dayNote(december.due_date, new Map())).toBe("Sunday");
    expect(dayNote("2027-01-26", new Map([["2027-01-26", "Republic Day"]]))).toBe("Holiday: Republic Day");
    expect(dayNote("2026-12-11", new Map())).toBeNull();
  });

  it("applies an extension and keeps the original date alongside", () => {
    const overrides = [
      { compliance_id: "gstr1", period_start: "2026-11-01", due_date: "2026-12-18", reason: "Extended" },
    ];
    expect(expectedFilings(client, rules({ overrides }), "2026-12-10")[0]).toMatchObject({
      rule_due_date: "2026-12-11",
      due_date: "2026-12-18",
      override_reason: "Extended",
    });
  });

  it("lets a client add or remove a compliance", () => {
    const base = { client_id: "c1", due_day: null, due_month: null };
    const compliances = [monthly("gstr1", 11), monthly("pf", 15)];
    const filings = expectedFilings(
      client,
      rules({
        compliances,
        clientRules: [
          { ...base, compliance_id: "gstr1", applies: false },
          { ...base, compliance_id: "pf", applies: true },
        ],
      }),
      "2026-12-10",
    );
    expect(new Set(filings.map((f) => f.compliance_id))).toEqual(new Set(["pf"]));
  });

  it("creates nothing for inactive clients, inactive rules or clients without a type", () => {
    expect(expectedFilings({ ...client, active: false }, rules(), "2026-12-10")).toEqual([]);
    expect(expectedFilings({ ...client, type_id: null }, rules(), "2026-12-10")).toEqual([]);
    const off = rules({ compliances: [{ ...monthly("gstr1", 11), active: false }] });
    expect(expectedFilings(client, off, "2026-12-10")).toEqual([]);
  });
});

describe("India dates", () => {
  it("changes day at midnight in India, not in UTC", () => {
    expect(todayInIndia(new Date("2026-12-10T18:29:00Z"))).toBe("2026-12-10");
    expect(todayInIndia(new Date("2026-12-10T18:31:00Z"))).toBe("2026-12-11");
  });
  it("displays as 11 Dec 2026", () => {
    expect(formatDate("2026-12-11")).toBe("11 Dec 2026");
    expect(formatDate("2026-09-01")).toBe("1 Sep 2026");
  });
  it("adds months without overflowing short ones", () => {
    expect(addMonths("2027-01-31", 1)).toBe("2027-02-28");
  });
});
