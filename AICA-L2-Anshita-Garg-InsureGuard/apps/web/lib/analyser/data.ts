import "server-only";

import { getSupabaseServerClient } from "@/lib/supabase/server";

import type { PolicyOption } from "./types";

type Named = { name: string } | { name: string }[] | null;
const nameOf = (n: Named) => (Array.isArray(n) ? n[0]?.name : n?.name) ?? "";

/** Policies to save analyses against, and whether the reviewer columns exist yet. */
export async function fetchAnalyserData(): Promise<{ policies: PolicyOption[]; reviewerColumnsMissing: boolean }> {
  const db = getSupabaseServerClient();
  const [policies, reviewer] = await Promise.all([
    db.from("policies").select("id, policy_no, insured_entity, policy_classes(name)").order("policy_no"),
    db.from("policy_analyses").select("verified_by, verified_at").limit(1),
  ]);
  if (policies.error) throw new Error(`Could not load policies from Supabase: ${policies.error.message}`);
  return {
    policies: policies.data.map((p) => ({
      id: p.id,
      policyNo: p.policy_no,
      insured: p.insured_entity,
      className: nameOf(p.policy_classes as Named),
    })),
    reviewerColumnsMissing: Boolean(reviewer.error && (reviewer.error.code === "42703" || reviewer.error.code === "PGRST204")),
  };
}
