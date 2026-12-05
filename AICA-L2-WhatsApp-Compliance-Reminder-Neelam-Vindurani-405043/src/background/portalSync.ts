import {
  buildIncomeTaxCalendarUrl,
  GST_IMPDTS_URL,
  GST_NEWS_URL,
  parseGstImpDatesJson,
  parseGstNewsUpdatesJson,
  parseIncomeTaxCalendarJson,
} from "../analyzer/portalFeeds";
import { toIndiaCalendar } from "../analyzer/complianceAnalyzer";
import type { DeadlineEvent } from "../shared/types";

/**
 * @fileoverview Do official government portals se read-only GET. Jo feed fail ho,
 * uska naam `failures` mein jaata hai taaki user ko pata chale.
 */

const FETCH_TIMEOUT_MS = 15_000;
const WINDOW_DAYS = 7;

export async function fetchPortalEvents(options: {
  gst: boolean;
  incomeTax: boolean;
  now: Date;
  fetchFn?: typeof fetch;
}): Promise<{ events: DeadlineEvent[]; failures: string[] }> {
  const { now } = options;
  const fetchFn = options.fetchFn ?? fetch;
  const feeds: { label: string; url: string; parse: (json: unknown, at: number) => DeadlineEvent[] }[] = [];

  if (options.gst) {
    feeds.push({ label: "GST dates", url: GST_IMPDTS_URL, parse: parseGstImpDatesJson });
    feeds.push({ label: "GST news", url: GST_NEWS_URL, parse: parseGstNewsUpdatesJson });
  }
  if (options.incomeTax) {
    // 7-din ki window agle mahine mein jaaye toh uska calendar bhi chahiye
    const months = new Map<string, [number, number]>();
    for (const at of [now.getTime(), now.getTime() + WINDOW_DAYS * 86_400_000]) {
      const d = toIndiaCalendar(new Date(at));
      const y = d.getUTCFullYear();
      const m = d.getUTCMonth() + 1;
      months.set(`${y}-${String(m).padStart(2, "0")}`, [y, m]);
    }
    for (const [label, [y, m]] of months) {
      feeds.push({ label: `Income Tax calendar ${label}`, url: buildIncomeTaxCalendarUrl(y, m), parse: parseIncomeTaxCalendarJson });
    }
  }

  const results = await Promise.all(
    feeds.map(async (feed) => {
      try {
        const res = await fetchFn(feed.url, {
          method: "GET",
          credentials: "omit",
          cache: "no-store",
          redirect: "error",
          signal: AbortSignal.timeout(FETCH_TIMEOUT_MS),
        });
        if (!res.ok) return { failed: feed.label, events: [] };
        return { failed: null, events: feed.parse(await res.json(), now.getTime()) };
      } catch {
        return { failed: feed.label, events: [] };
      }
    })
  );

  return {
    events: results.flatMap((r) => r.events),
    failures: results.flatMap((r) => (r.failed ? [r.failed] : [])),
  };
}
