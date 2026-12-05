import { describe, expect, it } from "vitest";
import { checkRewrite, hasPhoneLike, REWRITE_STYLES, rewritePrompt, verifyNotice } from "../src/shared/aiText";
import { pingAiModel } from "../src/background/aiRule";
import { providerById } from "../src/shared/providers";

// Test fixtures: saara text synthetic hai
describe("AI message help", () => {
  it("builds a prompt for every style and carries the text", () => {
    for (const style of REWRITE_STYLES) expect(rewritePrompt(style.id, "pay GST")).toContain("pay GST");
  });

  it("refuses a rewrite that loses or invents placeholders", () => {
    expect(checkRewrite("Pay {{category}} by {{dueDate}}", "Please pay {{category}} by {{dueDate}}.")).toBeNull();
    expect(checkRewrite("Pay {{category}} by {{dueDate}}", "Please pay soon.")).toMatch(/\{\{category\}\}/);
    expect(checkRewrite("Pay soon", "Pay {{amount}} soon")).toMatch(/\{\{amount\}\}/);
  });

  it("spots phone numbers but not dates", () => {
    expect(hasPhoneLike("call +91 98765 43210")).toBe(true);
    expect(hasPhoneLike("due 2026-12-09 or 09/12/2026")).toBe(false);
  });
});

describe("AI notice reading is never trusted blindly", () => {
  const notice = "Advisory: the last date for filing GSTR-5 for November is 13th December 2026.";
  const answer = (due: string, quote: string) => JSON.stringify({ is_deadline: true, filing: "GSTR-5", due_date: due, quote });

  it("accepts a date whose quoted words really are in the notice", () => {
    expect(verifyNotice(notice, answer("2026-12-13", "13th December 2026"))).toEqual({
      ok: true, filing: "GSTR-5", iso: "2026-12-13", quote: "13th December 2026",
    });
  });

  it("rejects an invented quote or a date that the quote does not show", () => {
    expect(verifyNotice(notice, answer("2026-12-20", "20th December 2026")).ok).toBe(false);
    expect(verifyNotice(notice, answer("2026-12-20", "13th December 2026")).ok).toBe(false);
    expect(verifyNotice(notice, "no json here").ok).toBe(false);
    expect(verifyNotice(notice, JSON.stringify({ is_deadline: false })).ok).toBe(false);
  });
});

describe("provider failures say what happened", () => {
  it("includes the HTTP status for an unexpected error", async () => {
    const provider = providerById("openai")!;
    const fetchFn = (async () => new Response('{"error":{"message":"upstream down"}}', { status: 503 })) as unknown as typeof fetch;
    expect(await pingAiModel(fetchFn, { provider, baseUrl: provider.baseUrl, key: "k".repeat(20), model: "m" })).toEqual({
      ok: false, error: "AI_ERROR", detail: "HTTP 503 upstream down",
    });
  });
});
