import { sanitizeText } from "../shared/schemas";
import { ruleGuide } from "../shared/ruleText";
import { ALLOWED_ORIGINS, type Provider } from "../shared/providers";

/**
 * @fileoverview AI client: OpenAI-compatible aur Anthropic-compatible dono. Model list, ping, aur
 * rule drafting. Key sirf us provider ke Authorization/x-api-key header mein jaati hai.
 * Client ka naam, number ya message kabhi nahi jaata: sirf rule guide aur user ki request.
 */

export interface AiConfig {
  provider: Provider;
  baseUrl: string;
  key: string;
  model?: string;
}

export type AiResult<T> = { ok: true; value: T } | { ok: false; error: string; detail?: string };

const MAX_REQUEST = 500;
const TIMEOUT_MS = 60_000;
const APP_LABEL = new TextEncoder().encode("wcr-extension");

async function safetyId(): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", APP_LABEL);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

function headers(cfg: AiConfig): Record<string, string> {
  if (cfg.provider.protocol === "anthropic") {
    return { "x-api-key": cfg.key, "anthropic-version": "2023-06-01", "Content-Type": "application/json" };
  }
  return { Authorization: `Bearer ${cfg.key}`, "Content-Type": "application/json" };
}

/** Ek HTTP call; status ko plain error code mein badalta hai. Redirect aur cookies band. */
async function call(
  fetchFn: typeof fetch,
  cfg: AiConfig,
  method: "GET" | "POST",
  url: string,
  body?: unknown
): Promise<AiResult<unknown>> {
  if (!ALLOWED_ORIGINS.includes(new URL(url).origin)) return { ok: false, error: "HOST_NOT_ALLOWED" };
  let res: Response;
  try {
    res = await fetchFn(url, {
      method,
      credentials: "omit",
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
      headers: headers(cfg),
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
  } catch {
    return { ok: false, error: "NETWORK" };
  }
  if (res.status === 401 || res.status === 403) return { ok: false, error: "KEY_REJECTED" };
  if (res.status === 402) return { ok: false, error: "NO_CREDIT" };
  if (res.status === 404) return { ok: false, error: "NOT_FOUND" };
  if (res.status === 400) {
    // Provider ka apna reason (bina key ke) dikhate hain, taaki user ko pata chale kya galat tha
    const body = (await res.json().catch(() => ({}))) as { error?: { message?: unknown } | string };
    const raw = typeof body.error === "string" ? body.error : String(body.error?.message ?? "");
    return { ok: false, error: "BAD_REQUEST", detail: raw.replace(/\s+/g, " ").slice(0, 160) };
  }
  if (res.status === 429) return { ok: false, error: "RATE_LIMITED" };
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: { message?: unknown } };
    const said = String(body.error?.message ?? "").replace(/\s+/g, " ").slice(0, 140);
    // Status dikhane se "kyun fail hua" turant pata chalta hai; key kabhi shamil nahi
    console.error("[wcr] ai request failed with status", res.status);
    return { ok: false, error: "AI_ERROR", detail: `HTTP ${res.status} ${said}`.trim() };
  }
  try {
    return { ok: true, value: await res.json() };
  } catch {
    return { ok: false, error: "AI_ERROR" };
  }
}

/** Dono protocols ka jawab: OpenAI choices[0].message.content, Anthropic content[] ka text. */
export function replyText(data: unknown): string {
  const d = data as { choices?: { message?: { content?: string } }[]; content?: { type?: string; text?: string }[] };
  if (d.choices) return d.choices[0]?.message?.content ?? "";
  if (d.content) return d.content.filter((b) => b.type === "text").map((b) => b.text ?? "").join("");
  return "";
}

/** Model kabhi kabhi ``` fence laga deta hai; hatate hain. */
function cleanReply(raw: string): string {
  return raw.replace(/^```[a-z]*\s*/i, "").replace(/```\s*$/, "").trim();
}

/** Kado ko safety_identifier chahiye (hash, personal nahi); baaki providers ko nahi bhejte */
async function extrasFor(cfg: AiConfig): Promise<Record<string, unknown>> {
  return cfg.provider.id === "kado" ? { safety_identifier: await safetyId() } : {};
}

async function chatBody(cfg: AiConfig, messages: { role: string; content: string }[], maxTokens: number): Promise<Record<string, unknown>> {
  return { model: cfg.model, max_tokens: maxTokens, messages, ...(await extrasFor(cfg)) };
}

function chatUrl(cfg: AiConfig): string {
  return cfg.provider.protocol === "anthropic" ? `${cfg.baseUrl}/messages` : `${cfg.baseUrl}/chat/completions`;
}

/** Provider ke saare models; koi personal data nahi. */
export async function listAiModels(fetchFn: typeof fetch, cfg: AiConfig): Promise<AiResult<string[]>> {
  const res = await call(fetchFn, cfg, "GET", `${cfg.baseUrl}/models`);
  if (!res.ok) return res;
  const data = res.value as { data?: { id?: unknown }[] };
  const models = (data.data ?? []).map((m) => String(m.id ?? "")).filter(Boolean).slice(0, 100);
  return models.length ? { ok: true, value: models } : { ok: false, error: "NO_MODELS" };
}

/** Chhota "ping" bhejte hain. Koi bhi jawab (200) mil jaye to connection pakka. */
export async function pingAiModel(fetchFn: typeof fetch, cfg: AiConfig): Promise<AiResult<string>> {
  const body = await chatBody(cfg, [{ role: "user", content: "ping" }], 5);
  const res = await call(fetchFn, cfg, "POST", chatUrl(cfg), body);
  if (!res.ok) return res;
  return { ok: true, value: cleanReply(replyText(res.value)) };
}

/** Ek prompt bhejo, saaf text lao. Rule drafting, rewrite aur notice padhna sab yahin se. */
export async function completeText(fetchFn: typeof fetch, cfg: AiConfig, prompt: string, maxTokens: number): Promise<AiResult<string>> {
  const body = await chatBody(cfg, [{ role: "user", content: prompt }], maxTokens);
  const res = await call(fetchFn, cfg, "POST", chatUrl(cfg), body);
  if (!res.ok) return res;
  const text = cleanReply(replyText(res.value));
  return text ? { ok: true, value: text } : { ok: false, error: "EMPTY_REPLY" };
}

export async function draftRuleWithAi(opts: { fetchFn: typeof fetch; cfg: AiConfig; request: string }): Promise<AiResult<string>> {
  const request = sanitizeText(opts.request, MAX_REQUEST);
  if (!request) return { ok: false, error: "EMPTY_REQUEST" };
  return completeText(opts.fetchFn, opts.cfg, ruleGuide(request), 700);
}
