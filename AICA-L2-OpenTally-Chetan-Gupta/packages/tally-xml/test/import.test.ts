/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { describe, expect, it } from "vitest";
import { previewTallyExport } from "../src/index.js";

/**
 * Synthetic fixtures only — real company exports must never be committed. Shapes mirror a
 * Tally "Import Data" envelope: TALLYMESSAGE holds VOUCHER / LEDGER / GROUP / STOCKITEM.
 */
function envelope(messages: string, request = "Import Data", report = "Vouchers"): string {
  return `<?xml version="1.0" encoding="UTF-8"?>
<ENVELOPE>
  <HEADER><TALLYREQUEST>${request}</TALLYREQUEST></HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>${report}</REPORTNAME>
        <STATICVARIABLES><SVCURRENTCOMPANY>Demo Co</SVCURRENTCOMPANY></STATICVARIABLES>
      </REQUESTDESC>
      <REQUESTDATA>${messages}</REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>`;
}

const ENTRIES = `
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Rent</LEDGERNAME>
    <ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE>
    <AMOUNT>-44.00</AMOUNT>
  </ALLLEDGERENTRIES.LIST>
  <ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Cash</LEDGERNAME>
    <ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE>
    <AMOUNT>44.00</AMOUNT>
  </ALLLEDGERENTRIES.LIST>`;

function voucher(extra = "", entries = ENTRIES): string {
  return `<TALLYMESSAGE>
    <VOUCHER VCHTYPE="Payment" ACTION="Create">
      <DATE>20260401</DATE>
      <NARRATION>test narration</NARRATION>
      <VOUCHERTYPENAME>Payment</VOUCHERTYPENAME>
      <PARTYLEDGERNAME>Cash</PARTYLEDGERNAME>
      <VOUCHERNUMBER>7</VOUCHERNUMBER>${extra}${entries}
    </VOUCHER>
  </TALLYMESSAGE>`;
}

describe("previewTallyExport", () => {
  it("summarises a balanced accounting voucher and flags undeclared ledgers", () => {
    const summary = previewTallyExport(envelope(voucher()));

    expect(summary.kind).toBe("import");
    expect(summary.reportName).toBe("Vouchers");
    expect(summary.currentCompany).toBe("Demo Co");
    expect(summary.counts.vouchers).toEqual({ total: 1, ready: 1, rejected: 0 });

    const payment = summary.vouchers[0]!;
    expect(payment.status).toBe("ready");
    expect(payment.type).toBe("PAYMENT");
    expect(payment.date).toBe("2026-04-01");
    expect(payment.number).toBe("7");
    expect(payment.party).toBe("Cash");
    expect(payment.totalPaise).toBe(4400);
    expect(payment.balanced).toBe(true);
    expect(payment.entries).toEqual([
      { ledgerName: "Rent", dr: 4400, cr: 0 },
      { ledgerName: "Cash", dr: 0, cr: 4400 },
    ]);
    expect(payment.issues.map((issue) => issue.code)).toContain("tally.ledger-missing");
    expect(summary.missingLedgerNames).toEqual(["Cash", "Rent"]);
  });

  it("previews masters by identity only", () => {
    const masters = `
      <TALLYMESSAGE><LEDGER NAME="Cash"/></TALLYMESSAGE>
      <TALLYMESSAGE><GROUP NAME="Current Assets"/></TALLYMESSAGE>
      <TALLYMESSAGE><STOCKITEM NAME="Pen"/></TALLYMESSAGE>`;
    const summary = previewTallyExport(envelope(masters, "Export Data", "All Masters"));

    expect(summary.kind).toBe("export");
    expect(summary.ledgers).toEqual([{ status: "ready", name: "Cash", issues: [] }]);
    expect(summary.groups).toEqual([{ status: "ready", name: "Current Assets", issues: [] }]);
    expect(summary.stockItems).toEqual([{ status: "ready", name: "Pen", issues: [] }]);
    expect(summary.counts.ledgers).toEqual({ total: 1, ready: 1, rejected: 0 });
  });

  it("ignores master fields that have no verified export shape yet", () => {
    const masters = `
      <TALLYMESSAGE>
        <LEDGER NAME="Cash"><PARENT>Cash-in-Hand</PARENT><OPENINGBALANCE>not-a-number</OPENINGBALANCE></LEDGER>
      </TALLYMESSAGE>
      <TALLYMESSAGE><STOCKITEM NAME="Pen"><GSTRATE>eighteen</GSTRATE><BASEUNITS>NOS</BASEUNITS></STOCKITEM></TALLYMESSAGE>`;
    const summary = previewTallyExport(envelope(masters));

    expect(summary.ledgers[0]).toEqual({ status: "ready", name: "Cash", issues: [] });
    expect(summary.stockItems[0]).toEqual({ status: "ready", name: "Pen", issues: [] });
  });

  it("rejects masters that have no name", () => {
    const summary = previewTallyExport(envelope(`<TALLYMESSAGE><LEDGER/></TALLYMESSAGE>`));
    expect(summary.ledgers[0]!.status).toBe("rejected");
    expect(summary.ledgers[0]!.issues.map((issue) => issue.code)).toEqual(["tally.master-name"]);
  });

  it("rejects unsupported voucher types and unknown dates", () => {
    const unknownType = voucher().replace("<VOUCHERTYPENAME>Payment</VOUCHERTYPENAME>", "<VOUCHERTYPENAME>Sales Order</VOUCHERTYPENAME>");
    const badDate = voucher().replace("<DATE>20260401</DATE>", "<DATE>20260230</DATE>");

    expect(previewTallyExport(envelope(unknownType)).vouchers[0]!.issues.map((issue) => issue.code)).toContain(
      "tally.voucher-type",
    );
    expect(previewTallyExport(envelope(badDate)).vouchers[0]!.status).toBe("rejected");
    expect(previewTallyExport(envelope(badDate)).vouchers[0]!.issues.map((issue) => issue.code)).toContain(
      "tally.voucher-date",
    );
  });

  it("rejects unbalanced vouchers and vouchers with no accounting entries", () => {
    const unbalanced = voucher().replace("<AMOUNT>44.00</AMOUNT>", "<AMOUNT>45.00</AMOUNT>");
    const empty = voucher("", "");

    const unbalancedPreview = previewTallyExport(envelope(unbalanced)).vouchers[0]!;
    expect(unbalancedPreview.status).toBe("rejected");
    expect(unbalancedPreview.balanced).toBe(false);
    expect(unbalancedPreview.issues.map((issue) => issue.code)).toContain("tally.unbalanced");

    expect(previewTallyExport(envelope(empty)).vouchers[0]!.issues.map((issue) => issue.code)).toContain(
      "tally.voucher-entries",
    );
  });

  it("rejects cancelled vouchers", () => {
    const cancelled = voucher("<ISCANCELLED>Yes</ISCANCELLED>");
    expect(previewTallyExport(envelope(cancelled)).vouchers[0]!.issues.map((issue) => issue.code)).toContain(
      "tally.voucher-cancelled",
    );
  });

  it("rejects duplicate masters within one file", () => {
    const duplicates = `
      <TALLYMESSAGE><LEDGER NAME="Cash"><PARENT>Cash-in-Hand</PARENT></LEDGER></TALLYMESSAGE>
      <TALLYMESSAGE><LEDGER NAME="cash"><PARENT>Cash-in-Hand</PARENT></LEDGER></TALLYMESSAGE>`;
    const summary = previewTallyExport(envelope(duplicates));

    expect(summary.ledgers.map((ledger) => ledger.status)).toEqual(["ready", "rejected"]);
    expect(summary.ledgers[1]!.issues.map((issue) => issue.code)).toContain("tally.duplicate");
  });

  it("keeps entity issues on the entity instead of repeating them in summary.issues", () => {
    const summary = previewTallyExport(
      envelope(`<TALLYMESSAGE><LEDGER/></TALLYMESSAGE>` + voucher()),
    );

    expect(summary.issues).toEqual([]);
    expect(summary.ledgers[0]!.issues.map((issue) => issue.code)).toEqual(["tally.master-name"]);
    expect(summary.vouchers[0]!.issues.map((issue) => issue.code)).toContain("tally.ledger-missing");
  });

  it("reports unsupported entity tags and an empty envelope", () => {
    const withUnknown = `<TALLYMESSAGE><WIDGET NAME="x"/></TALLYMESSAGE>`;
    const summary = previewTallyExport(envelope(withUnknown));

    expect(summary.unsupportedTags).toEqual(["WIDGET"]);
    expect(previewTallyExport(envelope("")).issues.map((issue) => issue.code)).toContain("tally.empty");
  });

  it("does not import inventory lines yet but still counts them", () => {
    const stockJournal = `<TALLYMESSAGE>
      <VOUCHER>
        <DATE>20260401</DATE>
        <VOUCHERTYPENAME>Stock Journal</VOUCHERTYPENAME>
        <VOUCHERNUMBER>1</VOUCHERNUMBER>
        <ALLINVENTORYENTRIES.LIST><STOCKITEMNAME>Pen</STOCKITEMNAME><ACTUALQTY>10 NOS</ACTUALQTY></ALLINVENTORYENTRIES.LIST>
      </VOUCHER>
    </TALLYMESSAGE>`;
    const preview = previewTallyExport(envelope(stockJournal)).vouchers[0]!;

    expect(preview.inventoryLines).toBe(1);
    expect(preview.status).toBe("rejected");
    expect(preview.issues.map((issue) => issue.code)).toEqual(
      expect.arrayContaining(["tally.inventory-not-imported", "tally.voucher-entries"]),
    );
  });

  it("rejects amounts with more than two decimals instead of rounding", () => {
    const preview = previewTallyExport(envelope(voucher().replace("-44.00", "-44.001"))).vouchers[0]!;
    expect(preview.issues.map((issue) => issue.code)).toContain("tally.amount");
    expect(preview.status).toBe("rejected");
  });

  it("flags an unsupported envelope request", () => {
    const summary = previewTallyExport(envelope(voucher(), "Execute"));
    expect(summary.kind).toBe("unknown");
    expect(summary.issues.map((issue) => issue.code)).toContain("tally.request");
  });
});
