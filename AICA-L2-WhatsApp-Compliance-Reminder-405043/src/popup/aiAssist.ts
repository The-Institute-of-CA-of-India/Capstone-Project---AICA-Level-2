import { checkRewrite, REWRITE_STYLES, verifyNotice, type RewriteStyle } from "../shared/aiText";
import { byId, button, make } from "./dom";
import { withIcon } from "./icons";
import type { ChoiceContext } from "./resolve";
import { openChoices } from "./sheet";

/**
 * @fileoverview AI har jagah: message sudhaarna aur notice padhna. Har request se pehle sheet
 * dikhati hai ki kya jayega; jawab user ke "Use this" dabane tak kahin nahi lagta.
 */

export interface AiState {
  hasKey: boolean;
  providerId: string;
  baseUrl: string;
  model: string;
  models: string[];
  verified: { providerId: string; baseUrl: string; model: string; at: number } | null;
}

interface Reply {
  ok: boolean;
  value?: string;
  error?: string;
  detail?: string;
}

let current: AiState | null = null;

export function aiConnected(ai: AiState | null = current): boolean {
  const v = ai?.verified;
  return Boolean(ai && v && v.providerId === ai.providerId && v.model === ai.model && (!ai.baseUrl || v.baseUrl === ai.baseUrl));
}

const AI_PROBLEMS: Record<string, string> = {
  NO_KEY: "Save a connection with your API key first.",
  NOT_VERIFIED: "Test a model first, in the AI tab.",
  HOST_NOT_ALLOWED: "That address is not one of the allowed providers. Use the default.",
  HTTPS_ONLY: "The base URL must start with https://",
  BAD_URL: "That base URL is not valid.",
  BAD_KEY: "This does not look like an API key.",
  NOT_FOUND: "The provider did not find that path or model.",
  NO_MODELS: "The provider returned no models for this key.",
  BAD_REQUEST: "The provider refused the request.",
  AI_ERROR: "The provider had a problem.",
  NO_CREDIT: "This AI account has no credits.",
  KEY_REJECTED: "The provider rejected the key.",
  RATE_LIMITED: "Too many requests. Wait a minute.",
  NETWORK: "Could not reach the AI. Check the internet connection.",
  VAULT_LOCKED: "Unlock the vault first.",
  EMPTY_REQUEST: "Type some text first.",
  EMPTY_REPLY: "The AI sent an empty answer. Try again.",
  HAS_NUMBER: "Remove the phone or account number first. It is not sent to the AI.",
  UNKNOWN_MESSAGE_TYPE: "The extension is running an old version. Reload it.",
};

export function aiProblem(res: { error?: string; detail?: string }): string {
  const base = AI_PROBLEMS[res.error ?? ""] ?? res.error ?? "The AI did not answer. Try again.";
  return res.detail ? `${base} (${res.detail})` : base;
}

/** Header ka chip aur har AI button ki haalat. */
export function renderAiChip(ai: AiState): void {
  current = ai;
  const on = aiConnected(ai);
  const chip = byId("ai-chip");
  chip.classList.toggle("on", on);
  byId("ai-chip-text").textContent = on ? ai.model : "AI off";
  chip.title = on ? `AI connected: ${ai.model}` : "AI is not connected. Click to set it up.";
}

function needAi(ctx: ChoiceContext, openTab: () => void): boolean {
  if (aiConnected()) return true;
  openTab();
  ctx.notify("Connect an AI first: save a key, load models, test one.", "bad");
  return false;
}

function bubble(text: string): HTMLElement {
  const wall = make("div", "wall");
  wall.append(make("p", "bubble", text));
  return wall;
}

function rewrite(ctx: ChoiceContext, original: string, style: RewriteStyle, use: (text: string) => void): void {
  ctx.attempt(async () => {
    ctx.notify("AI is writing…", "busy");
    const res = await ctx.send<Reply>("AI_REWRITE", { text: original, style });
    if (!res.ok || !res.value) return ctx.notify(aiProblem(res), "bad");
    const problem = style === "write" ? null : checkRewrite(original, res.value);
    if (problem) return ctx.notify(`${problem} Your text was not changed.`, "bad");
    const result = res.value;
    ctx.notify("AI suggestion ready. Check it.");
    openChoices(document, {
      title: "Use this wording?",
      body: [make("p", "note warn", "Before"), bubble(original), make("p", "note good", "After"), bubble(result)],
      closeLabel: "Keep mine",
      choices: [
        { label: "Use this", tone: "go", onPick: () => use(result) },
        { label: "Try again", onPick: () => rewrite(ctx, original, style, use) },
      ],
    });
  });
}

export function offerRewrite(ctx: ChoiceContext, text: string, use: (text: string) => void, openTab: () => void): void {
  if (!text.trim()) return ctx.notify("Type some text first.", "bad");
  if (!needAi(ctx, openTab)) return;
  openChoices(document, {
    title: "How should AI change it?",
    body: [make("p", "note warn", `Only the text below is sent to ${current?.model ?? "the AI"}. Remove client names if you do not want to share them.`), bubble(text)],
    closeLabel: "Cancel",
    choices: REWRITE_STYLES.map((s) => ({ label: s.label, onPick: () => rewrite(ctx, text, s.id, use) })),
  });
}

/** Notice ki date AI se; quote verify hone ke baad hi deadline banane ka option. */
export function offerNoticeRead(ctx: ChoiceContext, notice: string, openTab: () => void): void {
  if (!notice.trim()) return ctx.notify("Paste the notice first.", "bad");
  if (!needAi(ctx, openTab)) return;
  const read = () =>
    ctx.attempt(async () => {
      ctx.notify("AI is reading the notice…", "busy");
      const res = await ctx.send<Reply>("AI_NOTICE", { text: notice });
      if (!res.ok || !res.value) return ctx.notify(aiProblem(res), "bad");
      const seen = verifyNotice(notice, res.value);
      if (!seen.ok) return ctx.notify(`${seen.reason} Nothing was added.`, "bad");
      ctx.notify("AI found a date. Check the quoted words.");
      openChoices(document, {
        title: `${seen.filing}: due ${seen.iso.split("-").reverse().join("/")}`,
        body: [make("p", "note good", "Words in your notice:"), bubble(seen.quote)],
        closeLabel: "Do not add",
        choices: [
          {
            label: "Add this deadline",
            tone: "go",
            hint: "A reminder is prepared only if a rule matches. Nothing is sent.",
            onPick: () =>
              ctx.attempt(async () => {
                const added = await ctx.send<{ ok: boolean; queuedCount?: number; skipped?: string }>("INGEST_DEADLINE", {
                  id: `ai-${Date.now()}`,
                  sourceOrigin: "https://manual.local",
                  rawText: `${seen.filing} is due on ${seen.iso}.`,
                  capturedAt: Date.now(),
                });
                ctx.notify(added.queuedCount ? "Reminder added." : `Nothing added (${added.skipped ?? "no match"}).`, added.queuedCount ? "good" : "bad");
                await ctx.refresh();
              }),
          },
        ],
      });
    });
  openChoices(document, {
    title: "Let AI read this notice?",
    body: [make("p", "note warn", `The notice text below is sent to ${current?.model ?? "the AI"}.`), bubble(notice)],
    closeLabel: "Cancel",
    choices: [{ label: "Read it", tone: "go", onPick: read }],
  });
}

/** Textarea ke saath chhota "AI" button. */
export function aiButton(label: string, onClick: () => void): HTMLButtonElement {
  return withIcon(button(label, "btn ai", onClick), "spark");
}

export function wireAiHelpers(ctx: ChoiceContext, openTab: () => void): void {
  const area = (id: string) => byId<HTMLTextAreaElement>(id);
  const after = (id: string, el: HTMLElement) => {
    const anchor = area(id).closest("label") ?? area(id);
    anchor.after(el);
  };
  for (const id of ["quick-text", "rule-template"]) {
    after(id, aiButton("Improve with AI", () => offerRewrite(ctx, area(id).value, (text) => (area(id).value = text), openTab)));
  }
  byId("analyze-btn").after(aiButton("Ask AI to read it", () => offerNoticeRead(ctx, area("manual-deadline").value.trim(), openTab)));
  byId("ai-chip").addEventListener("click", openTab);
}
