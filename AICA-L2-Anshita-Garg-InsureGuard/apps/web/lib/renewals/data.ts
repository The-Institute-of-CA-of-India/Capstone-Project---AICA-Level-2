import "server-only";

import { fetchPolicyList } from "@/lib/policies/data";
import { getSupabaseServerClient } from "@/lib/supabase/server";

import type { TaskRecord } from "./compute";

/** PostgREST / Postgres codes for "table does not exist (yet)". */
const MISSING_TABLE = new Set(["PGRST205", "42P01"]);

export type TaskRow = {
  policy_id: string;
  term_end: string;
  step: string;
  done: boolean;
  done_at: string | null;
  note: string | null;
  updated_at: string | null;
};

export const TASK_COLUMNS = "policy_id, term_end, step, done, done_at, note, updated_at";

export function toTask(t: TaskRow): TaskRecord {
  return {
    policyId: t.policy_id,
    termEnd: t.term_end,
    step: t.step,
    done: t.done,
    doneAt: t.done_at,
    note: t.note,
    updatedAt: t.updated_at,
  };
}

/**
 * Policies, layers and premiums (as for /policies) plus every renewal task.
 * If renewal_tasks has not been created yet, the page still works and shows
 * how to add it: `tasksTableMissing` is true and the checklist is read-only.
 */
export async function fetchRenewalData() {
  const db = getSupabaseServerClient();
  const [list, tasks] = await Promise.all([fetchPolicyList(), db.from("renewal_tasks").select(TASK_COLUMNS)]);

  if (tasks.error && !MISSING_TABLE.has(tasks.error.code)) {
    throw new Error(`Could not load renewal_tasks from Supabase: ${tasks.error.message}`);
  }
  return {
    ...list,
    tasks: tasks.error ? [] : (tasks.data as TaskRow[]).map(toTask),
    tasksTableMissing: Boolean(tasks.error),
  };
}
