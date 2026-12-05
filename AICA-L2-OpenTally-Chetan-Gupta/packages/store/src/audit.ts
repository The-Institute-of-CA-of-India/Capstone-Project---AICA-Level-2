/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Audit trail: sirf append. Ek row = ek asli change, uske saath actor, time aur trace id.
 * before/after JSON me snapshot rehta hai, isliye purana state bhi reconstruct ho sakta hai.
 */
import { randomUUID } from "node:crypto";
import type { DatabaseSync } from "node:sqlite";
import { StoreError } from "./errors.js";

/** Har mutation ko yahi moment milta hai — actor, real time aur ek trace. */
export interface AuditMoment {
  at: string;
  actor: string;
  traceId: string;
}

export interface AuditInput extends AuditMoment {
  action: string;
  entityType: string;
  entityId: string;
  before?: unknown;
  after?: unknown;
}

export interface AuditEntry {
  id: string;
  at: string;
  actor: string;
  action: string;
  entityType: string;
  entityId: string;
  before: unknown;
  after: unknown;
  traceId: string;
}

interface AuditRow {
  id: string;
  at: string;
  actor: string;
  action: string;
  entity_type: string;
  entity_id: string;
  before_json: string | null;
  after_json: string | null;
  trace_id: string;
}

export function appendAudit(db: DatabaseSync, input: AuditInput): AuditEntry {
  const id = randomUUID();
  db.prepare(
    `INSERT INTO audit_log (id, at, actor, action, entity_type, entity_id, before_json, after_json, trace_id)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
  ).run(
    id,
    input.at,
    input.actor,
    input.action,
    input.entityType,
    input.entityId,
    input.before === undefined ? null : JSON.stringify(input.before),
    input.after === undefined ? null : JSON.stringify(input.after),
    input.traceId,
  );

  return {
    id,
    at: input.at,
    actor: input.actor,
    action: input.action,
    entityType: input.entityType,
    entityId: input.entityId,
    before: input.before ?? null,
    after: input.after ?? null,
    traceId: input.traceId,
  };
}

export function listAudit(db: DatabaseSync, limit = 500): AuditEntry[] {
  if (!Number.isSafeInteger(limit) || limit <= 0 || limit > 10_000) {
    throw new StoreError("audit.limit", "limit must be an integer between 1 and 10000", { field: "limit" });
  }
  const rows = db
    .prepare(
      `SELECT id, at, actor, action, entity_type, entity_id, before_json, after_json, trace_id
       FROM audit_log ORDER BY at ASC, rowid ASC LIMIT ?`,
    )
    .all(limit) as unknown as AuditRow[];

  return rows.map((row) => ({
    id: row.id,
    at: row.at,
    actor: row.actor,
    action: row.action,
    entityType: row.entity_type,
    entityId: row.entity_id,
    before: parseJson(row.before_json, "before_json"),
    after: parseJson(row.after_json, "after_json"),
    traceId: row.trace_id,
  }));
}

function parseJson(value: string | null, column: string): unknown {
  if (value === null) return null;
  try {
    return JSON.parse(value) as unknown;
  } catch {
    throw new StoreError("schema.corrupt", `audit_log.${column} is not valid JSON`);
  }
}
