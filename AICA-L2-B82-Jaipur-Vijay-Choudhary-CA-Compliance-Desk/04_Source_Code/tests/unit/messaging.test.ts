import { describe, expect, it } from "vitest";
import type { Filing } from "@/lib/data";
import { whatsappLink } from "@/lib/messaging/channel";
import { composeReminder } from "@/lib/messaging/compose";
import { planQueue } from "@/lib/messaging/plan-queue";
import { fillTemplate, unknownPlaceholders } from "@/lib/messaging/templates";

// All names and numbers are invented.
const filing: Filing = {
  id: "f1",
  client_id: "c1",
  period_start: "2026-11-01",
  due_date: "2026-12-11",
  rule_due_date: "2026-12-11",
  override_reason: null,
  status: "pending",
  filed_on: null,
  ack_no: null,
  clients: { firm_name: "Example Traders", proprietor_name: "नमूना", mobile: "919000000000", active: true },
  compliance_types: { code: "GSTR1", name: "GSTR-1", frequency: "monthly" },
};

describe("placeholders", () => {
  it("fills Hindi, English and emoji text", () => {
    const text = fillTemplate("नमस्ते {name} 🙏 {compliance} {period} due {due_date}. {name}", {
      name: "नमूना",
      compliance: "GSTR-1",
      period: "Nov 2026",
      due_date: "11 Dec 2026",
    });
    expect(text).toBe("नमस्ते नमूना 🙏 GSTR-1 Nov 2026 due 11 Dec 2026. नमूना");
  });

  it("refuses to leave a placeholder unfilled", () => {
    expect(() => fillTemplate("Pay {amount}", {})).toThrow("{amount}");
    expect(() => fillTemplate("{constructor}", {})).toThrow();
  });

  it("does not treat inserted values as placeholders", () => {
    expect(fillTemplate("{name}", { name: "{due_date}" })).toBe("{due_date}");
  });

  it("reports typing mistakes and wrong-kind placeholders", () => {
    expect(unknownPlaceholders("{name} {duedate} {amount}", "compliance")).toEqual(["duedate", "amount"]);
    expect(unknownPlaceholders("{name} {amount}", "payment")).toEqual([]);
  });
});

describe("composing", () => {
  const templates = [
    { key: "default", body: "Default {compliance}" },
    { key: "GSTR1", body: "{name}, {firm}: {period} by {due_date}" },
  ];

  it("uses the compliance's own template with the current due date", () => {
    expect(composeReminder(filing, templates)).toMatchObject({
      text: "नमूना, Example Traders: Nov 2026 by 11 Dec 2026",
      templateKey: "GSTR1",
    });
  });

  it("falls back to the default template and the firm name", () => {
    const other = { ...filing, compliance_types: { ...filing.compliance_types, code: "OTHER" } };
    expect(composeReminder(other, templates)).toMatchObject({ text: "Default GSTR-1" });
    const noProprietor = { ...filing, clients: { ...filing.clients, proprietor_name: " " } };
    expect(composeReminder(noProprietor, templates)).toMatchObject({
      text: expect.stringContaining("Example Traders, Example Traders"),
    });
  });

  it("explains why it cannot compose", () => {
    const noMobile = { ...filing, clients: { ...filing.clients, mobile: null } };
    expect(composeReminder(noMobile, templates)).toEqual({ problem: "This client has no mobile number" });
  });

  it("builds a wa.me link that survives Hindi, emoji, & and new lines", () => {
    const text = "नमस्ते 🙏\nA & B #1";
    const url = whatsappLink.link!({ phone: "919000000000", text, templateKey: "x", values: {} });
    expect(url.startsWith("https://wa.me/919000000000?text=")).toBe(true);
    expect(new URL(url).searchParams.get("text")).toBe(text);
  });
});

describe("queue planning", () => {
  const now = new Date("2026-12-10T03:30:00Z");
  const candidate = (id: string, mobile: string | null = "919000000000") => ({
    id,
    client_id: "c1",
    clients: { mobile },
  });
  const past = (filing_id: string, status: string, daysAgo: number) => ({
    filing_id,
    status,
    queued_at: new Date(now.getTime() - daysAgo * 86_400_000).toISOString(),
  });
  const ids = (r: ReturnType<typeof planQueue>) => r.queue.map((c) => c.id);

  it("never queues the same filing twice", () => {
    const result = planQueue([candidate("a")], [past("a", "queued", 30)], { automatic: false, now });
    expect(result).toMatchObject({ queue: [], alreadyQueued: 1 });
  });

  it("repeats automatically only after three days, even if removed", () => {
    const history = [past("sent", "sent", 1), past("removed", "cancelled", 2), past("old", "sent", 4)];
    const all = [candidate("sent"), candidate("removed"), candidate("old")];
    expect(ids(planQueue(all, history, { automatic: true, now }))).toEqual(["old"]);
    expect(ids(planQueue(all, history, { automatic: false, now }))).toEqual(["sent", "removed", "old"]);
  });

  it("counts clients without a mobile number instead of queueing them", () => {
    const result = planQueue([candidate("a", null), candidate("b")], [], { automatic: true, now });
    expect(ids(result)).toEqual(["b"]);
    expect(result.withoutMobile).toBe(1);
  });
});
