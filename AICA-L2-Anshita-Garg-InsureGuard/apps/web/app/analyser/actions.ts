"use server";

import { getSupabaseServerClient, isSupabaseConfigured } from "@/lib/supabase/server";

export type ReviewInput = {
  /** policy_analyses ids from this run (one analysis, or two for a comparison). */
  analysisIds: string[];
  verified: boolean;
  reviewer: string;
};

export type ReviewRow = { id: string; verified: boolean; verified_by: string | null; verified_at: string | null };
export type ReviewResult = { ok: true; rows: ReviewRow[] } | { ok: false; error: string };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * Marks AI analyses as checked (or not) by a named reviewer. Runs on the
 * server with the service-role client, because RLS lets only the service
 * role write.
 */
export async function setAnalysisReview(input: ReviewInput): Promise<ReviewResult> {
  const ids = Array.isArray(input?.analysisIds) ? Array.from(new Set(input.analysisIds)) : [];
  if (ids.length === 0 || ids.length > 2 || !ids.every((id) => typeof id === "string" && UUID.test(id))) {
    return { ok: false, error: "Unknown analysis." };
  }
  if (typeof input.verified !== "boolean") return { ok: false, error: "Invalid request." };
  const reviewer = typeof input.reviewer === "string" ? input.reviewer.replace(/\s+/g, " ").trim() : "";
  if (input.verified && (reviewer.length < 2 || reviewer.length > 100)) {
    return { ok: false, error: "Enter the reviewer's name (2 to 100 characters)." };
  }
  if (!isSupabaseConfigured()) return { ok: false, error: "Supabase is not configured on the server." };

  const patch = input.verified
    ? { verified: true, verified_by: reviewer, verified_at: new Date().toISOString() }
    : { verified: false, verified_by: null, verified_at: null };

  try {
    const db = getSupabaseServerClient();
    const res = await db.from("policy_analyses").update(patch).in("id", ids).select("id, verified, verified_by, verified_at");
    if (res.error) {
      if (res.error.code === "PGRST204" || res.error.code === "42703") {
        return { ok: false, error: "The reviewer columns are missing. Run db/migrations/002_analysis_reviewer.sql in Supabase." };
      }
      return { ok: false, error: "Could not save the review. Try again." };
    }
    if ((res.data ?? []).length !== ids.length) return { ok: false, error: "This analysis no longer exists." };
    return { ok: true, rows: res.data as ReviewRow[] };
  } catch {
    return { ok: false, error: "Could not save the review. Try again." };
  }
}
