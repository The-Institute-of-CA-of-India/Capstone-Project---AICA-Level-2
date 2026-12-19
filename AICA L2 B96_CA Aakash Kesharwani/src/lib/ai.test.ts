import { afterEach, describe, expect, it, vi } from "vitest";
import { makeBrief, triageNext } from "./ai";

afterEach(() => vi.unstubAllGlobals());

describe("triage service recovery", () => {
  it("uses Demo AI when the server explicitly reports unconfigured prototype mode", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ mode: "demo", reason: "not_configured" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const result = await triageNext("English", [], "GST notice", 0);
    expect(result.source).toBe("demo");
    expect(result.data.length).toBeGreaterThan(0);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("continues with a demo question when the service returns 503", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: "SARVAM_API_KEY not configured" }), { status: 503 })));
    const result = await triageNext("English", [], "GST notice", 0);
    expect(result.source).toBe("demo");
    expect(result.data.length).toBeGreaterThan(0);
  });

  it("preserves the client's answers in a demo brief when the service is unavailable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ mode: "demo", reason: "not_configured" }), { status: 200 })));
    const result = await makeBrief({
      clientName: "Test Client", city: "Raipur", language: "English", problem: "GST notice", category: "ca",
      history: [
        { role: "user", text: "Reply by December 15" },
        { role: "user", text: "FY 2025-26, Rs 10000" },
        { role: "user", text: "Notice and invoices" },
      ],
    });
    expect(result.source).toBe("demo");
    expect(result.data.keyFacts).toContain("Notice / matter & deadline: Reply by December 15");
    expect(result.data.documentsAvailable).toEqual(["Notice and invoices"]);
  });
});