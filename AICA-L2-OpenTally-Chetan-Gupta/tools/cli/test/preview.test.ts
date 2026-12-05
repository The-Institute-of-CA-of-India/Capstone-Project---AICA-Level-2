/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, describe, expect, it } from "vitest";
import { main, type PreviewStreams } from "../src/preview.js";

/** Synthetic fixture only — real company exports must never be committed. */
const EXPORT = `<?xml version="1.0" encoding="UTF-8"?>
<ENVELOPE>
  <HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>
  <BODY><IMPORTDATA>
    <REQUESTDESC>
      <REPORTNAME>Vouchers</REPORTNAME>
      <STATICVARIABLES><SVCURRENTCOMPANY>Demo Co</SVCURRENTCOMPANY></STATICVARIABLES>
    </REQUESTDESC>
    <REQUESTDATA>
      <TALLYMESSAGE><LEDGER NAME="Cash"/></TALLYMESSAGE>
      <TALLYMESSAGE><LEDGER NAME="Rent"/></TALLYMESSAGE>
      <TALLYMESSAGE>
        <VOUCHER>
          <DATE>20260401</DATE>
          <NARRATION>march rent</NARRATION>
          <VOUCHERTYPENAME>Payment</VOUCHERTYPENAME>
          <PARTYLEDGERNAME>Cash</PARTYLEDGERNAME>
          <VOUCHERNUMBER>7</VOUCHERNUMBER>
          <ALLLEDGERENTRIES.LIST>
            <LEDGERNAME>Rent</LEDGERNAME><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE><AMOUNT>-44.00</AMOUNT>
          </ALLLEDGERENTRIES.LIST>
          <ALLLEDGERENTRIES.LIST>
            <LEDGERNAME>Cash</LEDGERNAME><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE><AMOUNT>44.00</AMOUNT>
          </ALLLEDGERENTRIES.LIST>
        </VOUCHER>
      </TALLYMESSAGE>
    </REQUESTDATA>
  </IMPORTDATA></BODY>
</ENVELOPE>`;

const dir = mkdtempSync(join(tmpdir(), "opentally-cli-"));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

function tempFile(name: string, payload: string): string {
  const path = join(dir, name);
  writeFileSync(path, payload);
  return path;
}

function capture(): { streams: PreviewStreams; out: string[]; err: string[] } {
  const out: string[] = [];
  const err: string[] = [];
  return { streams: { out: (text) => out.push(text), err: (text) => err.push(text) }, out, err };
}

describe("tally:preview", () => {
  it("prints the text summary by default", () => {
    const path = tempFile("export.xml", EXPORT);
    const io = capture();

    expect(main(["node", "preview", path], io.streams)).toBe(0);
    expect(io.err).toEqual([]);

    const text = io.out.join("\n");
    expect(text.startsWith(path)).toBe(true);
    expect(text).toContain("Vouchers: 1 (1 ready)");
    expect(text).toContain("#7  Payment → PAYMENT  2026-04-01  ready");
    expect(text).toContain("total 44.00 · balanced");
    expect(text).not.toContain("Issues:");
  });

  it("prints the same summary as JSON with --json", () => {
    const path = tempFile("export.xml", EXPORT);
    const io = capture();

    expect(main(["node", "preview", "--json", path], io.streams)).toBe(0);
    expect(io.err).toEqual([]);

    const output = JSON.parse(io.out.join("\n")) as Record<string, unknown>;
    const vouchers = output.vouchers as Record<string, unknown>[];
    expect(output.file).toBe(path);
    expect(output.kind).toBe("import");
    expect(output.reportName).toBe("Vouchers");
    expect(output.currentCompany).toBe("Demo Co");
    expect(output.counts).toEqual({
      vouchers: { total: 1, ready: 1, rejected: 0 },
      ledgers: { total: 2, ready: 2, rejected: 0 },
      groups: { total: 0, ready: 0, rejected: 0 },
      stockItems: { total: 0, ready: 0, rejected: 0 },
    });
    expect(vouchers[0]!.type).toBe("PAYMENT");
    expect(vouchers[0]!.totalPaise).toBe(4400);
    expect(vouchers[0]!.entries).toEqual([
      { ledgerName: "Rent", dr: 4400, cr: 0 },
      { ledgerName: "Cash", dr: 0, cr: 4400 },
    ]);
  });

  it("writes the typed error to stderr and exits 1 when the file is refused", () => {
    const path = tempFile("broken.xml", "<ENVELOPE><BODY>");
    const io = capture();

    expect(main(["node", "preview", "--json", path], io.streams)).toBe(1);
    expect(io.out).toEqual([]);
    expect(io.err.join("\n")).toContain("xml.unclosed");
  });

  it("exits 1 with usage for a missing path or an unknown flag", () => {
    const path = tempFile("export.xml", EXPORT);
    const cases = [
      ["node", "preview"],
      ["node", "preview", "--yaml", path],
      ["node", "preview", "--json"],
    ];

    for (const argv of cases) {
      const io = capture();
      expect(main(argv, io.streams)).toBe(1);
      expect(io.out).toEqual([]);
      expect(io.err.join("\n")).toContain("usage:");
    }
  });

  it("previews a directory and flags the same voucher in two files", () => {
    const batchDir = mkdtempSync(join(dir, "batch-"));
    writeFileSync(join(batchDir, "payment.xml"), exportWith("7", "20260401"));
    writeFileSync(join(batchDir, "sales.xml"), exportWith("7", "20260401"));
    const io = capture();

    expect(main(["node", "preview", "--json", batchDir], io.streams)).toBe(0);
    expect(io.err).toEqual([]);

    const output = JSON.parse(io.out.join("\n")) as {
      files: { file: string }[];
      totals: { files: number; vouchers: { total: number } };
      duplicates: { key: string; occurrences: { file: string; amount: number }[] }[];
    };
    expect(output.totals.files).toBe(2);
    expect(output.totals.vouchers.total).toBe(2);
    expect(output.files).toHaveLength(2);
    expect(output.duplicates).toHaveLength(1);
    expect(output.duplicates[0]!.key).toBe("PAYMENT|7|2026-04-01");
    expect(output.duplicates[0]!.occurrences).toHaveLength(2);
  });

  it("prints batch totals and duplicate groups as text for several paths", () => {
    const first = tempFile("first.xml", exportWith("7", "20260401"));
    const second = tempFile("second.xml", exportWith("8", "20260402"));
    const io = capture();

    expect(main(["node", "preview", first, second], io.streams)).toBe(0);
    const text = io.out.join("\n");

    expect(text).toContain("Batch totals");
    expect(text).toContain("files: 2");
    expect(text).toContain("vouchers: 2 (2 ready)");
    expect(text).not.toContain("Cross-file duplicates");
  });

  it("keeps going after a bad file and exits 1 at the end", () => {
    const batchDir = mkdtempSync(join(dir, "partial-"));
    writeFileSync(join(batchDir, "good.xml"), exportWith("7", "20260401"));
    writeFileSync(join(batchDir, "broken.xml"), "<ENVELOPE><BODY>");
    const io = capture();

    expect(main(["node", "preview", "--json", batchDir], io.streams)).toBe(1);
    const output = JSON.parse(io.out.join("\n")) as {
      files: unknown[];
      errors: { file: string; code: string }[];
    };
    expect(output.files).toHaveLength(1);
    expect(output.errors).toEqual([
      expect.objectContaining({ file: expect.stringContaining("broken.xml"), code: "xml.unclosed" }),
    ]);
  });

  it("refuses a directory that has no XML files", () => {
    const emptyDir = mkdtempSync(join(dir, "empty-"));
    const io = capture();

    expect(main(["node", "preview", emptyDir], io.streams)).toBe(1);
    expect(io.out).toEqual([]);
    expect(io.err.join("\n")).toContain("file.no-xml");
  });
});

/** Same envelope with a chosen voucher number and date, for batch fixtures. */
function exportWith(number: string, date: string): string {
  return EXPORT.replace("<DATE>20260401</DATE>", `<DATE>${date}</DATE>`).replace(
    "<VOUCHERNUMBER>7</VOUCHERNUMBER>",
    `<VOUCHERNUMBER>${number}</VOUCHERNUMBER>`,
  );
}
