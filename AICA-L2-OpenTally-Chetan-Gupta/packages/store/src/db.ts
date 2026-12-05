/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * SQLite connection ek hi jagah se khulta hai: foreign keys hamesha on, writer par WAL,
 * aur busy timeout taki parallel read par crash na ho.
 */
import { DatabaseSync } from "node:sqlite";

export interface OpenDatabaseOptions {
  readOnly?: boolean;
}

export function openDatabase(filePath: string, options: OpenDatabaseOptions = {}): DatabaseSync {
  const db = new DatabaseSync(filePath, {
    readOnly: options.readOnly ?? false,
    enableForeignKeyConstraints: true,
  });
  if (!options.readOnly) {
    db.exec("PRAGMA journal_mode = WAL;");
  }
  db.exec("PRAGMA foreign_keys = ON;");
  db.exec("PRAGMA busy_timeout = 5000;");
  return db;
}

/** Synchronous transaction: BEGIN IMMEDIATE se write lock pehle hi le lete hain. */
export function transaction<T>(db: DatabaseSync, work: () => T): T {
  db.exec("BEGIN IMMEDIATE");
  let result: T;
  try {
    result = work();
  } catch (error) {
    try {
      db.exec("ROLLBACK");
    } catch {
      // Rollback fail ho to original error hi surface karni hai, usse chhupana galat hoga.
    }
    throw error;
  }
  try {
    db.exec("COMMIT");
  } catch (error) {
    try {
      db.exec("ROLLBACK");
    } catch {
      // Commit fail par bhi original error surface karo, rollback error use dhak na sake.
    }
    throw error;
  }
  return result;
}
