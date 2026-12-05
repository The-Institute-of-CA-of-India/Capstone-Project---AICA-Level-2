import type { FilingCategory } from "./types";

/** @fileoverview Haath se ya kisi AI se likha rule text padhta hai. Pure function. */

export const FILING_CATEGORIES: FilingCategory[] = [
  "GSTR-1", "GSTR-3B", "CMP-08", "GSTR-4", "GSTR-9", "ITR", "TAX_AUDIT", "TDS", "ADVANCE_TAX", "ROC", "CUSTOM",
];

export function parseRuleText(raw: string): { category: FilingCategory; keywords: string[]; message: string } | null {
  const text = raw.replace(/\r\n?/g, "\n");
  const field = (name: string) => text.match(new RegExp(`^\\s*${name}\\s*:[ \\t]*(.*)$`, "im"))?.[1]?.trim() ?? "";
  const wanted = field("Filing").toUpperCase().replace(/\s+/g, "_");
  const category = FILING_CATEGORIES.find((c) => c === wanted);
  const at = text.search(/^\s*Message\s*:/im);
  // AI aksar ``` fence laga deta hai
  const message = at < 0 ? "" : text.slice(at).replace(/^\s*Message\s*:/i, "").replace(/```/g, "").trim();
  if (!category || !message || message.length > 2000) return null;
  const keywords = field("Keywords").split(",").map((k) => k.trim()).filter((k) => k && k.toLowerCase() !== "none");
  return { category, keywords: keywords.slice(0, 10), message };
}

/** Guide jo kisi bhi AI ko diya jaata hai; user sirf apni request likhta hai. */
export function ruleGuide(request = "<describe the reminder you want here>"): string {
  return `You are writing one reminder rule for a WhatsApp compliance reminder tool used by an Indian CA office.
Reply with ONLY the rule, in exactly this format:

Filing: <one of ${FILING_CATEGORIES.join(", ")}>
Keywords: <comma separated words the notice must contain, or none>
Message:
<the WhatsApp message, may use several lines>

How the message works:
- {{category}} becomes the filing name.
- {{dueDate}} becomes the due date as YYYY-MM-DD.
- {{daysRemaining}} becomes the number of days left.
- Keep it under 2000 characters, polite and short. Do not include client names or phone numbers.
- *bold* and _italic_ work as in WhatsApp.

My request: ${request}`;
}
