import { detectCategory, extractDueDateIso, toIndiaCalendar } from "../analyzer/complianceAnalyzer";
import { findDeadlines } from "../analyzer/dates";
import { parseIncomeTaxNews, parseRssItems, plainText, publishedIso, selectFound, type NoticeRow } from "../analyzer/noticeEvents";
import {
  buildIncomeTaxCalendarUrl,
  GST_IMPDTS_URL,
  GST_NEWS_URL,
  parseGstImpDatesJson,
  parseIncomeTaxCalendarJson,
} from "../analyzer/portalFeeds";
import { PORTAL_SOURCES, type PortalSource } from "../shared/portals";
import type { DeadlineEvent, FoundDeadline, ScanWindow } from "../shared/types";

/**
 * @fileoverview Chune hue portals ko read-only GET se padhta hai aur user ki duration ke
 * andar wali saari dates lautata hai. Queue mein kuch nahi daalta; woh user chunta hai.
 */

const TIMEOUT_MS = 20_000;
const MAX_MONTHS = 8;

interface Feed {
  source: PortalSource;
  label: string;
  url: string;
  read(body: string): FoundDeadline[];
}

function hash(text: string): string {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 0x01000193) >>> 0;
  return h.toString(16);
}

function found(source: PortalSource, iso: string, kind: FoundDeadline["kind"], context: string, extra: Partial<FoundDeadline> = {}): FoundDeadline {
  return {
    id: `${source.id}-${iso}-${hash(context)}`,
    sourceId: source.id,
    sourceOrigin: source.origin,
    category: detectCategory(context).category,
    iso,
    kind,
    context: context.slice(0, 300),
    ...extra,
  };
}

/** Calendar/list wali events: har ek ki ek due date */
const fromEvents = (source: PortalSource, events: DeadlineEvent[]) =>
  events.flatMap((e) => {
    const iso = extractDueDateIso(e.rawText);
    return iso ? [found(source, iso, "due", e.rawText)] : [];
  });

/** Likhe hue notices: jumle mein se dates aur unka matlab */
const fromRows = (source: PortalSource, rows: NoticeRow[]) =>
  rows.flatMap((row) =>
    findDeadlines(row.text).map((d) =>
      found(source, d.iso, d.kind, row.text.startsWith(row.title) && !d.context.includes(row.title.slice(0, 30)) ? `${row.title.slice(0, 90)}: ${d.context}` : d.context, {
        ...(d.previousIso ? { previousIso: d.previousIso } : {}),
        ...(row.published ? { published: row.published } : {}),
      })
    )
  );

function gstNews(body: string): NoticeRow[] {
  const data = (JSON.parse(body) as { data?: { title?: unknown; content?: unknown; date?: unknown }[] }).data ?? [];
  return data.flatMap((r) => {
    if (typeof r.title !== "string") return [];
    const published = typeof r.date === "string" ? publishedIso(r.date) : undefined;
    const content = typeof r.content === "string" ? plainText(r.content.slice(0, 60_000)) : "";
    return [{ title: r.title, text: `${r.title}. ${content}`, ...(published ? { published } : {}) }];
  });
}

function calendarMonths(now: Date, window: ScanWindow): [number, number][] {
  const today = toIndiaCalendar(now);
  const at = (days: number) => new Date(today.getTime() + days * 86_400_000);
  const first = at(-window.pastDays);
  const last = at(window.aheadDays);
  const months: [number, number][] = [];
  for (let y = first.getUTCFullYear(), m = first.getUTCMonth(); months.length < MAX_MONTHS; m++) {
    const d = new Date(Date.UTC(y, m, 1));
    if (d > last) break;
    months.push([d.getUTCFullYear(), d.getUTCMonth() + 1]);
  }
  return months;
}

function feedsFor(source: PortalSource, now: Date, window: ScanWindow): Feed[] {
  const feed = (label: string, url: string, read: Feed["read"]): Feed => ({ source, label, url, read });
  const json = (body: string) => JSON.parse(body) as unknown;
  if (source.id === "gst") {
    return [
      feed("GST dates", GST_IMPDTS_URL, (b) => fromEvents(source, parseGstImpDatesJson(json(b), now.getTime()))),
      feed("GST news", GST_NEWS_URL, (b) => fromRows(source, gstNews(b))),
    ];
  }
  if (source.id === "incometax") {
    return [
      feed("Income Tax news", `${source.origin}/iec/foportal/latest-news`, (b) => fromRows(source, parseIncomeTaxNews(b))),
      ...calendarMonths(now, window).map(([y, m]) =>
        feed(`Income Tax calendar ${y}-${String(m).padStart(2, "0")}`, buildIncomeTaxCalendarUrl(y, m), (b) =>
          fromEvents(source, parseIncomeTaxCalendarJson(json(b), now.getTime()))
        )
      ),
    ];
  }
  if (source.id === "rbi") return [feed("RBI notifications", `${source.origin}/notifications_rss.xml`, (b) => fromRows(source, parseRssItems(b)))];
  return [feed("SEBI feed", `${source.origin}/sebirss.xml`, (b) => fromRows(source, parseRssItems(b)))];
}

export async function scanPortals(options: {
  sourceIds: string[];
  window: ScanWindow;
  now?: Date;
  fetchFn?: typeof fetch;
}): Promise<{ found: FoundDeadline[]; failures: string[]; read: number }> {
  const now = options.now ?? new Date();
  const fetchFn = options.fetchFn ?? fetch;
  const feeds = PORTAL_SOURCES.filter((s) => options.sourceIds.includes(s.id)).flatMap((s) => feedsFor(s, now, options.window));
  const results = await Promise.all(
    feeds.map(async (f) => {
      try {
        const res = await fetchFn(f.url, {
          method: "GET",
          credentials: "omit",
          cache: "no-store",
          redirect: "error",
          signal: AbortSignal.timeout(TIMEOUT_MS),
        });
        if (!res.ok) return { failed: f.label, items: [] };
        return { failed: null, items: f.read(await res.text()) };
      } catch {
        return { failed: f.label, items: [] };
      }
    })
  );
  const all = results.flatMap((r) => r.items);
  return {
    found: selectFound(all, options.window, now),
    failures: results.flatMap((r) => (r.failed ? [r.failed] : [])),
    read: all.length,
  };
}
