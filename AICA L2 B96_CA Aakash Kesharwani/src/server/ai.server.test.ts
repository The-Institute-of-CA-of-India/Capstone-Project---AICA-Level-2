import { afterEach, describe, expect, it, vi } from "vitest";
import { expertChat, geminiPolish, geminiRouter, geminiSummary, sarvamTriage } from "./ai.server";

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); });

describe("recoverable AI service failures", () => {
  it.each([
    ["triage question", sarvamTriage, { action: "question", language: "English", problem: "GST notice", askedSoFar: 0 }],
    ["triage brief", sarvamTriage, { action: "brief", language: "English", history: [] }],
    ["triage speech", sarvamTriage, { action: "tts", language: "English", text: "Hello" }],
    ["problem routing", geminiRouter, { text: "GST notice" }],
    ["post polishing", geminiPolish, { body: "Educational notes about GST notices" }],
    ["call summary", geminiSummary, { notes: "GST notice", durationSec: 60 }],
    ["expert chat", expertChat, { expertName: "Demo", category: "Architect", language: "English", history: [{ from: "client", text: "Hi" }] }],
  ] as const)("%s reports expected demo mode with HTTP 200 when credentials are absent", async (_name, handler, body) => {
    vi.stubEnv("SARVAM_API_KEY", "");
    vi.stubEnv("GEMINI_API_KEY", "");
    const response = await handler(new Request("http://localhost/api/test", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }));
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ mode: "demo", reason: "not_configured" });
  });

  it("still returns 503 for an actual provider service failure", async () => {
    vi.stubEnv("SARVAM_API_KEY", "test-only-placeholder");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("Unavailable", { status: 503 })));
    const response = await sarvamTriage(new Request("http://localhost/api/sarvam-triage", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "question", language: "English", problem: "GST notice", askedSoFar: 0 }),
    }));
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ error: "Sarvam 503" });
  });
});