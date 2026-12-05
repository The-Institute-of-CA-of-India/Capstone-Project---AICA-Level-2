/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { existsSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { previewTallyExportFile } from "../src/index.js";

/**
 * Machine-specific smoke test against the Tally export inspected on this workstation.
 * It is skipped wherever that file is absent, and it asserts structure/amounts only —
 * no company or ledger names from the export are committed here.
 */
const SAMPLE = "C:/Program Files/TallyPrime/Transactions.xml";

describe.skipIf(!existsSync(SAMPLE))("real Tally export", () => {
  it("parses the observed UTF-16 import envelope", () => {
    const summary = previewTallyExportFile(SAMPLE);

    expect(summary.kind).toBe("import");
    expect(summary.reportName).toBe("All Masters");
    expect(summary.currentCompany).not.toBeNull();
    expect(summary.vouchers).toHaveLength(1);
    expect(summary.stats.bytes).toBeGreaterThan(30_000);
    expect(summary.stats.elements).toBeGreaterThan(100);

    const payment = summary.vouchers[0]!;
    expect(payment.status).toBe("ready");
    expect(payment.type).toBe("PAYMENT");
    expect(payment.date).toBe("2026-04-01");
    expect(payment.number).toBe("1");
    expect(payment.entries).toHaveLength(2);
    expect(payment.totalPaise).toBe(4400);
    expect(payment.entries.reduce((total, entry) => total + entry.dr, 0)).toBe(4400);
    expect(payment.entries.reduce((total, entry) => total + entry.cr, 0)).toBe(4400);
    expect(payment.balanced).toBe(true);

    // The sample references ledgers it does not declare, which a dry run must surface.
    expect(summary.missingLedgerNames.length).toBeGreaterThan(0);
  });
});
