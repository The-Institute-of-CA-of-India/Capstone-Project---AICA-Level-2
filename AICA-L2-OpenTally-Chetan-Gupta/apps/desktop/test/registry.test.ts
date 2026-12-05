/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { Group, Ledger } from "@opentally/core";
import type { VoucherRecord } from "@opentally/store";
import { afterEach, describe, expect, it } from "vitest";
import { createActionRegistry, type ActionRegistry, type ActionResult } from "../src/index.js";

const roots: string[] = [];
const registries: ActionRegistry[] = [];
const NOW = () => new Date("2026-04-01T10:00:00.000Z");

afterEach(() => {
  for (const registry of registries.splice(0)) registry.invoke("company.close");
  for (const root of roots.splice(0)) rmSync(root, { recursive: true, force: true });
});

function setup(): ActionRegistry {
  const dataRoot = mkdtempSync(join(tmpdir(), "opentally-actions-"));
  roots.push(dataRoot);
  const registry = createActionRegistry({ dataRoot, actor: "test", now: NOW });
  registries.push(registry);
  return registry;
}

function okData<T>(result: ActionResult): T {
  if (!result.ok) throw new Error(`expected ok, got ${result.error.code}: ${result.error.message}`);
  return result.data as T;
}

describe("action registry", () => {
  it("lists every registered action once, sorted by name", () => {
    const names = setup()
      .list()
      .map((action) => action.name);

    expect(names).toEqual([...names].sort());
    expect(new Set(names).size).toBe(names.length);
    expect(names).toHaveLength(29);
    expect(names).toEqual(
      expect.arrayContaining([
        "company.create",
        "company.open",
        "masters.ledgers.create",
        "masters.groups.list",
        "vouchers.post",
        "reports.trialBalance",
        "reports.outstandingBills",
        "reports.balanceSheet",
        "audit.list",
        "tally.preview",
        "tally.reconcile",
      ]),
    );
  });

  it("rejects unknown actions and company-gated actions without a company", () => {
    const registry = setup();

    const unknown = registry.invoke("does.notExist");
    expect(unknown).toMatchObject({ ok: false, error: { code: "action.unknown" } });

    const noCompany = registry.invoke("masters.ledgers.list");
    expect(noCompany).toMatchObject({ ok: false, error: { code: "action.no-company" } });
  });

  it("reports input problems with the offending field", () => {
    const result = setup().invoke("company.create", { fyStart: "2026-04-01", booksBegin: "2026-04-01" });

    expect(result).toMatchObject({ ok: false, error: { code: "action.input", field: "name" } });
  });

  it("runs a company journey and keeps reports tied", () => {
    const registry = setup();

    const company = okData<{ id: string; name: string }>(
      registry.invoke("company.create", {
        name: "Demo Co",
        fyStart: "2026-04-01",
        booksBegin: "2026-04-01",
      }),
    );
    expect(company.name).toBe("Demo Co");
    expect(okData<{ id: string }>(registry.invoke("company.current")).id).toBe(company.id);

    const groups = okData<Group[]>(registry.invoke("masters.groups.list"));
    expect(groups).toHaveLength(28);
    const cashInHand = groups.find((group) => group.name === "Cash-in-Hand");
    const indirectExpenses = groups.find((group) => group.name === "Indirect Expenses");
    expect(cashInHand).toBeDefined();
    expect(indirectExpenses).toBeDefined();

    const cash = okData<Ledger>(
      registry.invoke("masters.ledgers.create", {
        name: "Cash",
        groupId: cashInHand!.id,
        isCash: true,
      }),
    );
    const rent = okData<Ledger>(
      registry.invoke("masters.ledgers.create", {
        name: "Rent",
        groupId: indirectExpenses!.id,
      }),
    );

    const posted = registry.invoke("vouchers.post", {
      type: "PAYMENT",
      date: "2026-04-05",
      entries: [
        { ledgerId: rent.id, dr: 4400, cr: 0 },
        { ledgerId: cash.id, dr: 0, cr: 4400 },
      ],
    });
    const voucher = okData<VoucherRecord>(posted);

    // Action ka trace id store audit row tak pahunchta hai — warna UI log aur audit alag rehte.
    const auditEntries = okData<{ action: string; entityId: string; traceId: string }[]>(
      registry.invoke("audit.list"),
    );
    const postRow = auditEntries.find((entry) => entry.action === "post" && entry.entityId === voucher.id);
    expect(postRow?.traceId).toBe(posted.traceId);

    const trialBalance = okData<{ totalDr: number; totalCr: number; difference: number }>(
      registry.invoke("reports.trialBalance", { from: "2026-04-01", to: "2026-04-30" }),
    );
    expect(trialBalance.totalDr).toBe(4400);
    expect(trialBalance.totalCr).toBe(4400);
    expect(trialBalance.difference).toBe(0);

    const balanceSheet = okData<{ difference: number }>(
      registry.invoke("reports.balanceSheet", { asOf: "2026-04-30" }),
    );
    expect(balanceSheet.difference).toBe(0);

    expect(okData<VoucherRecord[]>(registry.invoke("vouchers.list"))).toHaveLength(1);

    expect(okData<null>(registry.invoke("company.close"))).toBeNull();
    expect(okData<null>(registry.invoke("company.current"))).toBeNull();
    expect(registry.invoke("masters.ledgers.list")).toMatchObject({ ok: false, error: { code: "action.no-company" } });
  });

  it("closes the previous database handle when the company is switched", () => {
    const registry = setup();
    const first = okData<{ id: string; folder: string }>(
      registry.invoke("company.create", { name: "First Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }),
    );
    const second = okData<{ id: string }>(
      registry.invoke("company.create", { name: "Second Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }),
    );

    expect(okData<{ id: string }>(registry.invoke("company.current")).id).toBe(second.id);
    // Windows par khula company.db folder ko lock rakhta hai; leak hua handle rmSync ko fail karta hai.
    expect(() => rmSync(first.folder, { recursive: true, maxRetries: 3, retryDelay: 50 })).not.toThrow();
  });

  it("previews a Tally export through the same registry", () => {
    const registry = setup();
    const dir = mkdtempSync(join(tmpdir(), "opentally-actions-xml-"));
    roots.push(dir);

    const path = join(dir, "export.xml");
    writeFileSync(
      path,
      `<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA><REQUESTDATA>
        <TALLYMESSAGE><VOUCHER><DATE>20260401</DATE><VOUCHERTYPENAME>Payment</VOUCHERTYPENAME>
          <VOUCHERNUMBER>1</VOUCHERNUMBER>
          <ALLLEDGERENTRIES.LIST><LEDGERNAME>A</LEDGERNAME><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE><AMOUNT>-5.00</AMOUNT></ALLLEDGERENTRIES.LIST>
          <ALLLEDGERENTRIES.LIST><LEDGERNAME>B</LEDGERNAME><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE><AMOUNT>5.00</AMOUNT></ALLLEDGERENTRIES.LIST>
        </VOUCHER></TALLYMESSAGE>
      </REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>`,
    );

    const summary = okData<{ vouchers: unknown[]; kind: string }>(registry.invoke("tally.preview", { path }));
    expect(summary.kind).toBe("import");
    expect(summary.vouchers).toHaveLength(1);

    const broken = join(dir, "broken.xml");
    writeFileSync(broken, "<ENVELOPE><BODY>");
    expect(registry.invoke("tally.preview", { path: broken })).toMatchObject({
      ok: false,
      error: { code: "xml.unclosed" },
    });
  });
});
