import { readFile, writeFile, mkdir } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { homedir } from "node:os";
import { analyzeDeadlineEvent, isWithinUpcomingWeek, toIndiaCalendar } from "../analyzer/complianceAnalyzer";
import {
  buildIncomeTaxCalendarUrl,
  GST_IMPDTS_URL,
  GST_NEWS_URL,
  parseGstImpDatesJson,
  parseGstNewsUpdatesJson,
  parseIncomeTaxCalendarJson,
} from "../analyzer/portalFeeds";
import type { ComplianceObligation, DeadlineEvent } from "../shared/types";

/**
 * @fileoverview Local JSON API aur Sent-Ledger for refreshing official GST/ITR sources,
 * filtering to a strict 7-day timespan, aur checking already-sent dedup keys.
 */

export interface RefreshedDeadlineContext {
  event: DeadlineEvent;
  obligation: ComplianceObligation;
  alreadySent: boolean;
}

export interface RefreshSummary {
  fetchedAt: string;
  windowDays: number;
  totalFetched: number;
  inWindowCount: number;
  newDeadlines: RefreshedDeadlineContext[];
  alreadySentDeadlines: RefreshedDeadlineContext[];
}

export const DEFAULT_LEDGER_PATH = resolve(homedir(), ".wcr-sent-ledger.json");

export async function loadSentLedger(ledgerPath = DEFAULT_LEDGER_PATH): Promise<Set<string>> {
  try {
    const raw = await readFile(ledgerPath, "utf8");
    const parsed = JSON.parse(raw) as { sentKeys?: unknown };
    if (Array.isArray(parsed.sentKeys)) {
      return new Set(parsed.sentKeys.filter((k): k is string => typeof k === "string"));
    }
  } catch {
    // File abhi nahi hai toh empty set return karein
  }
  return new Set();
}

export async function markSentInLedger(
  dedupKey: string,
  ledgerPath = DEFAULT_LEDGER_PATH
): Promise<string[]> {
  const keys = await loadSentLedger(ledgerPath);
  keys.add(dedupKey);
  const arr = Array.from(keys).slice(-2000);
  await mkdir(dirname(ledgerPath), { recursive: true });
  await writeFile(ledgerPath, JSON.stringify({ updatedAt: new Date().toISOString(), sentKeys: arr }, null, 2), "utf8");
  return arr;
}

export async function fetchOfficialPortalEvents(
  now = new Date(),
  fetchFn: typeof fetch = fetch
): Promise<DeadlineEvent[]> {
  const events: DeadlineEvent[] = [];
  const today = toIndiaCalendar(now);
  const y = today.getUTCFullYear();
  const m = today.getUTCMonth() + 1;

  // Agar mahine ke aakhri 7 din hain toh agla mahina bhi check karein
  const nextMonthDate = new Date(Date.UTC(y, m - 1 + 1, 1));
  const urls = [
    { kind: "gst-imp", url: GST_IMPDTS_URL },
    { kind: "gst-news", url: GST_NEWS_URL },
    { kind: "it", url: buildIncomeTaxCalendarUrl(y, m) },
  ];
  if (today.getUTCDate() >= 22) {
    urls.push({
      kind: "it",
      url: buildIncomeTaxCalendarUrl(nextMonthDate.getUTCFullYear(), nextMonthDate.getUTCMonth() + 1),
    });
  }

  await Promise.all(
    urls.map(async (item) => {
      try {
        const res = await fetchFn(item.url, { method: "GET", headers: { Accept: "application/json" } });
        if (!res.ok) return;
        const json = (await res.json()) as unknown;
        if (item.kind === "gst-imp") events.push(...parseGstImpDatesJson(json, now.getTime()));
        else if (item.kind === "gst-news") events.push(...parseGstNewsUpdatesJson(json, now.getTime()));
        else events.push(...parseIncomeTaxCalendarJson(json, now.getTime()));
      } catch {
        // Offline ya portal timeout
      }
    })
  );

  return events;
}

export function filterAndCheckDeadlines(
  events: DeadlineEvent[],
  sentKeys: Set<string>,
  targetSetId = "default",
  now = new Date(),
  windowDays = 7
): RefreshSummary {
  const newDeadlines: RefreshedDeadlineContext[] = [];
  const alreadySentDeadlines: RefreshedDeadlineContext[] = [];
  const seenInRun = new Set<string>();

  for (const event of events) {
    const obligation = analyzeDeadlineEvent(event, targetSetId, now);
    if (!obligation || !isWithinUpcomingWeek(obligation, windowDays)) {
      continue;
    }
    if (seenInRun.has(obligation.dedupKey)) {
      continue;
    }
    seenInRun.add(obligation.dedupKey);

    const alreadySent = sentKeys.has(obligation.dedupKey);
    const ctx: RefreshedDeadlineContext = { event, obligation, alreadySent };
    if (alreadySent) {
      alreadySentDeadlines.push(ctx);
    } else {
      newDeadlines.push(ctx);
    }
  }

  return {
    fetchedAt: now.toISOString(),
    windowDays,
    totalFetched: events.length,
    inWindowCount: newDeadlines.length + alreadySentDeadlines.length,
    newDeadlines,
    alreadySentDeadlines,
  };
}

export async function refreshAndFindNewDeadlines(options?: {
  targetSetId?: string;
  ledgerPath?: string;
  windowDays?: number;
  now?: Date;
  fetchFn?: typeof fetch;
}): Promise<RefreshSummary> {
  const now = options?.now ?? new Date();
  const windowDays = options?.windowDays ?? 7;
  const targetSetId = options?.targetSetId ?? "default";
  const [events, sentKeys] = await Promise.all([
    fetchOfficialPortalEvents(now, options?.fetchFn),
    loadSentLedger(options?.ledgerPath),
  ]);
  return filterAndCheckDeadlines(events, sentKeys, targetSetId, now, windowDays);
}
