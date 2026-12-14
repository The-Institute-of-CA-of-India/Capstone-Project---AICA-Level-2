/** Table list and restore SQL for the data backup. */

/** In an order that satisfies foreign keys, with the columns that sort each one. */
export const BACKUP_TABLES = {
  profiles: ["id"],
  client_types: ["id"],
  compliance_types: ["id"],
  compliance_due_exceptions: ["compliance_id", "period_month"],
  type_compliances: ["type_id", "compliance_id"],
  clients: ["id"],
  client_compliances: ["client_id", "compliance_id"],
  client_notes: ["id"],
  filings: ["id"],
  due_overrides: ["compliance_id", "period_start"],
  holidays: ["holiday_date"],
  templates: ["id"],
  reminders: ["id"],
  client_billing: ["client_id"],
  bills: ["id"],
  receipts: ["id"],
  vault_entries: ["id"],
  audit_log: ["id"],
  job_runs: ["run_date"],
} as const;

export type Backup = Partial<Record<keyof typeof BACKUP_TABLES, unknown[]>>;

/**
 * SQL that puts the tables back exactly as saved, replacing what is there. It
 * runs with triggers off, so nothing is re-logged or rewritten, and in one
 * transaction, so a failure leaves the database untouched.
 */
export function restoreSql(backup: Backup): string {
  const names = (Object.keys(BACKUP_TABLES) as (keyof typeof BACKUP_TABLES)[]).filter((t) => backup[t]);
  const literal = (rows: unknown[]) => `'${JSON.stringify(rows).replaceAll("'", "''")}'`;
  return [
    "begin;",
    "set local standard_conforming_strings = on;",
    "set local session_replication_role = replica;",
    ...[...names].reverse().map((t) => `delete from public.${t};`),
    ...names.map(
      (t) =>
        `insert into public.${t} overriding system value select * from jsonb_populate_recordset(null::public.${t}, ${literal(backup[t]!)}::jsonb);`,
    ),
    ...(backup.audit_log?.length
      ? ["select setval(pg_get_serial_sequence('public.audit_log', 'id'), (select max(id) from public.audit_log));"]
      : []),
    "commit;",
    "",
  ].join("\n");
}
