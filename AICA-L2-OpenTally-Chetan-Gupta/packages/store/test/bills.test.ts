/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Bill-wise tests: allocations post hote hain, open balance sirf POSTED vouchers se banta hai,
 * settlement reference ke against hota hai, aur reversal/alter history ko double-count nahi karte.
 */
import { afterEach, describe, expect, it } from "vitest";
import { parseRupees } from "@opentally/core";
import { StoreError, type CompanyHandle, type VoucherDraft } from "../src/index.js";
import { cleanupStoreTest, codeOf, cr, dr, fixture, groupId, sample } from "./support.js";

afterEach(cleanupStoreTest);

const SALE_DATE = "2026-04-10";
const DUE_DATE = "2026-05-10";

function billLedger(handle: CompanyHandle, name = "Bill Party", group = "Sundry Debtors"): string {
  return handle.ledgers.create({ name, groupId: groupId(handle, group), billWise: true }).id;
}

function postSale(handle: CompanyHandle, salesId: string, party: string) {
  return handle.vouchers.post({
    type: "SALES",
    date: SALE_DATE,
    entries: [dr(party, parseRupees("1180")), cr(salesId, parseRupees("1180"))],
    bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("1180"), dueDate: DUE_DATE }],
  });
}

function issuesOf(run: () => unknown): string[] {
  try {
    run();
  } catch (error) {
    if (error instanceof StoreError) return error.issues.map((issue) => issue.code);
    throw error;
  }
  return [];
}

describe("bill-wise allocations", () => {
  it("stores the ledger flag and posts a new bill", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);

    expect(handle.ledgers.list().find((ledger) => ledger.id === party)?.billWise).toBe(true);

    const sale = handle.vouchers.post({
      type: "SALES",
      date: SALE_DATE,
      entries: [dr(party, parseRupees("1180")), cr(f.sales, parseRupees("1180"))],
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("1180"), dueDate: DUE_DATE }],
    });

    expect(sale.bills).toEqual([
      {
        ledgerId: party,
        type: "NEW",
        reference: "INV-1",
        billDate: SALE_DATE,
        dueDate: DUE_DATE,
        amount: parseRupees("1180"),
      },
    ]);

    const report = handle.reports.outstandingBills("2026-04-30");
    expect(report.rows).toHaveLength(1);
    expect(report.rows[0]).toMatchObject({
      ledgerId: party,
      reference: "INV-1",
      kind: "receivable",
      original: parseRupees("1180"),
      settled: 0,
      outstanding: parseRupees("1180"),
      billDate: SALE_DATE,
      dueDate: DUE_DATE,
    });
    expect(report.totals).toMatchObject({ receivable: parseRupees("1180"), payable: 0, bills: 1 });
  });

  it("settles a bill against its reference and reports ageing", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);

    handle.vouchers.post({
      type: "SALES",
      date: SALE_DATE,
      entries: [dr(party, parseRupees("1180")), cr(f.sales, parseRupees("1180"))],
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("1180"), dueDate: DUE_DATE }],
    });
    handle.vouchers.post({
      type: "RECEIPT",
      date: "2026-04-20",
      entries: [dr(f.bank, parseRupees("500")), cr(party, parseRupees("500"))],
      bills: [{ ledgerId: party, type: "AGAINST_REF", reference: "INV-1", amount: parseRupees("500") }],
    });

    const report = handle.reports.outstandingBills("2026-06-09");
    expect(report.rows).toHaveLength(1);
    expect(report.rows[0]).toMatchObject({
      original: parseRupees("1180"),
      settled: parseRupees("500"),
      outstanding: parseRupees("680"),
      overdueDays: 30,
    });
    expect(report.totals.overdueReceivable).toBe(parseRupees("680"));
  });

  it("rejects allocations that do not add up to the ledger entry", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);
    const draft: VoucherDraft = {
      type: "SALES",
      date: SALE_DATE,
      entries: [dr(party, parseRupees("1180")), cr(f.sales, parseRupees("1180"))],
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("1000") }],
    };

    expect(issuesOf(() => handle.vouchers.post(draft))).toContain("bill.total");
    expect(handle.vouchers.list()).toHaveLength(0);
  });

  it("rejects bills on a ledger that is not bill-wise enabled", () => {
    const handle = sample();
    const f = fixture(handle);
    const draft: VoucherDraft = {
      type: "SALES",
      date: SALE_DATE,
      entries: [dr(f.debtor, parseRupees("1180")), cr(f.sales, parseRupees("1180"))],
      bills: [{ ledgerId: f.debtor, type: "NEW", reference: "INV-1", amount: parseRupees("1180") }],
    };

    expect(issuesOf(() => handle.vouchers.post(draft))).toContain("bill.not-enabled");
  });

  it("rejects settling an unknown bill or more than its outstanding", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);

    handle.vouchers.post({
      type: "SALES",
      date: SALE_DATE,
      entries: [dr(party, parseRupees("1180")), cr(f.sales, parseRupees("1180"))],
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("1180") }],
    });

    const unknown: VoucherDraft = {
      type: "RECEIPT",
      date: SALE_DATE,
      entries: [dr(f.bank, parseRupees("100")), cr(party, parseRupees("100"))],
      bills: [{ ledgerId: party, type: "AGAINST_REF", reference: "INV-9", amount: parseRupees("100") }],
    };
    expect(issuesOf(() => handle.vouchers.post(unknown))).toContain("bill.not-found");

    const tooMuch: VoucherDraft = {
      type: "RECEIPT",
      date: SALE_DATE,
      entries: [dr(f.bank, parseRupees("2000")), cr(party, parseRupees("2000"))],
      bills: [{ ledgerId: party, type: "AGAINST_REF", reference: "INV-1", amount: parseRupees("2000") }],
    };
    expect(issuesOf(() => handle.vouchers.post(tooMuch))).toContain("bill.over-settled");
  });

  it("rejects a second open bill with the same reference", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);
    const draft = (): VoucherDraft => ({
      type: "SALES",
      date: SALE_DATE,
      entries: [dr(party, parseRupees("500")), cr(f.sales, parseRupees("500"))],
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("500") }],
    });

    handle.vouchers.post(draft());
    expect(issuesOf(() => handle.vouchers.post(draft()))).toContain("bill.duplicate");
  });

  it("reversal and alter do not double count", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);

    const sale = handle.vouchers.post({
      type: "SALES",
      date: SALE_DATE,
      entries: [dr(party, parseRupees("1180")), cr(f.sales, parseRupees("1180"))],
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("1180") }],
    });

    const revised = handle.vouchers.alter(sale.id, {
      bills: [{ ledgerId: party, type: "NEW", reference: "INV-2", amount: parseRupees("1180") }],
    });
    expect(handle.reports.outstandingBills("2026-04-30").rows.map((row) => row.reference)).toEqual(["INV-2"]);

    handle.vouchers.reverse(revised.id);
    expect(handle.reports.outstandingBills("2026-04-30").rows).toHaveLength(0);
    expect(handle.reports.outstandingBills("2026-04-30").totals.receivable).toBe(0);
  });

  it("tracks creditors as payables", () => {
    const handle = sample();
    const f = fixture(handle);
    const supplier = billLedger(handle, "Bill Supplier", "Sundry Creditors");

    handle.vouchers.post({
      type: "PURCHASE",
      date: SALE_DATE,
      entries: [dr(f.purchases, parseRupees("900")), cr(supplier, parseRupees("900"))],
      bills: [{ ledgerId: supplier, type: "NEW", reference: "BILL-7", amount: parseRupees("900") }],
    });
    handle.vouchers.post({
      type: "PAYMENT",
      date: "2026-04-15",
      entries: [dr(supplier, parseRupees("400")), cr(f.bank, parseRupees("400"))],
      bills: [{ ledgerId: supplier, type: "AGAINST_REF", reference: "BILL-7", amount: parseRupees("400") }],
    });

    const report = handle.reports.outstandingBills("2026-04-30");
    expect(report.rows[0]).toMatchObject({ reference: "BILL-7", kind: "payable", outstanding: parseRupees("500") });
    expect(report.totals).toMatchObject({ payable: parseRupees("500"), receivable: 0 });
  });

  it("reports corrupt bill rows instead of guessing", () => {
    const handle = sample();
    expect(codeOf(() => handle.reports.outstandingBills("2026-02-30"))).toBe("report.asOf");
  });

  it("rejects a due date that falls before the bill date", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);
    expect(
      issuesOf(() =>
        handle.vouchers.post({
          type: "SALES",
          date: SALE_DATE,
          entries: [dr(party, parseRupees("100")), cr(f.sales, parseRupees("100"))],
          bills: [{ ledgerId: party, type: "NEW", reference: "INV-D", amount: parseRupees("100"), dueDate: "2026-04-09" }],
        }),
      ),
    ).toContain("bill.date");
  });

  it("keeps the opening bill's due date when a settlement carries its own dates", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);
    postSale(handle, f.sales, party);
    handle.vouchers.post({
      type: "RECEIPT",
      date: "2026-04-20",
      entries: [dr(f.bank, parseRupees("100")), cr(party, parseRupees("100"))],
      bills: [
        { ledgerId: party, type: "AGAINST_REF", reference: "INV-1", amount: parseRupees("100"), billDate: "2026-04-01", dueDate: "2026-04-02" },
      ],
    });
    expect(handle.reports.outstandingBills(DUE_DATE).rows[0]).toMatchObject({
      billDate: SALE_DATE,
      dueDate: DUE_DATE,
      overdueDays: 0,
    });
  });

  it("still shows a bill on dates before it was reversed", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);
    const sale = postSale(handle, f.sales, party);
    handle.vouchers.reverse(sale.id, { date: "2026-06-01" });

    expect(handle.reports.outstandingBills("2026-04-30").totals.receivable).toBe(parseRupees("1180"));
    expect(handle.reports.outstandingBills("2026-06-01").rows).toHaveLength(0);
  });

  it("restores a bill when its reversal is itself reversed", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);
    const sale = postSale(handle, f.sales, party);
    const reversal = handle.vouchers.reverse(sale.id, { date: "2026-04-15" });
    handle.vouchers.reverse(reversal.id, { date: "2026-04-18" });

    expect(handle.reports.outstandingBills("2026-04-12").totals.receivable).toBe(parseRupees("1180"));
    expect(handle.reports.outstandingBills("2026-04-16").rows).toHaveLength(0);
    expect(handle.reports.outstandingBills("2026-04-30").totals.receivable).toBe(parseRupees("1180"));
  });

  it("refuses to reverse or shrink a bill that has settlements against it", () => {
    const handle = sample();
    const f = fixture(handle);
    const party = billLedger(handle);
    const sale = postSale(handle, f.sales, party);
    const receipt = handle.vouchers.post({
      type: "RECEIPT",
      date: "2026-04-20",
      entries: [dr(f.bank, parseRupees("500")), cr(party, parseRupees("500"))],
      bills: [{ ledgerId: party, type: "AGAINST_REF", reference: "INV-1", amount: parseRupees("500") }],
    });

    expect(codeOf(() => handle.vouchers.reverse(sale.id, { date: "2026-04-25" }))).toBe("bill.settled");
    expect(
      codeOf(() =>
        handle.vouchers.alter(sale.id, {
          entries: [dr(party, parseRupees("400")), cr(f.sales, parseRupees("400"))],
          bills: [{ ledgerId: party, type: "NEW", reference: "INV-1", amount: parseRupees("400") }],
        }),
      ),
    ).toBe("bill.settled");
    expect(handle.vouchers.list()).toHaveLength(2);

    // Pehle receipt ulto, phir sale: yahi sahi order hai.
    handle.vouchers.reverse(receipt.id, { date: "2026-04-25" });
    handle.vouchers.reverse(sale.id, { date: "2026-04-25" });
    expect(handle.reports.outstandingBills("2026-04-30").rows).toHaveLength(0);
  });
});
