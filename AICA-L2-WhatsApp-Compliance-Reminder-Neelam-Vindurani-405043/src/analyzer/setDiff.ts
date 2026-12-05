import { normalizeMemberKey } from "../shared/members";
import type { DispatchQueueItem, RecipientMember, RecipientSet, SetDiffResult } from "../shared/types";

export { groupChanges, normalizeMemberKey } from "../shared/members";

/**
 * @fileoverview Recipient Set Diff engine: saved Set aur WhatsApp Group/Broadcast ke
 * current members ko compare karke SAME / DIFFERENT (missing / extra) nikalta hai.
 */

/**
 * User ki choice hi mode hai. Group chuna ho aur chat na mile toh bhi members ko alag-alag
 * nahi bhejte; send time par header check rok deta hai.
 */
export function dispatchModeFor(set: Pick<RecipientSet, "preferBroadcastIfPresent">): DispatchQueueItem["dispatchMode"] {
  return set.preferBroadcastIfPresent ? "BROADCAST_CHAT" : "INDIVIDUAL_SET";
}

export function computeSetDiff(
  savedMembers: RecipientMember[],
  observedMembers: RecipientMember[] | null
): SetDiffResult {
  if (observedMembers === null) {
    return {
      status: "UNVERIFIED",
      expectedCount: savedMembers.length,
      observedCount: 0,
      missing: [],
      extra: [],
    };
  }

  const savedMap = new Map<string, RecipientMember>();
  for (const m of savedMembers) {
    savedMap.set(normalizeMemberKey(m), m);
  }

  const observedMap = new Map<string, RecipientMember>();
  for (const m of observedMembers) {
    observedMap.set(normalizeMemberKey(m), m);
  }

  const missing: RecipientMember[] = [];
  for (const [k, m] of savedMap) {
    if (!observedMap.has(k)) {
      missing.push(m);
    }
  }

  const extra: RecipientMember[] = [];
  for (const [k, m] of observedMap) {
    if (!savedMap.has(k)) {
      extra.push(m);
    }
  }

  return {
    status: missing.length === 0 && extra.length === 0 ? "SAME" : "DIFFERENT",
    expectedCount: savedMap.size,
    observedCount: observedMap.size,
    missing,
    extra,
  };
}
