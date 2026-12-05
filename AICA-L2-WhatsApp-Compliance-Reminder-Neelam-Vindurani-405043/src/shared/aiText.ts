/**
 * @fileoverview AI ke prompts aur unke jawab ki jaanch. Pure functions.
 * AI ka jawab kabhi seedha bharose mein nahi liya jaata: placeholders aur date dono verify hote hain.
 */

export const REWRITE_STYLES = [
  { id: "fix", label: "Fix wording", ask: "Fix grammar and wording. Keep the language and meaning." },
  { id: "hinglish", label: "Make it Hinglish", ask: "Rewrite in friendly Hinglish (Hindi in Roman script, tax terms in English)." },
  { id: "formal", label: "More formal", ask: "Rewrite in a formal, respectful tone." },
  { id: "short", label: "Shorter", ask: "Rewrite much shorter, keeping every fact." },
  { id: "write", label: "Write from my idea", ask: "The text is a rough idea. Write a polite WhatsApp reminder from it." },
] as const;

export type RewriteStyle = (typeof REWRITE_STYLES)[number]["id"];

export function isRewriteStyle(value: unknown): value is RewriteStyle {
  return REWRITE_STYLES.some((s) => s.id === value);
}

export function rewritePrompt(style: RewriteStyle, text: string): string {
  const ask = REWRITE_STYLES.find((s) => s.id === style)!.ask;
  return `You edit a WhatsApp message for an Indian CA office. ${ask}
Keep every {{placeholder}} exactly as written and add no new ones. Do not invent dates, amounts or names.
Reply with ONLY the message text.

Message:
${text}`;
}

const placeholders = (text: string) => new Set(text.match(/\{\{[^{}]*\}\}/g) ?? []);

/** null = theek; warna wajah. */
export function checkRewrite(original: string, result: string): string | null {
  const before = placeholders(original);
  const after = placeholders(result);
  const lost = [...before].filter((p) => !after.has(p));
  if (lost.length) return `The AI dropped ${lost.join(", ")}.`;
  const added = [...after].filter((p) => !before.has(p));
  return added.length ? `The AI added ${added.join(", ")}, which will not be filled in.` : null;
}

/** 10 ya zyada digits wala number (phone, account); dates 8 digits ki hoti hain. */
export function hasPhoneLike(text: string): boolean {
  return (text.match(/\+?\d[\d \-()]{8,}\d/g) ?? []).some((run) => run.replace(/\D/g, "").length >= 10 && !/\d{4}-\d{2}-\d{2}/.test(run));
}

export function noticePrompt(notice: string): string {
  return `Read one Indian tax notice. Reply with ONLY JSON:
{"is_deadline": true|false, "filing": "<short filing name>", "due_date": "YYYY-MM-DD", "quote": "<the exact words from the notice that state the due date>"}
If the notice states no due or last date, is_deadline is false.

Notice: ${notice}`;
}

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const squash = (s: string) => s.replace(/\s+/g, " ").trim().toLowerCase();

export type NoticeReading = { ok: true; filing: string; iso: string; quote: string } | { ok: false; reason: string };

/** Quote notice mein hona chahiye, aur usi quote mein din, mahina aur saal dikhne chahiye. */
export function verifyNotice(notice: string, reply: string): NoticeReading {
  const no = (reason: string): NoticeReading => ({ ok: false, reason });
  let data: { is_deadline?: unknown; filing?: unknown; due_date?: unknown; quote?: unknown };
  try {
    data = JSON.parse(reply.match(/\{[\s\S]*\}/)?.[0] ?? "") as typeof data;
  } catch {
    return no("The AI answer could not be read.");
  }
  if (data.is_deadline !== true) return no("The AI found no due date in this notice.");
  const iso = typeof data.due_date === "string" ? data.due_date : "";
  const quote = typeof data.quote === "string" ? data.quote.trim() : "";
  const parts = iso.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!parts || !quote || !squash(notice).includes(squash(quote))) return no("The AI could not point to the date in your text.");
  const [, y, m, d] = parts;
  const words = squash(quote);
  const numbers = (words.match(/\d+/g) ?? []).map(Number);
  const monthShown = words.includes(MONTHS[Number(m) - 1] ?? "?") || numbers.includes(Number(m));
  if (!numbers.includes(Number(y)) || !numbers.includes(Number(d)) || !monthShown) {
    return no("The AI's date does not match the words it quoted.");
  }
  const filing = typeof data.filing === "string" ? data.filing.replace(/\s+/g, " ").trim().slice(0, 40) : "";
  return { ok: true, filing: filing || "Deadline", iso, quote };
}
