/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Renderer ka ek hi darwaza: registry action ko IPC par bhejta hai aur outcome ko normalize karta hai.
 * DOM se alag rakha hai taki transport failure (preload/main band) ka test bina jsdom chal sake.
 */
import type { ActionResult } from "../src/index.js";

export type Invoke = (action: string, input?: unknown) => Promise<ActionResult>;

export type Outcome<T> =
  | { ok: true; traceId: string; log: string; data: T }
  | { ok: false; traceId: string; code: string; message: string; log: string };

export async function invokeAction<T>(invoke: Invoke, action: string, input?: unknown): Promise<Outcome<T>> {
  let result: ActionResult;
  try {
    result = await invoke(action, input);
  } catch (error) {
    // IPC band/preload missing: registry tak baat hi nahi pahunchi.
    return {
      ok: false,
      traceId: "ipc",
      code: "ipc.transport",
      message: messageOf(error),
      log: `${action} → ipc failed`,
    };
  }

  if (!result.ok) {
    return {
      ok: false,
      traceId: result.traceId,
      code: result.error.code,
      message: result.error.message,
      log: `${action} → ${result.error.code} (${shortTrace(result.traceId)})`,
    };
  }
  return { ok: true, traceId: result.traceId, log: `${action} → ok (${shortTrace(result.traceId)})`, data: result.data as T };
}

export function shortTrace(traceId: string): string {
  return traceId.slice(0, 8);
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
