import { sanitizeText } from "../shared/schemas";
import type { DeadlineEvent } from "../shared/types";

/**
 * @fileoverview Exact JSON parsers for live official Indian tax portal APIs
 * (discovered via api-anything):
 * - https://www.gst.gov.in/fomessage/impdts
 * - https://www.gst.gov.in/fomessage/newsupdates
 * - https://www.incometax.gov.in/iec/foportal/tax-calendar/ajax?year=YYYY&month=M
 */

export const OFFICIAL_PORTAL_ORIGINS = [
  "https://www.gst.gov.in/*",
  "https://www.incometax.gov.in/*",
] as const;

export const GST_IMPDTS_URL = "https://www.gst.gov.in/fomessage/impdts";
export const GST_NEWS_URL = "https://www.gst.gov.in/fomessage/newsupdates";

export function buildIncomeTaxCalendarUrl(year: number, month: number): string {
  return `https://www.incometax.gov.in/iec/foportal/tax-calendar/ajax?year=${year}&month=${month}`;
}

export function parseGstImpDatesJson(json: unknown, now = Date.now()): DeadlineEvent[] {
  if (!json || typeof json !== "object") return [];
  let data = (json as { data?: unknown }).data;
  // Live portal `data` ko JSON string ke roop mein bhejta hai
  if (typeof data === "string" && data.length <= 200_000) {
    try {
      data = JSON.parse(data) as unknown;
    } catch {
      return [];
    }
  }
  if (!Array.isArray(data)) return [];

  const events: DeadlineEvent[] = [];
  for (let i = 0; i < data.length; i++) {
    const row = data[i];
    if (!row || typeof row !== "object") continue;
    const f = (row as { f?: unknown }).f;
    const d = (row as { d?: unknown }).d;
    if (typeof f !== "string" || typeof d !== "string") continue;

    const rawText = sanitizeText(`${f} due on ${d}`, 500);
    events.push({
      id: `gst-impdts-${i}-${rawText.slice(0, 24)}`,
      sourceOrigin: "https://www.gst.gov.in",
      rawText,
      capturedAt: now,
    });
  }
  return events;
}

export function parseGstNewsUpdatesJson(json: unknown, now = Date.now()): DeadlineEvent[] {
  if (!json || typeof json !== "object") return [];
  const data = (json as { data?: unknown }).data;
  if (!Array.isArray(data)) return [];

  const events: DeadlineEvent[] = [];
  for (const row of data) {
    if (!row || typeof row !== "object") continue;
    const id = (row as { id?: unknown }).id;
    const title = (row as { title?: unknown }).title;
    if (typeof title !== "string") continue;

    // `date` field publication date hai, due date nahi; isliye jodte nahi
    const rawText = sanitizeText(title, 600);
    events.push({
      id: `gst-news-${String(id ?? rawText.slice(0, 20))}`,
      sourceOrigin: "https://www.gst.gov.in",
      rawText,
      capturedAt: now,
    });
  }
  return events;
}

export function parseIncomeTaxCalendarJson(json: unknown, now = Date.now()): DeadlineEvent[] {
  if (!Array.isArray(json)) return [];

  const events: DeadlineEvent[] = [];
  for (let i = 0; i < json.length; i++) {
    const row = json[i];
    if (!row || typeof row !== "object") continue;
    const r = row as {
      dueDay?: unknown;
      dueMonth?: unknown;
      dueYear?: unknown;
      formCd?: unknown;
      dueDescription?: unknown;
      dueCategory?: unknown;
    };
    if (
      typeof r.dueDay !== "number" ||
      typeof r.dueMonth !== "number" ||
      typeof r.dueYear !== "number"
    ) {
      continue;
    }
    const iso = `${r.dueYear}-${String(r.dueMonth).padStart(2, "0")}-${String(r.dueDay).padStart(2, "0")}`;
    const form = typeof r.formCd === "string" ? r.formCd : "";
    const desc = typeof r.dueDescription === "string" ? r.dueDescription : "";
    const cat = typeof r.dueCategory === "string" ? r.dueCategory : "";
    const rawText = sanitizeText(`${form} ${cat}: ${desc} due on ${iso}`, 700);
    if (rawText.length < 10) continue;

    events.push({
      id: `it-cal-${iso}-${form || i}`,
      sourceOrigin: "https://www.incometax.gov.in",
      rawText,
      capturedAt: now,
    });
  }
  return events;
}
