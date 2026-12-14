import type { PGlite } from "@electric-sql/pglite";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createDatabase, runAs } from "./harness";

// All values are invented.
const OWNER = "00000000-0000-4000-8000-000000000001";
const STAFF = "00000000-0000-4000-8000-000000000002";
const CLIENT = "10000000-0000-4000-8000-000000000001";
const ENTRY = "30000000-0000-4000-8000-000000000001";

let db: PGlite;
const owner = (sql: string) => runAs(db, "authenticated", OWNER, sql);
const staff = (sql: string) => runAs(db, "authenticated", STAFF, sql);

const save = `select public.vault_save('${ENTRY}', '${CLIENT}', 'Test portal', 'cipher', 'iv', 'tag', 1::smallint)`;
const queuePayment = `insert into public.reminders (client_id, kind, message, phone)
  values ('${CLIENT}', 'payment', '', '919000000000')`;

beforeAll(async () => {
  db = await createDatabase();
  await db.exec(`
    insert into auth.users (id, email) values ('${OWNER}', 'o@example.test'), ('${STAFF}', 's@example.test');
    update public.profiles set role = 'owner', active = true where id = '${OWNER}';
    update public.profiles set active = true where id = '${STAFF}';
    insert into public.clients (id, firm_name) values ('${CLIENT}', 'Example Traders');
  `);
});

afterAll(() => db.close());

describe("ledger", () => {
  it("shows the balance to the owner and nothing to staff", async () => {
    await owner(`insert into public.bills (client_id, kind, bill_date, amount) values
      ('${CLIENT}', 'opening', '2026-12-01', 500), ('${CLIENT}', 'fee', '2026-12-02', 1000)`);
    await owner(`insert into public.receipts (client_id, received_on, amount) values ('${CLIENT}', '2026-12-05', 400)`);
    const mine = await owner("select net_due::float as net from public.client_balances");
    expect(mine.rows).toEqual([{ net: 1100 }]);
    expect((await staff("select * from public.client_balances")).rows).toEqual([]);
    await expect(runAs(db, "anon", null, "select * from public.client_balances")).rejects.toThrow(
      /permission denied/,
    );
  });

  it("allows one fee bill per client per month", async () => {
    const fee = `insert into public.bills (client_id, kind, bill_date, period_start, amount)
      values ('${CLIENT}', 'fee', '2026-11-02', '2026-11-01', 10)`;
    await owner(fee);
    await expect(owner(fee)).rejects.toThrow(/duplicate key/);
    await owner("delete from public.bills where period_start = '2026-11-01'");
  });

  it("cancels the waiting payment reminder only once the balance is cleared", async () => {
    await owner(queuePayment);
    const pay = (amount: number) =>
      owner(`insert into public.receipts (client_id, received_on, amount) values ('${CLIENT}', '2026-12-06', ${amount})`);
    const status = async () => (await owner("select status from public.reminders")).rows;
    await pay(100);
    expect(await status()).toEqual([{ status: "queued" }]);
    await pay(1000);
    expect(await status()).toEqual([{ status: "cancelled" }]);
  });

  it("records ledger changes with who made them", async () => {
    const log = await owner(
      "select distinct actor_id, action from public.audit_log where action in ('bill.delete', 'receipt.insert')",
    );
    expect(log.rows.map((r) => (r as { action: string }).action).sort()).toEqual(["bill.delete", "receipt.insert"]);
    expect(log.rows.every((r) => (r as { actor_id: string }).actor_id === OWNER)).toBe(true);
  });
});

describe("vault functions", () => {
  it.each([
    save,
    `select * from public.vault_list('${CLIENT}')`,
    `select * from public.vault_open('${ENTRY}')`,
    `select public.vault_delete('${ENTRY}')`,
    "select public.vault_failed_attempt()",
  ])("refuses staff: %s", async (sql) => {
    await expect(staff(sql)).rejects.toThrow(/Owner only/);
  });

  it("refuses anonymous callers and the helper that is not meant to be called", async () => {
    await expect(runAs(db, "anon", null, `select * from public.vault_open('${ENTRY}')`)).rejects.toThrow(
      /permission denied/,
    );
    await expect(owner("select public.require_owner()")).rejects.toThrow(/permission denied/);
  });

  it("lists without ciphertext and logs every opening", async () => {
    await owner(save);
    const list = await owner(`select * from public.vault_list('${CLIENT}')`);
    expect(Object.keys(list.rows[0] as object)).toEqual(["id", "label", "updated_at"]);

    await owner(`select * from public.vault_open('${ENTRY}')`);
    await owner(`select * from public.vault_open('${ENTRY}')`);
    const log = await owner("select actor_id, details::text from public.audit_log where action = 'vault.reveal'");
    expect(log.rows).toHaveLength(2);
    expect(JSON.stringify(log.rows)).not.toContain("cipher");
    expect(log.rows[0]).toMatchObject({ actor_id: OWNER });
  });

  it("counts wrong passwords", async () => {
    await owner("select public.vault_failed_attempt()");
    const second = await owner("select public.vault_failed_attempt() as n");
    expect(second.rows).toEqual([{ n: 2 }]);
  });
});
