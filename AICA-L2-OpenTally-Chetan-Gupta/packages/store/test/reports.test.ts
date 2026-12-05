/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Report tests: chhe reports store ke live postings se, period filtering, typed period errors aur
 * alter/reverse ka report par asar. Expected numbers haath se compute kiye gaye hain.
 */
import { afterEach, describe, expect, it } from "vitest";
import { parseRupees } from "@opentally/core";
import { RANGE, cleanupStoreTest, codeOf, cr, dr, fixture, groupId, sample } from "./support.js";

const APRIL = { from: "2026-04-01", to: "2026-04-30" };
const MAY = { from: "2026-05-01", to: "2026-05-31" };

afterEach(cleanupStoreTest);

describe("report periods", () => {
  it("defaults to the company fiscal year and rejects invalid periods", () => {
    const handle = sample();

    expect(handle.reports.fiscalYearPeriod()).toEqual(RANGE);
    expect(codeOf(() => handle.reports.trialBalance({ from: "2026-05-01", to: "2026-04-01" }))).toBe("report.period");
    expect(codeOf(() => handle.reports.trialBalance({ from: "2026-02-30", to: "2026-04-01" }))).toBe("report.from");
    expect(codeOf(() => handle.reports.profitAndLoss({ from: "2026-04-01", to: "31-03-2027" }))).toBe("report.to");
    expect(codeOf(() => handle.reports.balanceSheet("31-03-2027"))).toBe("report.asOf");
    expect(codeOf(() => handle.reports.stockSummary("2027-04-31"))).toBe("report.asOf");
    expect(codeOf(() => handle.reports.ledger("missing", RANGE))).toBe("ledger.not-found");
  });
});

describe("wired reports", () => {
  it("serves a trial balance that ties and honours the period", () => {
    const handle = sample();
    const f = fixture(handle);
    handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 118_000), cr(f.sales, 118_000)],
    });
    handle.vouchers.post({
      type: "SALES",
      date: "2026-05-10",
      entries: [dr(f.debtor, 50_000), cr(f.sales, 50_000)],
    });

    const april = handle.reports.trialBalance(APRIL);
    expect(april.difference).toBe(0);
    expect(april.rows.find((row) => row.ledgerId === f.debtor)?.closing).toBe(118_000);

    const full = handle.reports.trialBalance(RANGE);
    expect(full.rows.find((row) => row.ledgerId === f.debtor)?.closing).toBe(168_000);
    expect(full.rows.find((row) => row.ledgerId === f.sales)?.closing).toBe(-168_000);
    expect(full.totalDr).toBe(168_000);
    expect(full.totalCr).toBe(168_000);

    // Drill: TB row -> ledger statement for the same ledger and period.
    const drill = april.rows.find((row) => row.ledgerId === f.debtor)!;
    expect(handle.reports.ledger(drill.ledgerId, APRIL).closing).toBe(drill.closing);
  });

  it("serves a balance sheet as of a date", () => {
    const handle = sample();
    const f = fixture(handle);
    handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 118_000), cr(f.sales, 118_000)],
    });

    const april = handle.reports.balanceSheet("2026-04-30");
    // Cash opening ₹10,000 = 1,000,000 paise; sale ₹1,180 = 118,000 paise.
    expect(april).toMatchObject({
      asOf: "2026-04-30",
      assets: 1_118_000,
      liabilities: 1_000_000,
      netProfit: 118_000,
      difference: 0,
    });

    handle.vouchers.post({
      type: "SALES",
      date: "2026-05-10",
      entries: [dr(f.debtor, 20_000), cr(f.sales, 20_000)],
    });
    expect(handle.reports.balanceSheet("2026-04-30").assets).toBe(1_118_000);
    expect(handle.reports.balanceSheet("2026-05-31").assets).toBe(1_138_000);
    expect(handle.reports.balanceSheet("2026-05-31").difference).toBe(0);
  });

  it("serves profit and loss for the selected period", () => {
    const handle = sample();
    const f = fixture(handle);
    const rent = handle.ledgers.create({ name: "Rent", groupId: groupId(handle, "Indirect Expenses") }).id;
    handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 100_000), cr(f.sales, 100_000)],
    });
    handle.vouchers.post({
      type: "JOURNAL",
      date: "2026-05-10",
      entries: [dr(rent, 40_000), cr(f.cash, 40_000)],
    });

    expect(handle.reports.profitAndLoss(APRIL)).toMatchObject({ income: 100_000, expenses: 0, netProfit: 100_000 });
    expect(handle.reports.profitAndLoss(MAY)).toMatchObject({ income: 0, expenses: 40_000, netProfit: -40_000 });
    expect(handle.reports.profitAndLoss(RANGE).netProfit).toBe(60_000);
  });

  it("serves a day book with drill ids", () => {
    const handle = sample();
    const f = fixture(handle);
    const sale = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      narration: "counter sale",
      entries: [dr(f.debtor, 118_000), cr(f.sales, 118_000)],
    });
    const receipt = handle.vouchers.post({
      type: "RECEIPT",
      date: "2026-04-20",
      entries: [dr(f.bank, 118_000), cr(f.debtor, 118_000)],
    });
    handle.vouchers.post({
      type: "PURCHASE",
      date: "2026-05-02",
      entries: [dr(f.purchases, 1_000), cr(f.creditor, 1_000)],
    });

    const rows = handle.reports.dayBook(APRIL);
    expect(rows.map((row) => row.voucherId)).toEqual([sale.id, receipt.id]);
    expect(rows[0]).toMatchObject({
      date: "2026-04-10",
      type: "SALES",
      number: "1",
      amount: 118_000,
      narration: "counter sale",
    });
    expect(handle.vouchers.get(rows[0]!.voucherId)?.status).toBe("POSTED");
  });

  it("serves a ledger statement with the opening brought forward", () => {
    const handle = sample();
    const f = fixture(handle);
    const sale = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 60_000), cr(f.sales, 60_000)],
    });
    const receipt = handle.vouchers.post({
      type: "RECEIPT",
      date: "2026-05-10",
      entries: [dr(f.bank, 20_000), cr(f.debtor, 20_000)],
    });

    expect(handle.reports.ledger(f.cash, APRIL).opening).toBe(1_000_000);

    const april = handle.reports.ledger(f.debtor, APRIL);
    expect(april.opening).toBe(0);
    expect(april.closing).toBe(60_000);
    expect(april.rows).toHaveLength(1);

    const may = handle.reports.ledger(f.debtor, MAY);
    expect(may.opening).toBe(60_000);
    expect(may.closing).toBe(40_000);
    expect(may.rows).toHaveLength(1);

    const full = handle.reports.ledger(f.debtor, RANGE);
    expect(full.rows.map((row) => row.voucherId)).toEqual([sale.id, receipt.id]);
    expect(full.closing).toBe(40_000);
  });

  it("serves a stock summary valued by moving average", () => {
    const handle = sample();
    const f = fixture(handle);
    handle.vouchers.post({
      type: "PURCHASE",
      date: "2026-04-10",
      entries: [dr(f.purchases, 50_000), cr(f.creditor, 50_000)],
      stock: [{ itemId: f.item, godownId: f.main, direction: "IN", qty: 10_000, rate: parseRupees("50") }],
    });
    handle.vouchers.post({
      type: "SALES",
      date: "2026-05-10",
      entries: [dr(f.debtor, 30_000), cr(f.sales, 30_000)],
      stock: [{ itemId: f.item, godownId: f.main, direction: "OUT", qty: 5_000, rate: parseRupees("60") }],
    });

    const april = handle.reports.stockSummary("2026-04-30").find((row) => row.itemId === f.item)!;
    expect(april.closingQty).toBe(20_000);
    expect(april.inwardQty).toBe(10_000);
    // Opening 10 x ₹60 = ₹600, plus 10 x ₹50 = ₹500.
    expect(april.closingValue).toBe(110_000);

    const may = handle.reports.stockSummary("2026-05-31").find((row) => row.itemId === f.item)!;
    expect(may.closingQty).toBe(15_000);
    expect(may.outwardQty).toBe(5_000);
    // Average is ₹55; 5 units issued = ₹275; ₹1100 - ₹275 = ₹825.
    expect(may.closingValue).toBe(82_500);
  });

  it("reports the latest revision and nets a reversal", () => {
    const handle = sample();
    const f = fixture(handle);
    const original = handle.vouchers.post({
      type: "SALES",
      date: "2026-04-10",
      entries: [dr(f.debtor, 10_000), cr(f.sales, 10_000)],
    });
    const revised = handle.vouchers.alter(original.id, {
      entries: [dr(f.debtor, 15_000), cr(f.sales, 15_000)],
    });

    let tb = handle.reports.trialBalance(RANGE);
    expect(tb.rows.find((row) => row.ledgerId === f.sales)?.closing).toBe(-15_000);
    const book = handle.reports.dayBook(RANGE);
    expect(book).toHaveLength(1);
    expect(book[0]).toMatchObject({ voucherId: revised.id, amount: 15_000 });

    const reversal = handle.vouchers.reverse(revised.id);
    tb = handle.reports.trialBalance(RANGE);
    expect(tb.rows.find((row) => row.ledgerId === f.debtor)?.closing).toBe(0);
    expect(tb.rows.find((row) => row.ledgerId === f.sales)?.closing).toBe(0);
    expect(handle.reports.dayBook(RANGE).map((row) => row.voucherId)).toEqual([revised.id, reversal.id]);
    expect(handle.reports.profitAndLoss(RANGE).netProfit).toBe(0);
    expect(handle.reports.balanceSheet("2027-03-31").difference).toBe(0);
  });
});
