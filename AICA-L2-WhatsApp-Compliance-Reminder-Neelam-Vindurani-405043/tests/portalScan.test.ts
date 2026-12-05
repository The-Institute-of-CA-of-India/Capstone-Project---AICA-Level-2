import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { scanPortals } from "../src/background/portalScan";
import { addFound } from "../src/background/foundActions";
import { PORTAL_SOURCES } from "../src/shared/portals";
import type { VaultData } from "../src/storage/encryptedStore";
import type { FoundDeadline } from "../src/shared/types";

const NEWS = readFileSync("tests/fixtures/it-latest-news.html", "utf8");
const NOW = new Date("2026-10-01T06:00:00Z");

// Test fixture: fake portals; income tax news asli purani rows hain
const fetchFn = (async (url: string) => {
  const body = url.includes("latest-news")
    ? NEWS
    : url.includes("tax-calendar")
      ? JSON.stringify([{ dueDay: 7, dueMonth: 10, dueYear: 2026, formCd: "-", dueDescription: "deposit of tax deducted", dueCategory: "TDS" }])
      : url.includes("rss") || url.includes("sebirss")
        ? "<rss><channel></channel></rss>"
        : JSON.stringify({ data: [] });
  return new Response(body);
}) as unknown as typeof fetch;

describe("scanning portals", () => {
  it("lists the four sources that answer with machine-readable data", () => {
    expect(PORTAL_SOURCES.map((s) => s.id)).toEqual(["gst", "incometax", "rbi", "sebi"]);
  });

  it("finds an old extension with its new date inside the chosen window", async () => {
    const res = await scanPortals({ sourceIds: ["incometax"], window: { aheadDays: 60, pastDays: 0, publishedDays: 0 }, now: NOW, fetchFn });
    expect(res.failures).toEqual([]);
    const itr = res.found.find((f) => f.kind === "extended" && f.iso === "2026-11-21");
    expect(itr).toMatchObject({ previousIso: "2026-10-31", published: "2026-09-29", sourceOrigin: "https://www.incometax.gov.in" });
    expect(res.found.some((f) => f.iso === "2026-10-07" && f.category === "TDS")).toBe(true);
  });

  it("reads as many calendar months as the window needs", async () => {
    const urls: string[] = [];
    const spy = (async (u: string) => (urls.push(u), new Response("[]"))) as unknown as typeof fetch;
    await scanPortals({ sourceIds: ["incometax"], window: { aheadDays: 120, pastDays: 90, publishedDays: 0 }, now: new Date("2026-12-05T06:00:00Z"), fetchFn: spy });
    const months = urls.filter((u) => u.includes("tax-calendar")).map((u) => u.split("?")[1]);
    expect(months[0]).toBe("year=2026&month=9");
    expect(months.at(-1)).toBe("year=2027&month=4");
  });

  it("names the feed that failed", async () => {
    const down = (async () => new Response("", { status: 500 })) as unknown as typeof fetch;
    const res = await scanPortals({ sourceIds: ["rbi"], window: { aheadDays: 7, pastDays: 0, publishedDays: 0 }, now: NOW, fetchFn: down });
    expect(res.failures).toEqual(["RBI notifications"]);
  });
});

describe("adding only what the user ticked", () => {
  const found: FoundDeadline = {
    id: "x", sourceId: "incometax", sourceOrigin: "https://www.incometax.gov.in", category: "ITR",
    iso: "2026-11-21", kind: "extended", context: "Due date for ITR is extended from 31 October 2026 to 21 November 2026",
  };
  function store(): { data: VaultData; update<T>(fn: (d: VaultData) => T): Promise<T> } {
    const data: VaultData = {
      sets: [{ id: "s", name: "Clients", preferBroadcastIfPresent: false, members: [{ name: "Asha" }], createdAt: 1, updatedAt: 1 }],
      rules: [], queue: [], dedupKeys: [], audit: [], trash: [],
    };
    return { data, update: async (fn) => fn(data) };
  }

  it("adds a waiting reminder for the chosen set, even far beyond 7 days, only once", async () => {
    const s = store();
    expect(await addFound(s, { items: [found], setId: "s" }, NOW)).toEqual({ ok: true, added: 1, duplicates: 0, noRule: 0 });
    expect(s.data.queue[0]).toMatchObject({ status: "PENDING_APPROVAL", targetSetName: "Clients" });
    expect(s.data.queue[0]!.obligation.dueDateIso).toBe("2026-11-21");
    expect(s.data.queue[0]!.messageText).toContain("2026-11-21");
    expect(await addFound(s, { items: [found], setId: "s" }, NOW)).toMatchObject({ added: 0, duplicates: 1 });
  });

  it("says when no rule matches, and refuses made-up items", async () => {
    const s = store();
    expect(await addFound(s, { items: [found] }, NOW)).toMatchObject({ added: 0, noRule: 1 });
    expect(await addFound(s, { items: [{ ...found, sourceOrigin: "https://evil.example.com" }], setId: "s" }, NOW)).toMatchObject({ added: 0 });
    expect(await addFound(s, { items: [{ ...found, iso: "soon" }], setId: "s" }, NOW)).toMatchObject({ added: 0 });
  });
});
