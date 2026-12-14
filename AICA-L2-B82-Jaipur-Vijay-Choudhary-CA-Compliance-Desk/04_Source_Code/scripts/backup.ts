/**
 * npm run backup                          saves every table to backups/<time>/
 * npm run backup -- --restore <folder>    writes restore.sql in that folder
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { BACKUP_TABLES, type Backup, restoreSql } from "../src/lib/backup";
import { fetchAll } from "../src/lib/fetch-all";
import { database } from "./lib/sheets";

const [flag, folder] = process.argv.slice(2);

if (flag === "--restore") {
  if (!folder) throw new Error("Usage: npm run backup -- --restore backups/<folder>");
  const backup = JSON.parse(readFileSync(join(folder, "data.json"), "utf8")) as Backup;
  const out = join(folder, "restore.sql");
  writeFileSync(out, restoreSql(backup), "utf8");
  console.log(`Written: ${out}\nIt REPLACES all app data. Run it in the Supabase SQL editor only to recover.`);
} else {
  const db = database();
  const backup: Backup = {};
  for (const [table, order] of Object.entries(BACKUP_TABLES)) {
    const rows = await fetchAll<unknown>((from, to) => {
      let query = db.from(table).select("*");
      for (const column of order) query = query.order(column);
      return query.range(from, to);
    });
    backup[table as keyof typeof BACKUP_TABLES] = rows;
    console.log(`  ${table}: ${rows.length}`);
  }
  const stamp = new Date().toLocaleString("sv-SE", { timeZone: "Asia/Kolkata" }).replace(" ", "_").replaceAll(":", "-");
  const out = join("backups", stamp);
  mkdirSync(out, { recursive: true });
  writeFileSync(join(out, "data.json"), JSON.stringify(backup), "utf8");
  console.log(`\nSaved to ${out}. It contains client data: keep it private, and keep VAULT_KEY separately.`);
}
