/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/** Window se poochhe gaye approvals: jawab, timeout ya window band — jo pehle ho. Default hamesha na. */
import { randomUUID } from "node:crypto";
import type { Approve, ApprovalRequest } from "./approval.js";

const APPROVAL_TIMEOUT_MS = 5 * 60_000;

export interface PendingApprovals {
  approve: Approve;
  respond(id: string, approved: boolean): void;
  rejectAll(): void;
}

export function createPendingApprovals(
  send: (prompt: ApprovalRequest & { id: string }) => boolean,
  timeoutMs: number = APPROVAL_TIMEOUT_MS,
): PendingApprovals {
  const waiting = new Map<string, (approved: boolean) => void>();
  const respond = (id: string, approved: boolean): void => waiting.get(id)?.(approved);
  return {
    approve: (request) =>
      new Promise<boolean>((resolve) => {
        const id = randomUUID();
        const timer = setTimeout(() => respond(id, false), timeoutMs);
        waiting.set(id, (approved) => {
          clearTimeout(timer);
          waiting.delete(id);
          resolve(approved);
        });
        if (!send({ ...request, id })) respond(id, false);
      }),
    respond,
    rejectAll: () => {
      for (const id of [...waiting.keys()]) respond(id, false);
    },
  };
}
