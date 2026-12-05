import { sanitizeText } from "../shared/schemas";
import type { FoundDeadline, ScanWindow } from "../shared/types";
import { computeDaysRemaining } from "./complianceAnalyzer";

export { findDeadlines } from "./dates";
export type { FoundDeadline, ScanWindow } from "../shared/types";

/**
 * @fileoverview News pages aur RSS feeds ko text mein badalna, aur user ki chuni duration lagana.
 * DOM parser background mein nahi hota, isliye sirf chhote, linear regex.
 */

const MAX_BYTES = 1_500_000;

export function plainText(markup: string): string {
  const entities: Record<string, string> = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };
  const decode = (s: string) =>
    s.replace(/&(amp|lt|gt|quot|apos|nbsp);/g, (_m, k: string) => entities[k]!).replace(/&#(\d{2,5});/g, (_m, n: string) => String.fromCodePoint(Number(n)));
  const strip = (s: string) => s.replace(/<(?:script|style)\b[\s\S]*?<\/(?:script|style)>/gi, " ").replace(/<[^<>]*>/g, " ");
  // RSS description mein HTML escaped hota hai: decode karke dobara strip
  const once = strip(markup.replace(/<!\[CDATA\[|\]\]>/g, ""));
  return sanitizeText(decode(strip(decode(once))), 6000);
}

export interface NoticeRow {
  title: string;
  text: string;
  published?: string;
}

const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

/** "29-Sep-2026", "Fri, 04 Dec 2026 …", "04 Dec, 2026", "17/11/2026" */
export function publishedIso(raw: string): string | undefined {
  const text = raw.trim();
  const named = text.match(/(\d{1,2})[\s-]([A-Za-z]{3})[a-z]*[\s,-]+(20\d{2})/);
  if (named) {
    const m = MONTHS.indexOf(named[2]!.toLowerCase()) + 1;
    return m ? `${named[3]}-${String(m).padStart(2, "0")}-${named[1]!.padStart(2, "0")}` : undefined;
  }
  const dmy = text.match(/^(\d{2})\/(\d{2})\/(20\d{2})/);
  return dmy ? `${dmy[3]}-${dmy[2]}-${dmy[1]}` : undefined;
}

export function parseIncomeTaxNews(html: string): NoticeRow[] {
  return html
    .slice(0, MAX_BYTES)
    .split(/(?=<div class="views-row)/)
    .flatMap((chunk) => {
      const date = chunk.match(/class="up-date">\s*([^<]+)</)?.[1];
      if (!date) return [];
      const body = chunk.slice(chunk.indexOf("gry-ft")).split(/<nav\b|class="pager/)[0]!;
      const text = plainText(`<x class="${body}`).replace(/^[^>]*>/, "").replace(/\bClick here\b/g, "").trim();
      const published = publishedIso(date);
      return text ? [{ title: text.slice(0, 120), text, ...(published ? { published } : {}) }] : [];
    });
}

export function parseRssItems(xml: string): NoticeRow[] {
  const items = xml.slice(0, MAX_BYTES).split(/<item\b[^>]*>/).slice(1, 101);
  return items.flatMap((chunk) => {
    const body = chunk.split("</item>")[0]!;
    const tag = (name: string) => {
      const from = body.indexOf(`<${name}>`);
      const to = body.indexOf(`</${name}>`);
      return from >= 0 && to > from ? plainText(body.slice(from + name.length + 2, to)) : "";
    };
    const title = tag("title");
    if (!title) return [];
    const published = publishedIso(tag("pubDate"));
    const description = tag("description");
    return [{ title, text: description ? `${title}. ${description}` : title, ...(published ? { published } : {}) }];
  });
}

/** User ki chuni window; ek hi source ki same date + same baat do baar nahi dikhate. */
export function selectFound(all: FoundDeadline[], window: ScanWindow, now = new Date()): FoundDeadline[] {
  const seen = new Set<string>();
  return all
    .filter((f) => {
      const days = computeDaysRemaining(f.iso, now);
      if (days > window.aheadDays || days < -window.pastDays) return false;
      if (window.publishedDays > 0 && f.published && -computeDaysRemaining(f.published, now) > window.publishedDays) return false;
      const key = `${f.sourceId}|${f.iso}|${f.context}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .sort((a, b) => a.iso.localeCompare(b.iso));
}
