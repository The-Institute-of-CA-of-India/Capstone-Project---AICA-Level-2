/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Store seam tests: company lifecycle, schema guards, masters aur append-only audit trail.
 * Har test apna temp data root banata hai — shared state nahi, isliye parallel bhi safe hai.
 */
import { existsSync, mkdirSync, mkdtempSync, readdirSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { parseRupees, trialBalance } from "@opentally/core";
import {
  PREDEFINED_GROUP_COUNT,
  createCompany,
  listCompanies,
  openCompany,
  schemaVersion,
  StoreError,
  type CompanyHandle,
} from "../src/index.js";

const roots: string[] = [];
const handles: CompanyHandle[] = [];

function root(): string {
  const dir = mkdtempSync(join(tmpdir(), "opentally-store-"));
  roots.push(dir);
  return dir;
}

function track(handle: CompanyHandle): CompanyHandle {
  handles.push(handle);
  return handle;
}

function sample(dataRoot = root()): CompanyHandle {
  return track(
    createCompany(dataRoot, {
      name: "TallyCheck",
      fyStart: "2026-04-01",
      booksBegin: "2026-04-01",
      gstin: "07AAAAA0000A1Z5",
      stateCode: "07",
    }),
  );
}

function groupId(handle: CompanyHandle, name: string): string {
  const group = handle.groups.list().find((candidate) => candidate.name === name);
  if (!group) throw new Error(`test setup: group ${name} missing`);
  return group.id;
}

/** Typed failure ka code nikalta hai; unexpected error bhi readable string ban jata hai. */
function codeOf(run: () => unknown): string {
  try {
    run();
  } catch (error) {
    if (error instanceof StoreError) return error.code;
    if (error instanceof Error) return `${error.name}: ${error.message}`;
    return String(error);
  }
  return "no-error";
}

function insertSecondCompanyRow(handle: CompanyHandle): void {
  handle.db
    .prepare(
      `INSERT INTO company (id, name, fy_start, books_begin, gstin, state_code, currency, created_at, updated_at)
       VALUES (?, ?, ?, ?, ?, ?, 'INR', ?, ?)`,
    )
    .run("second", "Second", "2026-04-01", "2026-04-01", null, null, "2026-04-01T00:00:00.000Z", "2026-04-01T00:00:00.000Z");
}

afterEach(() => {
  for (const handle of handles.splice(0)) {
    try {
      handle.close();
    } catch {
      // Pehle se closed handle — cleanup ke liye ignore.
    }
  }
  for (const dir of roots.splice(0)) {
    rmSync(dir, { recursive: true, force: true });
  }
});

describe("company lifecycle", () => {
  it("creates a migrated company folder with the 28 predefined groups", () => {
    const dir = root();
    const handle = sample(dir);

    expect(existsSync(handle.dbPath)).toBe(true);
    expect(schemaVersion(handle.db)).toBe(4);
    expect(handle.company.name).toBe("TallyCheck");
    expect(handle.company.gstin).toBe("07AAAAA0000A1Z5");
    expect(handle.godowns.list().map((godown) => godown.name)).toEqual(["Main Location"]);

    expect(PREDEFINED_GROUP_COUNT).toBe(28);
    const groups = handle.groups.list();
    expect(groups).toHaveLength(PREDEFINED_GROUP_COUNT);
    expect(groups.filter((group) => group.isPrimary)).toHaveLength(15);
    expect(groups.filter((group) => !group.isPrimary)).toHaveLength(13);

    // Har parent apne child se pehle seed hota hai aur nature inherit karta hai.
    const byName = new Map(groups.map((group) => [group.name, group]));
    expect(byName.get("Cash-in-Hand")?.parentId).toBe(byName.get("Current Assets")?.id);
    expect(byName.get("Cash-in-Hand")?.nature).toBe("ASSETS");
    expect(byName.get("Reserves & Surplus")?.parentId).toBe(byName.get("Capital Account")?.id);
    expect(byName.get("Bank OD A/c")?.parentId).toBe(byName.get("Loans (Liability)")?.id);
    expect(byName.get("Misc. Expenses (ASSET)")?.nature).toBe("ASSETS");
    expect(byName.get("Suspense A/c")?.nature).toBe("LIABILITIES");
    expect(byName.get("Purchase Accounts")?.nature).toBe("EXPENSES");

    const ids = new Set(groups.map((group) => group.id));
    for (const group of groups) {
      if (group.parentId !== null) expect(ids.has(group.parentId)).toBe(true);
    }
  });

  it("keeps the SQLite schema structurally sound after seeding", () => {
    const handle = sample();
    const integrity = handle.db.prepare("PRAGMA integrity_check").get() as unknown as { integrity_check: string };
    expect(integrity.integrity_check).toBe("ok");
    expect(handle.db.prepare("PRAGMA foreign_key_check").all()).toHaveLength(0);
  });

  it("reopens a company with its masters and data intact", () => {
    const dir = root();
    const handle = sample(dir);
    const cash = handle.ledgers.create({
      name: "Cash",
      groupId: groupId(handle, "Cash-in-Hand"),
      opening: parseRupees("2500.00"),
      isCash: true,
    });
    handle.items.create({
      name: "Pen",
      unit: "NOS",
      hsn: "9608",
      gstRateBp: 1800,
      openingQty: 10_000,
      openingRate: parseRupees("12.50"),
    });
    const companyId = handle.company.id;
    handle.close();

    const reopened = track(openCompany(dir, companyId));
    expect(reopened.company).toEqual(handle.company);
    expect(reopened.groups.list()).toHaveLength(PREDEFINED_GROUP_COUNT);
    expect(reopened.ledgers.list()).toEqual([cash]);
    expect(reopened.ledgers.list()[0]?.opening).toBe(250000);
    expect(reopened.items.list()[0]?.name).toBe("Pen");

    // Reopen par migration dobara nahi chalti — groups duplicate nahi hote.
    expect(schemaVersion(reopened.db)).toBe(4);
    expect(listCompanies(dir).map((summary) => summary.name)).toEqual(["TallyCheck"]);
  });

  it("rejects a duplicate company name in the same data root", () => {
    const dir = root();
    sample(dir);
    expect(codeOf(() => sample(dir))).toBe("company.duplicate");
  });

  it("reports an unknown company id instead of silently opening another one", () => {
    const dir = root();
    sample(dir);
    expect(codeOf(() => openCompany(dir, "00000000-0000-4000-8000-000000000000"))).toBe("company.not-found");
  });

  it("leaves no half-made folder behind when creation fails", () => {
    const dir = root();
    expect(
      codeOf(() =>
        createCompany(
          dir,
          { name: "Broken Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" },
          {
            now: () => {
              throw new Error("clock unavailable");
            },
          },
        ),
      ),
    ).toMatch(/clock unavailable/);
    expect(readdirSync(dir)).toEqual([]);
  });

  it("ignores unrelated folders in the data root", () => {
    const dir = root();
    mkdirSync(join(dir, "notes"));
    expect(listCompanies(dir)).toEqual([]);
  });
});

describe("schema guards", () => {
  it("refuses a master row that points at a missing group", () => {
    const handle = sample();
    expect(() =>
      handle.db
        .prepare(
          "INSERT INTO ledgers (id, name, group_id, opening_paise, is_bank, is_cash, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        )
        .run("bad-id", "Orphan", "missing-group", 0, 0, 0, "2026-04-01T00:00:00.000Z"),
    ).toThrow(/FOREIGN KEY constraint failed/);
  });

  it("refuses a non-integer money value even through raw SQL", () => {
    const handle = sample();
    handle.ledgers.create({ name: "Cash", groupId: groupId(handle, "Cash-in-Hand"), opening: 0 });

    expect(() => handle.db.exec("UPDATE ledgers SET opening_paise = 10.5 WHERE name = 'Cash'")).toThrow(
      /CHECK constraint failed/,
    );
    handle.db.exec("UPDATE ledgers SET opening_paise = 1234 WHERE name = 'Cash'");
    expect(handle.ledgers.list()[0]?.opening).toBe(1234);
  });

  it("allows only one company row per database", () => {
    const handle = sample();
    expect(() => insertSecondCompanyRow(handle)).toThrow(/one company per database/);
    expect(handle.db.prepare("SELECT COUNT(*) AS count FROM company").get()).toMatchObject({ count: 1 });
  });

  it("refuses to open a database written by a newer schema", () => {
    const dir = root();
    const handle = sample(dir);
    handle.db.exec("PRAGMA user_version = 99");
    expect(codeOf(() => openCompany(dir, handle.company.id))).toBe("schema.newer");
  });
});

describe("masters", () => {
  it("rejects a duplicate ledger name regardless of case without touching data or audit", () => {
    const handle = sample();
    const cashInHand = groupId(handle, "Cash-in-Hand");
    handle.ledgers.create({ name: "Cash", groupId: cashInHand, opening: 0 });
    const auditBefore = handle.audit.list().length;

    expect(codeOf(() => handle.ledgers.create({ name: " cash ", groupId: cashInHand, opening: 0 }))).toBe(
      "ledger.duplicate",
    );
    expect(handle.ledgers.list().map((ledger) => ledger.name)).toEqual(["Cash"]);
    expect(handle.audit.list()).toHaveLength(auditBefore);
  });

  it("inherits a subgroup's nature from its parent and refuses an unknown parent", () => {
    const handle = sample();
    const purchaseAccounts = groupId(handle, "Purchase Accounts");
    const freight = handle.groups.create({ name: "Freight Inward", parentId: purchaseAccounts });
    expect(freight.nature).toBe("EXPENSES");
    expect(freight.isPrimary).toBe(false);
    expect(freight.parentId).toBe(purchaseAccounts);

    expect(codeOf(() => handle.groups.create({ name: "Orphan", parentId: "does-not-exist" }))).toBe("group.parent");
    expect(codeOf(() => handle.groups.create({ name: "Custom Primary" }))).toBe("group.nature");
  });

  it("validates dates, GSTIN, units and integer quantities at the boundary", () => {
    expect(
      codeOf(() => createCompany(root(), { name: "Bad Date", fyStart: "2026-02-30", booksBegin: "2026-04-01" })),
    ).toBe("company.fyStart");
    expect(
      codeOf(() => createCompany(root(), { name: "Bad GSTIN", fyStart: "2026-04-01", booksBegin: "2026-04-01", gstin: "123" })),
    ).toBe("company.gstin");

    const handle = sample();
    expect(codeOf(() => handle.items.create({ name: "Bad Unit", unit: "KGX" as never }))).toBe("item.unit");
    expect(codeOf(() => handle.items.create({ name: "Bad Rate", unit: "KG", openingRate: -1 }))).toBe("item.openingRate");
    expect(codeOf(() => handle.items.create({ name: "Bad Qty", unit: "KG", openingQty: 1500.5 }))).toBe("item.openingQty");
    expect(codeOf(() => handle.ledgers.create({ name: "No Group", groupId: "missing", opening: 0 }))).toBe("ledger.group");
  });

  it("feeds the core reports from stored masters", () => {
    const handle = sample();
    handle.ledgers.create({ name: "Cash", groupId: groupId(handle, "Cash-in-Hand"), opening: parseRupees("100.00") });
    handle.ledgers.create({ name: "Capital", groupId: groupId(handle, "Capital Account"), opening: parseRupees("-100.00") });

    const state = handle.readState();
    expect(state.vouchers).toEqual([]);
    const tb = trialBalance(state, { from: handle.company.booksBegin, to: "2027-03-31" });
    expect(tb.difference).toBe(0);
    expect(tb.rows.find((row) => row.name === "Cash")?.opening).toBe(10000);
    expect(tb.rows.find((row) => row.name === "Capital")?.opening).toBe(-10000);
    expect(tb.rows.reduce((total, row) => total + row.opening, 0)).toBe(0);
  });
});

describe("audit trail", () => {
  it("writes one row per created entity and refuses UPDATE or DELETE", () => {
    const handle = sample();
    // 1 company + 28 groups + 1 godown
    expect(handle.audit.list()).toHaveLength(30);

    handle.ledgers.create({ name: "Cash", groupId: groupId(handle, "Cash-in-Hand"), opening: 0 });
    const rows = handle.audit.list();
    expect(rows).toHaveLength(31);
    expect(rows.filter((row) => row.entityType === "company")).toHaveLength(1);
    expect(rows.filter((row) => row.entityType === "group")).toHaveLength(28);
    expect(rows.filter((row) => row.entityType === "ledger")).toHaveLength(1);
    expect(rows.every((row) => row.traceId.length > 0)).toBe(true);

    const ledgerRow = rows.find((row) => row.entityType === "ledger");
    expect(ledgerRow?.before).toBeNull();
    expect(ledgerRow?.after).toMatchObject({ name: "Cash", opening: 0, isBank: false, isCash: false });

    expect(handle.audit.list(5)).toHaveLength(5);
    expect(() => handle.db.exec("UPDATE audit_log SET actor = 'mallory'")).toThrow(/append-only/);
    expect(() => handle.db.exec("DELETE FROM audit_log")).toThrow(/append-only/);
    expect(handle.audit.list()).toHaveLength(31);
    expect(handle.audit.list().every((row) => row.actor === "system")).toBe(true);
  });

  it("records the caller's actor and an injected clock", () => {
    const handle = track(
      createCompany(root(), { name: "Dated Co", fyStart: "2026-04-01", booksBegin: "2026-04-01" }, {
        actor: "accountant@example.test",
        now: () => new Date("2026-04-05T10:30:00.000Z"),
      }),
    );
    const first = handle.audit.list()[0];
    expect(first?.actor).toBe("accountant@example.test");
    expect(first?.at).toBe("2026-04-05T10:30:00.000Z");
  });
});
