/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Store ke typed errors. UI/CLI inhi stable codes par switch karti hai, message text par kabhi nahi.
 * `issues` sirf validation rejections me bharta hai, taki form field-level errors dikha sake.
 */
import type { Issue } from "@opentally/core";

export interface StoreErrorOptions {
  field?: string;
  issues?: readonly Issue[];
}

export class StoreError extends Error {
  readonly code: string;
  readonly field: string | undefined;
  readonly issues: readonly Issue[];

  constructor(code: string, message: string, options: StoreErrorOptions = {}) {
    super(message);
    this.name = "StoreError";
    this.code = code;
    this.field = options.field;
    this.issues = options.issues ?? [];
  }
}
