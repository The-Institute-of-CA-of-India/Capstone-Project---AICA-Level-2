import { describe, expect, it } from "vitest";
import { ALLOWED_ORIGINS, providerById, validateBaseUrl, validateKey } from "../src/shared/providers";

describe("AI providers", () => {
  it("has the three presets, with OpenAI- and Anthropic-style protocols", () => {
    expect(providerById("kado")?.protocol).toBe("openai");
    expect(providerById("openai")?.protocol).toBe("openai");
    expect(providerById("anthropic")?.protocol).toBe("anthropic");
    expect(providerById("nope")).toBeUndefined();
  });

  it("allows only the preset origins", () => {
    expect(ALLOWED_ORIGINS).toEqual(["https://api.kado.so", "https://api.openai.com", "https://api.anthropic.com"]);
  });

  it("uses the default base URL when none is given", () => {
    expect(validateBaseUrl(providerById("openai")!, "")).toEqual({ ok: true, baseUrl: "https://api.openai.com/v1" });
  });

  it("accepts a path on the same host and drops trailing slashes", () => {
    expect(validateBaseUrl(providerById("openai")!, "https://api.openai.com/v1/")).toEqual({ ok: true, baseUrl: "https://api.openai.com/v1" });
  });

  it("refuses another host, plain http, and bad text", () => {
    const openai = providerById("openai")!;
    expect(validateBaseUrl(openai, "https://evil.example.com/v1")).toEqual({ ok: false, error: "HOST_NOT_ALLOWED" });
    expect(validateBaseUrl(openai, "http://api.openai.com/v1")).toEqual({ ok: false, error: "HTTPS_ONLY" });
    expect(validateBaseUrl(openai, "not a url")).toEqual({ ok: false, error: "BAD_URL" });
    expect(validateBaseUrl(openai, "https://api.openai.com/v1?x=1")).toEqual({ ok: false, error: "BAD_URL" });
  });

  it("checks key shape without echoing it", () => {
    expect(validateKey("short")).toEqual({ ok: false, error: "BAD_KEY" });
    expect(validateKey("sk-abcdefghijklmnop")).toEqual({ ok: true });
    expect(validateKey("has space in it plus more chars")).toEqual({ ok: false, error: "BAD_KEY" });
  });
});
