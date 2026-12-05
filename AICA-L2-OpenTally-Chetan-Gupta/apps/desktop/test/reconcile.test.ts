/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { createActionRegistry, type ActionRegistry, type ActionResult } from "../src/index.js";
import type { TallyReconciliation } from "../src/actions/reconcile.js";

const roots: string[] = [];
const registries: ActionRegistry[] = [];
const NOW = () => new Date("2026-04-01T10:00:00.000Z");

afterEach(() => {
  for (const registry of registries.splice(0)) registry.invoke("company.close");
  for (const root of roots.splice(0)) rmSync(root, { recursive: true, force: true });
});

function ok<T>(result: ActionResult): T {
  if (!result.ok) throw new Error(`expected ok, got ${result.error.code}: ${result.error.message}`);
  return result.data as T;
}

function dir(): string {
  const path = mkdtempSync(join(tmpdir(), "opentally-reconcile-"));
  roots.push(path);
  return path;
}

function file(name: string, payload: string): string {
  const path = join(dir(), name);
  writeFileSync(path, payload);
  return path;
}

function ledgerLine(name: string, amount: string, debit: boolean): string {
  return `<ALLLEDGERENTRIES.LIST><LEDGERNAME>${name}</LEDGERNAME>
    <ISDEEMEDPOSITIVE>${debit ? "Yes" : "No"}</ISDEEMEDPOSITIVE>
    <AMOUNT>${debit ? `-${amount}` : amount}</AMOUNT></ALLLEDGERENTRIES.LIST>`;
}

function voucherEntry(number: string, date: string, amount: string, type = "Payment"): string {
  return `<TALLYMESSAGE><VOUCHER>
    <DATE>${date}</DATE>
    <VOUCHERTYPENAME>${type}</VOUCHERTYPENAME>
    <VOUCHERNUMBER>${number}</VOUCHERNUMBER>
    ${ledgerLine("Rent", amount, true)}
    ${ledgerLine("Cash", amount, false)}
  </VOUCHER></TALLYMESSAGE>`;
}

function envelope(body: string, ledgers = ["Cash", "Rent"]): string {
  const masters = ledgers.map((name) => `<TALLYMESSAGE><LEDGER NAME="${name}"/></TALLYMESSAGE>`).join("");
  return `<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA><REQUESTDATA>
    ${masters}${body}
  </REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>`;
}

function setup(): ActionRegistry {
  const registry = createActionRegistry({ dataRoot: dir(), actor: "test", now: NOW });
  registries.push(registry);
  ok(registry.invoke("company.create", { name: "Reconcile Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }));
  const groups = ok<{ id: string; name: string }[]>(registry.invoke("masters.groups.list"));
  const groupId = (name: string): string => groups.find((group) => group.name === name)!.id;
  const cash = ok<{ id: string }>(
    registry.invoke("masters.ledgers.create", { name: "Cash", groupId: groupId("Cash-in-Hand"), isCash: true }),
  );
  const rent = ok<{ id: string }>(
    registry.invoke("masters.ledgers.create", { name: "Rent", groupId: groupId("Indirect Expenses") }),
  );
  ok(
    registry.invoke("vouchers.post", {
      type: "PAYMENT",
      date: "2026-04-05",
      entries: [
        { ledgerId: rent.id, dr: 4400, cr: 0 },
        { ledgerId: cash.id, dr: 0, cr: 4400 },
      ],
    }),
  );
  return registry;
}

describe("tally.reconcile", () => {
  it("separates matches, missing vouchers and missing masters", () => {
    const registry = setup();
    const path = file(
      "export.xml",
      envelope(
        voucherEntry("1", "20260405", "44.00") + voucherEntry("2", "20260406", "100.00"),
        ["Cash", "Rent", "GST Payable"],
      ),
    );

    const result = ok<TallyReconciliation>(registry.invoke("tally.reconcile", { path }));

    expect(result.identity).toBe("number-date-type");
    expect(result.counts).toEqual({
      fileVouchers: 2,
      matched: 1,
      amountDiffers: 0,
      missingInCompany: 1,
      rejected: 0,
      companyOnly: 0,
      mastersExisting: 2,
      mastersMissing: 1,
    });
    expect(result.vouchers.map((row) => row.status)).toEqual(["matches", "missing-in-company"]);
    expect(result.masters.ledgers).toEqual([
      { name: "Cash", status: "exists", detail: "Cash-in-Hand" },
      { name: "Rent", status: "exists", detail: "Indirect Expenses" },
      { name: "GST Payable", status: "missing-in-company" },
    ]);
  });

  it("flags a voucher whose number and date match but amount differs", () => {
    const registry = setup();
    const path = file("different.xml", envelope(voucherEntry("1", "20260405", "99.00")));

    const result = ok<TallyReconciliation>(registry.invoke("tally.reconcile", { path }));

    expect(result.counts.amountDiffers).toBe(1);
    expect(result.counts.matched).toBe(0);
    expect(result.vouchers[0]).toMatchObject({
      status: "amount-differs",
      number: "1",
      date: "2026-04-05",
      fileAmount: 9900,
      companyAmount: 4400,
    });
  });

  it("reports company vouchers that are absent from the file", () => {
    const registry = setup();
    const path = file("empty.xml", envelope(""));

    const result = ok<TallyReconciliation>(registry.invoke("tally.reconcile", { path }));

    expect(result.counts.companyOnly).toBe(1);
    expect(result.companyOnly).toEqual([{ type: "PAYMENT", number: "1", date: "2026-04-05", amount: 4400 }]);
  });

  it("defaults to type+number+date but can ignore type on request", () => {
    const registry = setup();
    // Same number and date, different type: type-aware identity ke liye missing, type-ignoring ke liye match.
    const path = file("receipt.xml", envelope(voucherEntry("1", "20260405", "44.00", "Receipt")));

    const strict = ok<TallyReconciliation>(registry.invoke("tally.reconcile", { path }));
    expect(strict.vouchers[0]!.status).toBe("missing-in-company");

    const loose = ok<TallyReconciliation>(
      registry.invoke("tally.reconcile", { path, identity: "number-date" }),
    );
    expect(loose.identity).toBe("number-date");
    expect(loose.vouchers[0]!.status).toBe("matches");
  });

  it("keeps rejected vouchers out of the match counts but reports them", () => {
    const registry = setup();
    const unbalanced = `<TALLYMESSAGE><VOUCHER><DATE>20260407</DATE>
      <VOUCHERTYPENAME>Payment</VOUCHERTYPENAME><VOUCHERNUMBER>3</VOUCHERNUMBER>
      ${ledgerLine("Rent", "10.00", true)}
    </VOUCHER></TALLYMESSAGE>`;
    const path = file("unbalanced.xml", envelope(unbalanced));

    const result = ok<TallyReconciliation>(registry.invoke("tally.reconcile", { path }));

    expect(result.counts.rejected).toBe(1);
    expect(result.counts.missingInCompany).toBe(0);
    expect(result.vouchers[0]).toMatchObject({ status: "rejected", issue: "tally.unbalanced" });
    // File me aaya rejected voucher company-only count me nahi aana chahiye.
    expect(result.counts.companyOnly).toBe(1);
  });

  it("requires an open company and rejects a bad identity", () => {
    const registry = createActionRegistry({ dataRoot: dir(), actor: "test", now: NOW });
    registries.push(registry);
    const path = file("export.xml", envelope(""));

    expect(registry.invoke("tally.reconcile", { path })).toMatchObject({
      ok: false,
      error: { code: "action.no-company" },
    });

    setup();
    expect(registries.at(-1)!.invoke("tally.reconcile", { path, identity: "guid" })).toMatchObject({
      ok: false,
      error: { code: "action.input", field: "identity" },
    });
  });
});
