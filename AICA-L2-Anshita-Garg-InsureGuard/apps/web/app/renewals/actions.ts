"use server";

import { revalidatePath } from "next/cache";

import { isStepKey, NOTE_MAX, type StepKey, type TaskRecord } from "@/lib/renewals/compute";
import { TASK_COLUMNS, toTask, type TaskRow } from "@/lib/renewals/data";
import { getSupabaseServerClient } from "@/lib/supabase/server";

export type SaveTaskInput = {
  policyId: string;
  termEnd: string;
  step: StepKey;
  /** Set to tick or untick the step; omit to leave it as it is. */
  done?: boolean;
  /** Set to change the note; "" clears it; omit to leave it as it is. */
  note?: string;
};

export type SaveTaskResult = { ok: true; task: TaskRecord } | { ok: false; error: string };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Ticks, unticks or annotates one renewal checklist step. Runs on the server
 * with the service-role client (RLS lets only the service role write), so the
 * input is checked here: the policy must exist and termEnd must be its
 * current end date.
 */
export async function saveRenewalTask(input: SaveTaskInput): Promise<SaveTaskResult> {
  const { policyId, termEnd, step, done, note } = input ?? ({} as SaveTaskInput);
  if (typeof policyId !== "string" || !UUID.test(policyId)) return { ok: false, error: "Unknown policy." };
  if (typeof termEnd !== "string" || !ISO_DATE.test(termEnd)) return { ok: false, error: "Invalid renewal date." };
  if (!isStepKey(step)) return { ok: false, error: "Unknown checklist step." };
  if (done !== undefined && typeof done !== "boolean") return { ok: false, error: "Invalid status." };
  if (note !== undefined && typeof note !== "string") return { ok: false, error: "Invalid note." };
  if (done === undefined && note === undefined) return { ok: false, error: "Nothing to save." };

  const cleanNote = note === undefined ? undefined : note.trim().slice(0, NOTE_MAX);

  try {
    const db = getSupabaseServerClient();
    const policy = await db.from("policies").select("id, period_end").eq("id", policyId).maybeSingle();
    if (policy.error) return { ok: false, error: "Could not check the policy. Try again." };
    if (!policy.data) return { ok: false, error: "This policy no longer exists." };
    if (policy.data.period_end !== termEnd) {
      return { ok: false, error: "The policy's end date has changed. Reload the page." };
    }

    const now = new Date().toISOString();
    const row: Record<string, unknown> = { policy_id: policyId, term_end: termEnd, step, updated_at: now };
    if (done !== undefined) {
      row.done = done;
      row.done_at = done ? now : null;
    }
    if (cleanNote !== undefined) row.note = cleanNote || null;

    // Upsert on (policy_id, term_end, step): only the columns sent are changed.
    const res = await db
      .from("renewal_tasks")
      .upsert(row, { onConflict: "policy_id,term_end,step" })
      .select(TASK_COLUMNS)
      .single();
    if (res.error) {
      if (res.error.code === "PGRST205" || res.error.code === "42P01") {
        return { ok: false, error: "The renewal_tasks table is missing. Run db/migrations/001_renewal_tasks.sql." };
      }
      return { ok: false, error: "Could not save. Try again." };
    }
    revalidatePath("/renewals");
    return { ok: true, task: toTask(res.data as TaskRow) };
  } catch {
    return { ok: false, error: "Could not save. Try again." };
  }
}
