/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Action input boundary: IPC/UI se aaya `unknown` yahan validate hota hai. Sirf shape aur type
 * check karte hain — business validation store karta hai, isliye messages do jagah repeat nahi hote.
 */
export class ActionInputError extends Error {
  readonly field: string;

  constructor(field: string, message: string) {
    super(message);
    this.name = "ActionInputError";
    this.field = field;
  }
}

export type Fields = Record<string, unknown>;

/** Input object hona chahiye; undefined/null ko khali object maante hain (no-arg actions). */
export function fields(input: unknown): Fields {
  if (input === undefined || input === null) return {};
  if (typeof input !== "object" || Array.isArray(input)) {
    throw new ActionInputError("input", "action input must be an object");
  }
  return input as Fields;
}

export function text(input: Fields, key: string): string {
  const value = input[key];
  if (typeof value !== "string" || value.trim() === "") {
    throw new ActionInputError(key, `${key} must be a non-empty string`);
  }
  return value;
}

export function optionalText(input: Fields, key: string): string | undefined {
  const value = input[key];
  if (value === undefined) return undefined;
  if (typeof value !== "string") throw new ActionInputError(key, `${key} must be a string`);
  return value;
}

export function optionalBoolean(input: Fields, key: string): boolean | undefined {
  const value = input[key];
  if (value === undefined) return undefined;
  if (typeof value !== "boolean") throw new ActionInputError(key, `${key} must be a boolean`);
  return value;
}

export function optionalInteger(input: Fields, key: string, min?: number, max?: number): number | undefined {
  const value = input[key];
  if (value === undefined) return undefined;
  if (typeof value !== "number" || !Number.isSafeInteger(value)) {
    throw new ActionInputError(key, `${key} must be a whole number`);
  }
  if (min !== undefined && value < min) throw new ActionInputError(key, `${key} must be at least ${min}`);
  if (max !== undefined && value > max) throw new ActionInputError(key, `${key} must be at most ${max}`);
  return value;
}

/** ISO date (YYYY-MM-DD) chahiye; shape aur asli calendar date dono check hote hain. */
export function isoDate(value: string, field: string): string {
  const text = value.trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) {
    throw new ActionInputError(field, `${field} must be an ISO date (YYYY-MM-DD)`);
  }
  const parsed = new Date(`${text}T00:00:00.000Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== text) {
    throw new ActionInputError(field, `${field} is not a real date`);
  }
  return text;
}

/** @opentally/core ke enums ke liye: value list me honi chahiye, warna field error. */
export function oneOf<T extends string>(input: Fields, key: string, allowed: readonly T[]): T {
  const value = input[key];
  const match = allowed.find((candidate) => candidate === value);
  if (match === undefined) {
    throw new ActionInputError(key, `${key} must be one of ${allowed.join(", ")}`);
  }
  return match;
}
