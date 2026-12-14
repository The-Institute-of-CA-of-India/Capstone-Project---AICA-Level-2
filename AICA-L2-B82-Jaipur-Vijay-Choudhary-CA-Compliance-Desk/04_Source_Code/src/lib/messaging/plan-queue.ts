export type Candidate = {
  id: string;
  client_id: string;
  clients: { mobile: string | null };
};

export type PastReminder = { filing_id: string | null; status: string; queued_at: string };

/** The same filing is queued automatically at most once in this many days. */
export const REPEAT_AFTER_DAYS = 3;

/**
 * Chooses which filings to put in the queue.
 *
 * Never a second queued reminder for a filing. When `automatic`, also skip any
 * filing queued in the last few days, whether it was then sent or removed.
 */
export function planQueue(
  candidates: readonly Candidate[],
  past: readonly PastReminder[],
  { automatic, now = new Date() }: { automatic: boolean; now?: Date },
) {
  const since = now.getTime() - REPEAT_AFTER_DAYS * 86_400_000;
  const blocked = new Set(
    past
      .filter((r) => r.status === "queued" || (automatic && Date.parse(r.queued_at) > since))
      .map((r) => r.filing_id),
  );
  const open = candidates.filter((c) => !blocked.has(c.id));
  return {
    queue: open.filter((c) => c.clients.mobile),
    withoutMobile: open.filter((c) => !c.clients.mobile).length,
    alreadyQueued: candidates.length - open.length,
  };
}
