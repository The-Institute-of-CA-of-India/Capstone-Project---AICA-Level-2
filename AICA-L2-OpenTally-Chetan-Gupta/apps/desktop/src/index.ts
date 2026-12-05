/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * @opentally/desktop ka public surface. Abhi sirf action registry hai; Electron main window aur
 * React renderer M5 ke agle step me isi registry par lagenge (IPC channel = action name).
 */
import { createRegistry, type ActionRegistry } from "./actions/registry.js";
import { companyActions } from "./actions/registry.js";
import { masterActions } from "./actions/masters.js";
import { reconcileActions } from "./actions/reconcile.js";
import { tallyActions, reportActions } from "./actions/reports.js";
import { voucherActions } from "./actions/vouchers.js";

export interface ActionRegistryOptions {
  /** Company folders isi root ke andar rehte hain. */
  dataRoot: string;
  /** Audit log me kaun likha; default "system". */
  actor?: string;
  /** Test ke liye injectable clock. */
  now?: () => Date;
  /** Migration SQL folder; bundled app apna copied folder deta hai. */
  migrationsDir?: string;
}

/** Ek hi registry jisme har user action registered hai. */
export function createActionRegistry(options: ActionRegistryOptions): ActionRegistry {
  return createRegistry({
    dataRoot: options.dataRoot,
    ...(options.actor !== undefined ? { actor: options.actor } : {}),
    ...(options.now !== undefined ? { now: options.now } : {}),
    ...(options.migrationsDir !== undefined ? { migrationsDir: options.migrationsDir } : {}),
    actions: [
      ...companyActions(),
      ...masterActions(),
      ...voucherActions(),
      ...reportActions(),
      ...reconcileActions(),
      ...tallyActions(),
    ],
  });
}

export type { ActionError, ActionInfo, ActionRegistry, ActionResult, Session } from "./actions/registry.js";
export { ActionInputError } from "./actions/input.js";
