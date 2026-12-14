import type { PGlite } from "@electric-sql/pglite";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createDatabase, runAs } from "./harness";

// All names and numbers below are invented.
const OWNER = "00000000-0000-4000-8000-000000000001";
const STAFF = "00000000-0000-4000-8000-000000000002";
const REMOVED = "00000000-0000-4000-8000-000000000003";
const SIGNUP = "00000000-0000-4000-8000-000000000004";
const CLIENT = "10000000-0000-4000-8000-000000000001";
const FILING = "20000000-0000-4000-8000-000000000001";
const PHONE = "919000000000";

let db: PGlite;

const owner = (sql: string, p?: unknown[]) => runAs(db, "authenticated", OWNER, sql, p);
const staff = (sql: string, p?: unknown[]) => runAs(db, "authenticated", STAFF, sql, p);
const count = async (userId: string, table: string) =>
  (await runAs(db, "authenticated", userId, `select * from public.${table}`)).rows.length;

beforeAll(async () => {
  db = await createDatabase();
  for (const [id, email] of [
    [OWNER, "owner@example.test"],
    [STAFF, "staff@example.test"],
    [REMOVED, "removed@example.test"],
    [SIGNUP, "signup@example.test"],
  ]) {
    await db.query(
      `insert into auth.users (id, email, raw_user_meta_data) values ($1, $2, '{"role":"owner"}')`,
      [id, email],
    );
  }
  await db.exec(`
    update public.profiles set role = 'owner', active = true where id = '${OWNER}';
    update public.profiles set active = true where id = '${STAFF}';
    insert into public.clients (id, firm_name, mobile) values ('${CLIENT}', 'Example Traders', '${PHONE}');
    insert into public.filings (id, client_id, compliance_id, period_start, rule_due_date, due_date)
      select '${FILING}', '${CLIENT}', id, '2026-11-01', '2026-12-11', '2026-12-11'
      from public.compliance_types where code = 'GSTR1';
    insert into public.job_runs (run_date, status) values ('2026-12-10', 'ok');
    insert into public.client_billing (client_id, monthly_fee) values ('${CLIENT}', 1000);
    insert into public.bills (client_id, bill_date, amount) values ('${CLIENT}', '2026-12-02', 1000);
    insert into public.receipts (client_id, received_on, amount) values ('${CLIENT}', '2026-12-05', 400);
    insert into public.vault_entries (client_id, label, ciphertext, iv, auth_tag)
      values ('${CLIENT}', 'Example portal', 'x', 'y', 'z');
    insert into public.templates (key, kind, name, body) values
      ('t_compliance', 'compliance', 'Filing', 'Hello {name}'),
      ('t_payment', 'payment', 'Payment', 'Due {amount}');
    insert into public.reminders (client_id, kind, message, phone)
      values ('${CLIENT}', 'payment', 'Pay', '${PHONE}');
  `);
});

afterAll(() => db.close());

describe("new accounts", () => {
  it("start inactive staff, whatever their sign-up metadata claims", async () => {
    const { rows } = await db.query("select role, active from public.profiles where id = $1", [SIGNUP]);
    expect(rows[0]).toEqual({ role: "staff", active: false });
  });

  it.each([SIGNUP, REMOVED])("see no data while inactive (%s)", async (id) => {
    for (const table of ["clients", "filings", "compliance_types", "bills", "templates", "reminders"]) {
      expect(await count(id, table), table).toBe(0);
    }
  });

  it("give anonymous visitors nothing", async () => {
    for (const table of ["profiles", "clients", "filings", "bills", "vault_entries", "audit_log"]) {
      await expect(runAs(db, "anon", null, `select * from public.${table}`)).rejects.toThrow(
        /permission denied/,
      );
    }
    await expect(runAs(db, "anon", null, "select public.app_role()")).rejects.toThrow(/permission denied/);
  });
});

describe("staff", () => {
  it.each(["client_billing", "bills", "receipts", "audit_log", "job_runs"])("cannot read %s", async (t) => {
    expect(await count(STAFF, t)).toBe(0);
  });

  it("cannot write money tables", async () => {
    await expect(
      staff(`insert into public.receipts (client_id, received_on, amount) values ('${CLIENT}', '2026-12-10', 5)`),
    ).rejects.toThrow(/row-level security/);
    const changed = await staff("update public.bills set amount = 1 returning id");
    expect(changed.rows).toHaveLength(0);
    const removed = await staff("delete from public.receipts returning id");
    expect(removed.rows).toHaveLength(0);
  });

  it("cannot touch the vault at all", async () => {
    await expect(staff("select * from public.vault_entries")).rejects.toThrow(/permission denied/);
    await expect(staff("delete from public.vault_entries")).rejects.toThrow(/permission denied/);
  });

  it("sees only compliance templates and reminders", async () => {
    expect((await staff("select distinct kind from public.templates")).rows).toEqual([{ kind: "compliance" }]);
    expect(await count(STAFF, "reminders")).toBe(0);
    await expect(
      staff(`insert into public.reminders (client_id, kind, message, phone)
             values ('${CLIENT}', 'payment', 'x', '${PHONE}')`),
    ).rejects.toThrow(/row-level security/);
  });

  it("cannot manage users or promote itself", async () => {
    expect(await count(STAFF, "profiles")).toBe(1);
    const result = await staff("update public.profiles set role = 'owner' returning id");
    expect(result.rows).toHaveLength(0);
  });

  it("cannot change rules or delete clients", async () => {
    const rules = await staff("update public.compliance_types set due_day = 1 returning id");
    expect(rules.rows).toHaveLength(0);
    const deleted = await staff("delete from public.clients returning id");
    expect(deleted.rows).toHaveLength(0);
  });

  it("cannot move a due date", async () => {
    await expect(staff("update public.filings set due_date = '2027-01-01'")).rejects.toThrow(
      /Only the owner/,
    );
  });

  it("can queue a reminder; marking filed cancels it and records who did it", async () => {
    await staff(`insert into public.reminders (client_id, filing_id, kind, message, phone)
                 values ('${CLIENT}', '${FILING}', 'compliance', 'Reminder', '${PHONE}')`);

    // A forged filed_by is replaced by the signed-in user.
    await staff(`update public.filings set status = 'filed', ack_no = 'ARN-TEST', filed_by = '${OWNER}'
                 where id = '${FILING}'`);

    const filing = await db.query("select filed_by, filed_on from public.filings where id = $1", [FILING]);
    expect(filing.rows[0]).toMatchObject({ filed_by: STAFF });
    expect((filing.rows[0] as { filed_on: Date }).filed_on).not.toBeNull();

    expect((await staff("select status from public.reminders")).rows).toEqual([{ status: "cancelled" }]);
    await expect(
      staff(`insert into public.reminders (client_id, filing_id, kind, message, phone)
             values ('${CLIENT}', '${FILING}', 'compliance', 'Again', '${PHONE}')`),
    ).rejects.toThrow(/no longer pending/);

    const log = await owner("select actor_id from public.audit_log where action = 'filing.filed'");
    expect(log.rows).toEqual([{ actor_id: STAFF }]);
  });

  it("cannot rewrite a sent reminder", async () => {
    await staff("update public.filings set status = 'pending'");
    await staff(`insert into public.reminders (client_id, filing_id, kind, message, phone)
                 values ('${CLIENT}', '${FILING}', 'compliance', 'Send me', '${PHONE}')`);
    await staff("update public.reminders set status = 'sent' where status = 'queued'");
    const sent = await staff("select sent_by from public.reminders where status = 'sent'");
    expect(sent.rows).toEqual([{ sent_by: STAFF }]);
    await expect(
      staff("update public.reminders set message = 'edited' where status = 'sent'"),
    ).rejects.toThrow(/cannot be changed/);
  });
});

describe("owner", () => {
  it("reads money, users and the audit log", async () => {
    for (const table of ["client_billing", "bills", "receipts", "audit_log"]) {
      expect(await count(OWNER, table), table).toBeGreaterThan(0);
    }
    expect(await count(OWNER, "profiles")).toBe(4);
  });

  it("reads the vault only through server code", async () => {
    await expect(owner("select * from public.vault_entries")).rejects.toThrow(/permission denied/);
    const server = await runAs(db, "service_role", null, "select label from public.vault_entries");
    expect(server.rows).toHaveLength(1);
  });

  it("cannot edit the audit log, nor can the server", async () => {
    await expect(owner("delete from public.audit_log")).rejects.toThrow(/permission denied/);
    await expect(runAs(db, "service_role", null, "delete from public.audit_log")).rejects.toThrow(
      /append-only/,
    );
  });

  it("keeps history: a user who has acted can only be deactivated", async () => {
    await expect(db.query("delete from auth.users where id = $1", [STAFF])).rejects.toThrow(/foreign key/);
  });

  it("cannot remove the last owner", async () => {
    await expect(owner(`update public.profiles set active = false where id = '${OWNER}'`)).rejects.toThrow(
      /At least one active owner/,
    );
  });
});
