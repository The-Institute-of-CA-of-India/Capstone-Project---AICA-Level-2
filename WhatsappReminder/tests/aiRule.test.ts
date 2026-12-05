import { describe, expect, it } from "vitest";
import { draftRuleWithAi, listAiModels, pingAiModel, type AiConfig } from "../src/background/aiRule";
import { parseRuleText, ruleGuide } from "../src/shared/ruleText";
import { providerById } from "../src/shared/providers";

// Test fixture: fake provider jo request record karta hai
function fake(status: number, body: unknown) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetchFn = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return new Response(JSON.stringify(body), { status });
  }) as unknown as typeof fetch;
  return { fetchFn, calls };
}

const KEY = "test-key-0123456789abcdef";
const cfgOf = (id: string, model = "m1"): AiConfig => ({ provider: providerById(id)!, baseUrl: providerById(id)!.baseUrl, key: KEY, model });
const openaiReply = (content: string) => ({ choices: [{ message: { content } }] });
const anthropicReply = (text: string) => ({ content: [{ type: "text", text }] });

describe("OpenAI-compatible calls", () => {
  it("drafts a rule with Bearer auth and no personal data", async () => {
    const f = fake(200, openaiReply("Filing: TDS\nKeywords: none\nMessage:\nHi"));
    const res = await draftRuleWithAi({ fetchFn: f.fetchFn, cfg: cfgOf("openai", "gpt-x"), request: "polite TDS reminder" });
    expect(res).toEqual({ ok: true, value: "Filing: TDS\nKeywords: none\nMessage:\nHi" });
    const { url, init } = f.calls[0]!;
    expect(url).toBe("https://api.openai.com/v1/chat/completions");
    expect(new Headers(init.headers).get("Authorization")).toBe(`Bearer ${KEY}`);
    expect(init.credentials).toBe("omit");
    expect(init.redirect).toBe("error");
    expect(String(init.body)).not.toContain(KEY);
    const body = JSON.parse(String(init.body));
    expect(body.model).toBe("gpt-x");
    expect(body.safety_identifier).toBeUndefined();
    expect(body.messages[0].content).toContain("My request: polite TDS reminder");
  });

  it("adds the safety identifier only for Kado", async () => {
    const f = fake(200, openaiReply("Filing: TDS\nKeywords: none\nMessage:\nHi"));
    await draftRuleWithAi({ fetchFn: f.fetchFn, cfg: cfgOf("kado"), request: "x" });
    expect(JSON.parse(String(f.calls[0]!.init.body)).safety_identifier).toMatch(/^[0-9a-f]{64}$/);
  });

  it("lists models from /models", async () => {
    const f = fake(200, { data: [{ id: "a" }, { id: "b" }] });
    expect(await listAiModels(f.fetchFn, cfgOf("openai"))).toEqual({ ok: true, value: ["a", "b"] });
    expect(f.calls[0]!.url).toBe("https://api.openai.com/v1/models");
  });

  it("pings with a tiny request and counts any 200 as connected", async () => {
    const f = fake(200, openaiReply("pong"));
    expect(await pingAiModel(f.fetchFn, cfgOf("openai"))).toEqual({ ok: true, value: "pong" });
    expect(JSON.parse(String(f.calls[0]!.init.body)).max_tokens).toBe(5);
  });
});

describe("Anthropic-compatible calls", () => {
  it("uses x-api-key and the messages endpoint", async () => {
    const f = fake(200, anthropicReply("Filing: GSTR-1\nKeywords: none\nMessage:\nHello"));
    const res = await draftRuleWithAi({ fetchFn: f.fetchFn, cfg: cfgOf("anthropic", "claude-x"), request: "gst" });
    expect(res.ok).toBe(true);
    const { url, init } = f.calls[0]!;
    expect(url).toBe("https://api.anthropic.com/v1/messages");
    const h = new Headers(init.headers);
    expect(h.get("x-api-key")).toBe(KEY);
    expect(h.get("anthropic-version")).toBe("2023-06-01");
    expect(h.get("Authorization")).toBeNull();
    expect(JSON.parse(String(init.body)).model).toBe("claude-x");
  });

  it("reads the text block of an Anthropic reply", async () => {
    const f = fake(200, anthropicReply("pong"));
    expect(await pingAiModel(f.fetchFn, cfgOf("anthropic"))).toEqual({ ok: true, value: "pong" });
  });

  it("lists Anthropic models from /models with x-api-key", async () => {
    const f = fake(200, { data: [{ id: "claude-a" }] });
    expect(await listAiModels(f.fetchFn, cfgOf("anthropic"))).toEqual({ ok: true, value: ["claude-a"] });
    expect(new Headers(f.calls[0]!.init.headers).get("x-api-key")).toBe(KEY);
  });
});

describe("errors and guards", () => {
  it("maps provider errors to plain codes", async () => {
    expect(await pingAiModel(fake(401, {}).fetchFn, cfgOf("openai"))).toEqual({ ok: false, error: "KEY_REJECTED" });
    expect(await pingAiModel(fake(402, {}).fetchFn, cfgOf("openai"))).toEqual({ ok: false, error: "NO_CREDIT" });
    expect(await pingAiModel(fake(404, {}).fetchFn, cfgOf("openai"))).toEqual({ ok: false, error: "NOT_FOUND" });
    expect(await pingAiModel(fake(500, {}).fetchFn, cfgOf("openai"))).toMatchObject({ ok: false, error: "AI_ERROR", detail: "HTTP 500" });
  });

  it("refuses a host that is not a preset, and makes no call", async () => {
    const f = fake(200, {});
    const cfg: AiConfig = { ...cfgOf("openai"), baseUrl: "https://evil.example.com/v1" };
    expect(await pingAiModel(f.fetchFn, cfg)).toEqual({ ok: false, error: "HOST_NOT_ALLOWED" });
    expect(f.calls).toHaveLength(0);
  });

  it("says so for an empty request and makes no call", async () => {
    const f = fake(200, {});
    expect(await draftRuleWithAi({ fetchFn: f.fetchFn, cfg: cfgOf("openai"), request: "  " })).toEqual({ ok: false, error: "EMPTY_REQUEST" });
    expect(f.calls).toHaveLength(0);
  });

  it("cuts a long request to 500 characters and strips a code fence", async () => {
    const f = fake(200, openaiReply("```\nFiling: TDS\nKeywords: none\nMessage:\nHi\n```"));
    const res = await draftRuleWithAi({ fetchFn: f.fetchFn, cfg: cfgOf("openai"), request: "a".repeat(900) });
    const content = JSON.parse(String(f.calls[0]!.init.body)).messages[0].content as string;
    expect(content).not.toContain("a".repeat(501));
    expect(res.ok && parseRuleText(res.value)).toEqual({ category: "TDS", keywords: [], message: "Hi" });
  });

  it("includes every filing category in the guide", () => {
    expect(ruleGuide("x")).toContain("GSTR-1, GSTR-3B, CMP-08");
  });
});

describe("ping must match what Kado requires", () => {
  it("sends the safety identifier on the Kado ping too", async () => {
    const f = fake(200, openaiReply("pong"));
    await pingAiModel(f.fetchFn, cfgOf("kado"));
    expect(JSON.parse(String(f.calls[0]!.init.body)).safety_identifier).toMatch(/^[0-9a-f]{64}$/);
  });

  it("shows the provider's own reason for a 400", async () => {
    const f = fake(400, { error: { message: "missing safety_identifier" } });
    expect(await pingAiModel(f.fetchFn, cfgOf("openai"))).toEqual({
      ok: false,
      error: "BAD_REQUEST",
      detail: "missing safety_identifier",
    });
  });
});
