import type { PGlite } from "@electric-sql/pglite";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { unknownPlaceholders } from "../../src/lib/messaging/templates";
import { createDatabase, runAs } from "./harness";

const STAFF = "00000000-0000-4000-8000-000000000002";
const CLIENT = "10000000-0000-4000-8000-000000000001";

let db: PGlite;
const staff = (sql: string) => runAs(db, "authenticated", STAFF, sql);

beforeAll(async () => {
  db = await createDatabase();
  await db.exec(`
    insert into auth.users (id, email) values ('${STAFF}', 'staff@example.test');
    update public.profiles set active = true where id = '${STAFF}';
    insert into public.clients (id, firm_name) values ('${CLIENT}', 'Example Traders');
  `);
});

afterAll(() => db.close());

describe("compliance tables", () => {
  it("starts tracking a new client from the 1st of this month in India", async () => {
    const { rows } = await db.query(
      `select track_from = date_trunc('month', now() at time zone 'Asia/Kolkata')::date as ok
       from public.clients`,
    );
    expect(rows).toEqual([{ ok: true }]);
  });

  it("seeds templates whose placeholders can all be filled", async () => {
    const { rows } = await db.query<{ key: string; kind: "compliance" | "payment"; body: string }>(
      "select key, kind, body from public.templates",
    );
    expect(rows.length).toBeGreaterThan(5);
    for (const t of rows) expect(unknownPlaceholders(t.body, t.kind), t.key).toEqual([]);
  });

  it("has quarterly GST returns for QRMP clients, with their messages", async () => {
    const { rows } = await db.query(
      `select c.code, c.frequency, c.due_day, c.due_month_offset, t.body is not null as has_template
       from public.compliance_types c left join public.templates t on t.key = c.code
       where c.code in ('GSTR1_Q', 'GSTR3B_Q') order by c.code`,
    );
    expect(rows).toEqual([
      { code: "GSTR1_Q", frequency: "quarterly", due_day: 13, due_month_offset: 1, has_template: true },
      { code: "GSTR3B_Q", frequency: "quarterly", due_day: 24, due_month_offset: 1, has_template: true },
    ]);
  });

  it("holds a per-client date without overriding the type", async () => {
    await db.exec(`
      insert into public.client_compliances (client_id, compliance_id, applies, due_day, due_month)
      select '${CLIENT}', id, null, 30, 10 from public.compliance_types where code = 'ROC'`);
    const { rows } = await db.query("select applies from public.client_compliances");
    expect(rows).toEqual([{ applies: null }]);
  });

  it.each([
    `insert into public.due_overrides (compliance_id, period_start, due_date, reason)
     select id, '2026-11-01', '2026-12-31', 'x' from public.compliance_types where code = 'GSTR1'`,
    `insert into public.holidays values ('2027-01-26', 'x')`,
    `insert into public.client_types (name) values ('x')`,
    `insert into public.filings (client_id, compliance_id, period_start, rule_due_date, due_date)
     select '${CLIENT}', id, '2026-11-01', '2026-12-11', '2026-12-11'
     from public.compliance_types where code = 'GSTR1'`,
  ])("does not let staff write rules or create filings", async (sql) => {
    await expect(staff(sql)).rejects.toThrow(/row-level security/);
  });
});
