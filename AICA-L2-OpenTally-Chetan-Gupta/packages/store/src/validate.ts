/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Boundary validation: har input yahan se guzarta hai, isliye DB tak sirf saaf values pahunchti hain.
 */
import { StoreError } from "./errors.js";

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
const GSTIN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

/** Naam trim + whitespace collapse; blank ya 255+ characters reject. */
export function requireName(value: string, entity: string): string {
  if (typeof value !== "string") {
    throw new StoreError(`${entity}.name`, "name must be text", { field: "name" });
  }
  const name = value.trim().replace(/\s+/g, " ");
  if (name.length === 0) {
    throw new StoreError(`${entity}.name`, "name cannot be blank", { field: "name" });
  }
  if (name.length > 255) {
    throw new StoreError(`${entity}.name`, "name is longer than 255 characters", { field: "name" });
  }
  return name;
}

/** Regex + real calendar check: 2026-02-30 jaisi date reject hoti hai, silently roll nahi hoti. */
export function requireIsoDate(value: string, entity: string, field: string): string {
  if (typeof value !== "string" || !ISO_DATE.test(value)) {
    throw new StoreError(`${entity}.${field}`, `${field} must be YYYY-MM-DD`, { field });
  }
  const parsed = new Date(`${value}T00:00:00.000Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) {
    throw new StoreError(`${entity}.${field}`, `${field} must be a real calendar date`, { field });
  }
  return value;
}

export function requireInteger(
  value: number,
  entity: string,
  field: string,
  min = 0,
  max = Number.MAX_SAFE_INTEGER,
): number {
  if (!Number.isSafeInteger(value) || value < min || value > max) {
    throw new StoreError(`${entity}.${field}`, `${field} must be an integer between ${min} and ${max}`, { field });
  }
  return value;
}

export function normalizeGstin(value: string, entity: string): string {
  const gstin = value.replace(/\s+/g, "").toUpperCase();
  if (!GSTIN.test(gstin)) {
    throw new StoreError(`${entity}.gstin`, `GSTIN ${value} is not a valid 15-character GSTIN`, { field: "gstin" });
  }
  return gstin;
}
