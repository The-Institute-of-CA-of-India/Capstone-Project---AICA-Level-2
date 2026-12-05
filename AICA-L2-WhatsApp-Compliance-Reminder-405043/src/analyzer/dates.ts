/**
 * @fileoverview Text mein likhi dates dhoondhna aur samajhna ki woh kya hain:
 * naya deadline (extension), asli due date, ya sirf "lagu hone" (w.e.f.) ki date.
 */

export type DateKind = "extended" | "due" | "effective";

export interface DatedPhrase {
  iso: string;
  kind: DateKind;
  /** Extension mein purani date */
  previousIso?: string;
  /** Woh jumla jisme date mili */
  context: string;
}

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const MONTH = "(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)";
// Sab formats ek hi regex mein, taaki text mein unka order bana rahe
const ANY_DATE = new RegExp(
  [
    `\\b(\\d{1,2})(?:st|nd|rd|th)?[\\s-]+${MONTH}\\.?[\\s,-]+(20\\d{2})\\b`, // 21st October,2026 | 29-Sep-2026
    `\\b${MONTH}\\.?\\s+(\\d{1,2})(?:st|nd|rd|th)?(?:\\s*,\\s*\\d{1,2}(?:st|nd|rd|th)?)?\\s*,?\\s*(20\\d{2})\\b`, // Dec 20th, 2026
    `\\b(20\\d{2})[-/](\\d{1,2})[-/](\\d{1,2})\\b`, // 2026-12-07
    `\\b(\\d{1,2})[-/.](\\d{1,2})[-/.](20\\d{2})\\b`, // 07/12/2026
  ].join("|"),
  "gi"
);

export function toIsoDate(year: number, month: number, day: number): string | null {
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  const d = new Date(Date.UTC(year, month - 1, day));
  if (d.getUTCFullYear() !== year || d.getUTCMonth() !== month - 1 || d.getUTCDate() !== day) return null;
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

export function findDates(text: string): { iso: string; at: number }[] {
  const out: { iso: string; at: number }[] = [];
  const month = (name: string) => MONTHS.indexOf(name.slice(0, 3).toLowerCase()) + 1;
  for (const m of text.matchAll(ANY_DATE)) {
    const iso = m[1]
      ? toIsoDate(Number(m[3]), month(m[2]!), Number(m[1]))
      : m[4]
        ? toIsoDate(Number(m[6]), month(m[4]), Number(m[5]))
        : m[7]
          ? toIsoDate(Number(m[7]), Number(m[8]), Number(m[9]))
          : toIsoDate(Number(m[12]), Number(m[11]), Number(m[10]));
    if (iso) out.push({ iso, at: m.index });
  }
  return out;
}

const EXTENDED = /\bextend(?:ed|s|ing)?\b|\bextension\b/i;
const DUE = /\blast date\b|\bdue date\b|\bdue on\b|\bdue by\b|\bon or before\b|\bdeadline\b|\bfurnished by\b|\bfiled by\b/i;
const EFFECTIVE = /(?:w\.?\s?e\.?\s?f\.?|with effect from|effective from|enabled .{0,60}from|applicab\w+ .{0,40}from|\bfrom)\s*$/i;
/** "dated 26 October 2026" jaisi date notice ki apni hai, deadline nahi */
const OWN_DATE = /\bdated?\s*:?\s*$/i;

function sentences(text: string): string[] {
  return text
    .replace(/\s+/g, " ")
    .split(/(?<=[.;"”])\s+(?=[A-Z“"])|\s+(?=Accordingly,)|(?<=:)\s+(?=Due date)/)
    .map((s) => s.trim())
    .filter(Boolean);
}

export function findDeadlines(text: string): DatedPhrase[] {
  const out: DatedPhrase[] = [];
  let previousSentence = "";
  for (const sentence of sentences(text)) {
    const context = sentence.slice(0, 260);
    const dates = findDates(sentence).filter((d) => !OWN_DATE.test(sentence.slice(0, d.at)));
    // Heading "due dates are extended as below:" agle jumlon par bhi lagti hai
    const extended = EXTENDED.test(sentence) || (EXTENDED.test(previousSentence) && /\bfrom\b.+\bto\b/i.test(sentence));
    previousSentence = sentence;
    if (dates.length === 0) continue;

    if (extended) {
      const target = [...dates].reverse().find((d) => /\b(?:to|till|until|upto|up to)\s*(?:the\s*)?$/i.test(sentence.slice(0, d.at)));
      if (target) {
        const before = dates.filter((d) => d.at < target.at).pop();
        const old = before && /\bfrom\s*(?:the\s*)?$/i.test(sentence.slice(0, before.at)) ? before.iso : undefined;
        out.push({ iso: target.iso, kind: "extended", ...(old ? { previousIso: old } : {}), context });
        continue;
      }
    }
    for (const d of dates) {
      if (EFFECTIVE.test(sentence.slice(0, d.at))) out.push({ iso: d.iso, kind: "effective", context });
      else if (DUE.test(sentence)) out.push({ iso: d.iso, kind: "due", context });
    }
  }
  return out;
}
