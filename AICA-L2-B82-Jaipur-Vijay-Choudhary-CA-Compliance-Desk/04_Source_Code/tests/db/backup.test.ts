import { describe, expect, it } from "vitest";
import { BACKUP_TABLES, type Backup, restoreSql } from "@/lib/backup";
import { createDatabase } from "./harness";

type Db = Awaited<ReturnType<typeof createDatabase>>;

async function dump(db: Db): Promise<Backup> {
  const backup: Backup = {};
  for (const [table, order] of Object.entries(BACKUP_TABLES)) {
    const result = await db.query<{ row: unknown }>(
      `select row_to_json(t) as row from public.${table} t order by ${order.join(", ")}`,
    );
    backup[table as keyof typeof BACKUP_TABLES] = result.rows.map((r) => r.row);
  }
  return backup;
}

describe("backup and restore", () => {
  it("covers every table", async () => {
    const db = await createDatabase();
    const { rows } = await db.query<{ tablename: string }>(
      "select tablename from pg_tables where schemaname = 'public'",
    );
    expect(Object.keys(BACKUP_TABLES).sort()).toEqual(rows.map((r) => r.tablename).sort());
  });

  it("restores the same rows over a different database, without re-logging", async () => {
    const source = await createDatabase();
    const client = "11111111-1111-4111-8111-111111111111";
    await source.exec(`
      insert into public.clients (id, firm_name) values ('${client}', 'Invented ''Quote'' \\ Traders नमस्ते');
      insert into public.bills (client_id, kind, bill_date, amount) values ('${client}', 'other', '2026-12-01', 10.50);
      insert into public.holidays values ('2027-01-26', 'Holiday');
    `);
    const saved = await dump(source);
    expect(saved.audit_log).toHaveLength(1);

    const target = await createDatabase();
    await target.exec(restoreSql(saved));
    expect(await dump(target)).toEqual(saved);

    // The audit counter carries on past the restored entries.
    await target.exec(
      `insert into public.bills (client_id, kind, bill_date, amount) values ('${client}', 'other', '2026-12-02', 1)`,
    );
    expect((await dump(target)).audit_log).toHaveLength(2);
  });
});
