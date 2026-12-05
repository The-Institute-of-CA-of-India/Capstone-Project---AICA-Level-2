/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Migrations: packages/store/migrations/NNNN_name.sql files, order me, ek transaction me.
 * `PRAGMA user_version` hi schema marker hai — koi alag meta table nahi.
 */
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import type { DatabaseSync } from "node:sqlite";
import { StoreError } from "./errors.js";

// Lazy rakha hai: bundle (CJS) me import.meta.url na ho to module load hi fail ho jata tha.
// Alag exported helper isliye ki bundle ke bina-meta case ka test seedha chal sake.
export function migrationsDirFrom(metaUrl: string | undefined): string {
  if (typeof metaUrl !== "string") {
    throw new StoreError("schema.migrations", "migrations folder is not given and import.meta.url is unavailable");
  }
  return fileURLToPath(new URL("../migrations/", metaUrl));
}

function defaultDir(): string {
  return migrationsDirFrom((import.meta as { url?: string }).url);
}
const MIGRATION_FILE = /^(\d{4})_[a-z0-9_]+\.sql$/;

export interface Migration {
  version: number;
  file: string;
  sql: string;
}

export function loadMigrations(dir: string = defaultDir()): Migration[] {
  let names: string[];
  try {
    names = readdirSync(dir).filter((name) => MIGRATION_FILE.test(name)).sort();
  } catch (error) {
    throw new StoreError("schema.migrations", `cannot read migrations from ${dir}: ${messageOf(error)}`);
  }

  const migrations = names.map((file) => {
    const match = MIGRATION_FILE.exec(file);
    // Filter ne match guarantee kiya hai, phir bhi noUnchecked ke liye guard.
    if (!match?.[1]) throw new StoreError("schema.migrations", `migration file ${file} has no version`);
    const path = join(dir, file);
    let sql: string;
    try {
      sql = readFileSync(path, "utf8");
    } catch (error) {
      throw new StoreError("schema.migrations", `cannot read ${path}: ${messageOf(error)}`);
    }
    return { version: Number(match[1]), file, sql };
  });

  migrations.forEach((migration, index) => {
    if (migration.version !== index + 1) {
      throw new StoreError(
        "schema.migrations",
        `migrations must be numbered 0001.. in sequence; found ${migration.file} at position ${index + 1}`,
      );
    }
  });
  return migrations;
}

export function schemaVersion(db: DatabaseSync): number {
  const row = db.prepare("PRAGMA user_version").get() as unknown as { user_version: number } | undefined;
  return row?.user_version ?? 0;
}

/** Pending migrations apply karta hai; already-applied versions skip. Returns final version. */
export function migrate(db: DatabaseSync, dir: string = defaultDir()): number {
  const migrations = loadMigrations(dir);
  const latest = migrations.length === 0 ? 0 : migrations[migrations.length - 1]!.version;
  let applied = schemaVersion(db);

  // Purani build naye schema ko chhoo hi nahi sakti; warna pending migration silently skip hoti.
  if (applied > latest) {
    throw new StoreError(
      "schema.newer",
      `database schema v${applied} is newer than this build (v${latest}); update OpenTally to open this company`,
    );
  }

  for (const migration of migrations) {
    if (migration.version <= applied) continue;
    db.exec("BEGIN IMMEDIATE");
    try {
      db.exec(migration.sql);
      db.exec(`PRAGMA user_version = ${migration.version}`);
      db.exec("COMMIT");
      applied = migration.version;
    } catch (error) {
      try {
        db.exec("ROLLBACK");
      } catch {
        // Rollback failure original migration error ko replace nahi karna chahiye.
      }
      throw new StoreError("schema.migration", `migration ${migration.file} failed: ${messageOf(error)}`);
    }
  }
  return schemaVersion(db);
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
