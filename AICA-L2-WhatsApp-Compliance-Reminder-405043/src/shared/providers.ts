/**
 * @fileoverview AI providers ki list, base URL ki validation aur key ka shape.
 * Sirf in presets ke origins allowed hain (CSP aur host permissions bhi inhi ko dete hain).
 */

export type Protocol = "openai" | "anthropic";

export interface Provider {
  id: string;
  label: string;
  protocol: Protocol;
  baseUrl: string;
  origin: string;
}

function provider(id: string, label: string, protocol: Protocol, baseUrl: string): Provider {
  return { id, label, protocol, baseUrl, origin: new URL(baseUrl).origin };
}

export const PROVIDERS: readonly Provider[] = [
  provider("kado", "Kado (OpenAI-compatible)", "openai", "https://api.kado.so/v1"),
  provider("openai", "OpenAI (OpenAI-compatible)", "openai", "https://api.openai.com/v1"),
  provider("anthropic", "Anthropic (Claude)", "anthropic", "https://api.anthropic.com/v1"),
];

export const ALLOWED_ORIGINS: readonly string[] = PROVIDERS.map((p) => p.origin);

export function providerById(id: string | undefined): Provider | undefined {
  return PROVIDERS.find((p) => p.id === id);
}

/** Khali ho toh default; warna same host, https, aur koi query nahi. Trailing slash hata dete hain. */
export function validateBaseUrl(p: Provider, raw: string | undefined): { ok: true; baseUrl: string } | { ok: false; error: string } {
  const text = (raw ?? "").trim();
  if (!text) return { ok: true, baseUrl: p.baseUrl };
  let url: URL;
  try {
    url = new URL(text);
  } catch {
    return { ok: false, error: "BAD_URL" };
  }
  if (url.protocol !== "https:") return { ok: false, error: "HTTPS_ONLY" };
  if (url.origin !== p.origin) return { ok: false, error: "HOST_NOT_ALLOWED" };
  if (url.search || url.hash) return { ok: false, error: "BAD_URL" };
  return { ok: true, baseUrl: `${url.origin}${url.pathname.replace(/\/+$/, "")}` };
}

/** Key sirf shape check: printable, bina space, lambi. Value kabhi log ya return nahi hoti. */
export function validateKey(key: string): { ok: true } | { ok: false; error: string } {
  return /^[\x21-\x7e]{16,300}$/.test(key) ? { ok: true } : { ok: false, error: "BAD_KEY" };
}
