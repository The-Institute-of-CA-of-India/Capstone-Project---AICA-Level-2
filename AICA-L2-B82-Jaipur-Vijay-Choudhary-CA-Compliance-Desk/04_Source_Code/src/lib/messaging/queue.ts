import "server-only";
import type { SupabaseClient } from "@supabase/supabase-js";
import { addDays, type IsoDate } from "../dates";
import { fetchAll } from "../fetch-all";
import { activeChannel } from "./channel";
import { type Candidate, type PastReminder, planQueue } from "./plan-queue";

const BATCH = 100;
const COLUMNS = "id, client_id, clients!inner(mobile, active), compliance_types!inner(auto_remind)";

/** How many days ahead "add everything" and the daily job look. Overdue is included. */
export const LOOK_AHEAD_DAYS = 2;

/**
 * Puts filings in the reminder queue. With a signed-in client, row-level
 * security applies; the daily job passes the server client.
 */
export async function queueReminders(
  db: SupabaseClient,
  selection: { ids: string[] } | { today: IsoDate },
) {
  const automatic = "today" in selection;

  const pending = (from: number, to: number, ids?: string[]) => {
    let query = db.from("filings").select(COLUMNS).eq("status", "pending").eq("clients.active", true);
    if (ids) query = query.in("id", ids);
    if ("today" in selection) {
      query = query
        .eq("compliance_types.auto_remind", true)
        .lte("due_date", addDays(selection.today, LOOK_AHEAD_DAYS));
    }
    return query.order("due_date").order("id").range(from, to);
  };

  let candidates: Candidate[] = [];
  if ("ids" in selection) {
    for (let i = 0; i < selection.ids.length; i += BATCH) {
      const ids = selection.ids.slice(i, i + BATCH);
      candidates.push(...(await fetchAll<Candidate>((from, to) => pending(from, to, ids))));
    }
  } else {
    candidates = await fetchAll<Candidate>((from, to) => pending(from, to));
  }

  const past: PastReminder[] = [];
  for (let i = 0; i < candidates.length; i += BATCH) {
    const ids = candidates.slice(i, i + BATCH).map((c) => c.id);
    past.push(
      ...(await fetchAll<PastReminder>((from, to) =>
        db
          .from("reminders")
          .select("filing_id, status, queued_at")
          .in("filing_id", ids)
          .order("id")
          .range(from, to),
      )),
    );
  }

  const plan = planQueue(candidates, past, { automatic });
  for (let i = 0; i < plan.queue.length; i += BATCH) {
    const { error } = await db.from("reminders").insert(
      plan.queue.slice(i, i + BATCH).map((c) => ({
        client_id: c.client_id,
        filing_id: c.id,
        kind: "compliance",
        channel: activeChannel.id,
        phone: c.clients.mobile,
        // The text is written when sent, from the template and dates as they are then.
        message: "",
      })),
    );
    if (error) throw new Error(error.message);
  }

  return {
    added: plan.queue.length,
    withoutMobile: plan.withoutMobile,
    alreadyQueued: plan.alreadyQueued,
  };
}
