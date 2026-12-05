/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** Registry result se data nikalta hai; fail par action ka naam aur typed code ke saath throw. */
import type { ActionResult } from "./actions/registry.js";

export function dataOf<T>(result: ActionResult, action: string): T {
  if (!result.ok) throw new Error(`${action} failed: ${result.error.code} ${result.error.message}`);
  return result.data as T;
}
