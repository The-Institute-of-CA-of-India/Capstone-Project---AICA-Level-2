import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { buildDraftRows, draftUrgency, type DraftRecord } from "@/lib/claims/drafts";

// The n8n "Build draft claim" Code node, run the way n8n runs it: a function body
// with $input and $(). Deadline = date of loss + notification days of the policy.
const here = path.dirname(fileURLToPath(import.meta.url));
const NODE = readFileSync(path.resolve(here, "../../../n8n/code/build_draft_claim.js"), "utf8");

type Row = Record<string, unknown>;
function buildDraft(dateOfLoss: string | null, days: number | null, config: Row = {}) {
  const match: Row = {
    policy_reference: "IG/OFF/2025-26/0001", date_of_loss: dateOfLoss, policy_id: "00000000-0000-4000-8000-000000000001",
    policy_no: "IG/OFF/2025-26/0001", insured_entity: "Test Ltd", period_start: "2023-04-01", period_end: "2027-03-31",
    covers_loss_date: Boolean(dateOfLoss), class_name: "Offshore Property/OEE", class_code: "OFF", broker: "Broker", lead_insurer: "Insurer",
    notification_days: days, notification_basis: days === null ? null : "policy register", notification_source_clause: null,
    notification_source_page: null, existing_claim_no: null,
  };
  const item = (value: unknown, sourceText: string) => ({ value, source_text: sourceText, page: 1, provenance_check: "verified" });
  const ai = {
    date_of_loss: dateOfLoss ? item(dateOfLoss, "loss date") : null,
    location: item("Plant", "Plant"),
    cause: item("Fire", "Fire"),
    description: item("A fire.", "A fire."),
    estimated_loss: item(65_000_000, "INR 6.5 crore"),
    policy_reference: item("IG/OFF/2025-26/0001", "IG/OFF/2025-26/0001"),
    warnings: [],
  };
  const email = { subject: "Incident", sender: "a@example.com", sent_at: null, message_id: "<m1@example.com>" };
  const cfg = { reviewTo: "me@example.com", reviewFrom: "me@example.com", appUrl: "", defaultNotificationDays: "", asOf: "", ...config };
  const nodes: Record<string, Row> = { Config: cfg, "Extract incident (AI API)": ai, "Prepare email": email };
  const run = new Function("$input", "$", NODE) as (i: unknown, d: unknown) => { json: Row }[];
  return run({ all: () => [{ json: match }] }, (name: string) => ({ first: () => ({ json: nodes[name] }), itemMatching: () => ({ json: nodes[name] }) }))[0]?.json;
}

describe("notification deadline = date of loss + notification days", () => {
  it.each([
    ["2026-03-10", 30, "2026-04-09"], // across a month end and the FY boundary
    ["2026-03-31", 1, "2026-04-01"],
    ["2025-12-20", 30, "2026-01-19"], // across a year end
    ["2024-02-15", 14, "2024-02-29"], // leap year
    ["2025-02-15", 14, "2025-03-01"], // not a leap year
    ["2026-03-10", 3, "2026-03-13"],
  ] as const)("loss on %s with %i days -> notify by %s", (loss, days, deadline) => {
    const d = buildDraft(loss, days)!;
    expect(d.ready).toBe(true);
    expect(d.notificationDeadline).toBe(deadline);
    expect(d.notificationDays).toBe(days);
  });

  it("uses the Config default only when the policy has no period, and labels it", () => {
    expect(buildDraft("2026-03-10", null)!.ready).toBe(false);
    const d = buildDraft("2026-03-10", null, { defaultNotificationDays: "7" })!;
    expect(d.notificationDeadline).toBe("2026-03-17");
    expect(String(d.notificationBasis)).toMatch(/^DEFAULT/);
  });

  it("does not make a deadline without a date of loss", () => {
    const d = buildDraft(null, 30)!;
    expect(d.ready).toBe(false);
    expect(d.notificationDeadline).toBeUndefined();
  });

  it("says how many days are left, or that the deadline has passed", () => {
    expect(String(buildDraft("2026-03-10", 30, { asOf: "2026-03-12" })!.subject)).toContain("(28 days left)");
    expect(String(buildDraft("2026-03-10", 30, { asOf: "2026-04-07" })!.subject)).toContain("(URGENT: 2 days left)");
    expect(String(buildDraft("2026-03-10", 30, { asOf: "2026-04-09" })!.subject)).toContain("(URGENT: 0 days left)");
    expect(String(buildDraft("2026-03-10", 30, { asOf: "2026-04-10" })!.subject)).toContain("(OVERDUE by 1 day)");
  });
});

describe("draft claims list on /claims", () => {
  const draft = (id: string, deadline: string | null): DraftRecord => ({
    id, claimNo: `DRAFT/${id}`, policyId: "p", policyNo: "IG/OFF/2025-26/0001", className: "Offshore", insured: "X", dateOfLoss: "2026-03-10",
    cause: "Fire", location: null, description: null, estimatedLoss: null, notificationDays: 30, notificationBasis: "policy register",
    notificationDeadline: deadline, createdAt: "", ai: {},
  });

  it("counts days left to the deadline and bands urgency (overdue < 0, urgent <= 3, soon <= 7)", () => {
    const rows = buildDraftRows([draft("a", "2026-04-09"), draft("b", "2026-03-30"), draft("c", null)], "2026-03-31", []);
    expect(rows.map((r) => [r.id, r.daysLeft, r.urgency])).toEqual([
      ["b", -1, "overdue"],
      ["a", 9, "ok"],
      ["c", null, "unknown"],
    ]);
    expect([0, 3, 4, 7, 8].map(draftUrgency)).toEqual(["urgent", "urgent", "soon", "soon", "ok"]);
  });
});
