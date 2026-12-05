import { describe, expect, it } from "vitest";
import { mkdtempSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import {
  filterAndCheckDeadlines,
  loadSentLedger,
  markSentInLedger,
} from "../src/mcp/api";
import type { DeadlineEvent } from "../src/shared/types";

describe("MCP API & 7-day timespan filter", () => {
  const now = new Date("2026-12-10T00:00:00Z");

  it("keeps only deadlines within 0..7 days and separates already-sent items", () => {
    const events: DeadlineEvent[] = [
      { id: "old", sourceOrigin: "https://www.gst.gov.in", rawText: "GSTR-1 due on 2026-12-01", capturedAt: now.getTime() },
      { id: "soon-new", sourceOrigin: "https://www.gst.gov.in", rawText: "GSTR-1 due on 2026-12-11", capturedAt: now.getTime() },
      { id: "soon-sent", sourceOrigin: "https://www.incometax.gov.in", rawText: "Advance Tax due on 2026-12-15", capturedAt: now.getTime() },
      { id: "far", sourceOrigin: "https://www.gst.gov.in", rawText: "GSTR-3B due on 2026-12-20", capturedAt: now.getTime() },
    ];

    const sentKeys = new Set<string>(["ADVANCE_TAX:2026-12-15:set-1"]);
    const summary = filterAndCheckDeadlines(events, sentKeys, "set-1", now, 7);

    expect(summary.totalFetched).toBe(4);
    expect(summary.inWindowCount).toBe(2);
    expect(summary.newDeadlines.map((d) => d.obligation.category)).toEqual(["GSTR-1"]);
    expect(summary.alreadySentDeadlines.map((d) => d.obligation.category)).toEqual(["ADVANCE_TAX"]);
  });

  it("persists sent dedup keys in local ledger", async () => {
    const dir = mkdtempSync(join(tmpdir(), "wcr-ledger-"));
    try {
      const ledgerPath = join(dir, "ledger.json");
      await markSentInLedger("GSTR-1:2026-12:set-1", ledgerPath);
      const loaded = await loadSentLedger(ledgerPath);
      expect(loaded.has("GSTR-1:2026-12:set-1")).toBe(true);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });
});
