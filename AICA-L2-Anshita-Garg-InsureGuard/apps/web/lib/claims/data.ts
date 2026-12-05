import "server-only";

import { getSupabaseServerClient } from "@/lib/supabase/server";

import type { ClaimRecord, PremiumByClass } from "./compute";
import { parseAiExtraction, type DraftRecord } from "./drafts";

type Embed<T> = T | T[] | null;
const one = <T,>(e: Embed<T>): T | null => (Array.isArray(e) ? (e[0] ?? null) : e);
type PolicyEmbed = { policy_no?: string; policy_classes: Embed<{ name: string }> };

/** Claims with policy and class, plus premium by class and FY for the loss ratio. */
export async function fetchClaimsData(): Promise<{ claims: ClaimRecord[]; premiums: PremiumByClass[] }> {
  const db = getSupabaseServerClient();
  const [claims, premiums] = await Promise.all([
    db
      .from("claims")
      .select(
        "id, claim_no, date_of_loss, intimation_date, cause_of_loss, location, status, surveyor, reserve, paid, closed_date, policies(policy_no, policy_classes(name))",
      )
      .neq("status", "draft"), // drafts from incident emails are not yet claims
    db.from("premium_history").select("financial_year, premium, policies(policy_classes(name))"),
  ]);
  if (claims.error) throw new Error(`Could not load claims from Supabase: ${claims.error.message}`);
  if (premiums.error) throw new Error(`Could not load premium_history from Supabase: ${premiums.error.message}`);

  const className = (p: Embed<PolicyEmbed>) => one(one(p)?.policy_classes ?? null)?.name ?? "Unclassified";

  return {
    claims: claims.data.map((c) => {
      const policy = one(c.policies as Embed<PolicyEmbed>);
      return {
        id: c.id,
        claimNo: c.claim_no,
        className: className(c.policies as Embed<PolicyEmbed>),
        policyNo: policy?.policy_no ?? "",
        dateOfLoss: c.date_of_loss,
        intimationDate: c.intimation_date,
        cause: c.cause_of_loss,
        location: c.location,
        status: c.status,
        surveyor: c.surveyor,
        reserve: Number(c.reserve),
        paid: Number(c.paid),
        closedDate: c.closed_date,
      };
    }),
    premiums: premiums.data.map((p) => ({
      fy: p.financial_year,
      className: className(p.policies as Embed<PolicyEmbed>),
      premium: Number(p.premium),
    })),
  };
}

type DraftPolicyEmbed = { policy_no?: string; insured_entity?: string; policy_classes: Embed<{ name: string }> };

export type DraftClaimsData =
  | { ok: true; drafts: DraftRecord[]; claimNos: string[] }
  /** Migration 003 not run: the draft columns do not exist yet. */
  | { ok: false; reason: "migration_missing" };

/**
 * Draft claims (made by the n8n incident intake workflow, not yet notified to
 * insurers) and every claim number in use, for suggesting the next number.
 */
export async function fetchDraftClaims(): Promise<DraftClaimsData> {
  const db = getSupabaseServerClient();
  const [drafts, numbers] = await Promise.all([
    db
      .from("claims")
      .select(
        "id, claim_no, policy_id, date_of_loss, cause_of_loss, location, description, estimated_loss, notification_days, notification_basis, notification_deadline, ai_extraction, created_at, policies(policy_no, insured_entity, policy_classes(name))",
      )
      .eq("status", "draft"),
    db.from("claims").select("claim_no"),
  ]);
  // 42703 / PGRST204: a selected column does not exist (migration 003 not run).
  if (drafts.error && (drafts.error.code === "42703" || drafts.error.code === "PGRST204")) {
    return { ok: false, reason: "migration_missing" };
  }
  if (drafts.error) throw new Error(`Could not load draft claims from Supabase: ${drafts.error.message}`);
  if (numbers.error) throw new Error(`Could not load claim numbers from Supabase: ${numbers.error.message}`);

  return {
    ok: true,
    claimNos: numbers.data.map((r) => r.claim_no as string),
    drafts: drafts.data.map((d) => {
      const policy = one(d.policies as Embed<DraftPolicyEmbed>);
      return {
        id: d.id,
        claimNo: d.claim_no,
        policyId: d.policy_id,
        policyNo: policy?.policy_no ?? "",
        className: one(policy?.policy_classes ?? null)?.name ?? "Unclassified",
        insured: policy?.insured_entity ?? "",
        dateOfLoss: d.date_of_loss,
        cause: d.cause_of_loss,
        location: d.location,
        description: d.description,
        estimatedLoss: d.estimated_loss === null ? null : Number(d.estimated_loss),
        notificationDays: d.notification_days,
        notificationBasis: d.notification_basis,
        notificationDeadline: d.notification_deadline,
        createdAt: d.created_at,
        ai: parseAiExtraction(d.ai_extraction),
      };
    }),
  };
}
