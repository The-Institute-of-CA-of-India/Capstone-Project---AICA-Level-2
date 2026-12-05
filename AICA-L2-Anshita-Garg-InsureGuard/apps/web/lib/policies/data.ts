import "server-only";

import { cache } from "react";

import type { ClaimRecord } from "@/lib/claims/compute";
import { getSupabaseServerClient } from "@/lib/supabase/server";

import type { AnalysisRecord, DocumentRecord, LayerRecord, PolicyRecord, PremiumRecord } from "./compute";

type Embed<T> = T | T[] | null;
const one = <T,>(e: Embed<T>): T | null => (Array.isArray(e) ? (e[0] ?? null) : e);
type Named = Embed<{ name: string }>;

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function fail(table: string, message: string): never {
  throw new Error(`Could not load ${table} from Supabase: ${message}`);
}

const POLICY_COLUMNS =
  "id, policy_no, insured_entity, period_start, period_end, status, currency, territory, description, policy_classes(name), brokers(name)";

type PolicyRow = {
  id: string;
  policy_no: string;
  insured_entity: string;
  period_start: string;
  period_end: string;
  status: string;
  currency: string;
  territory: string | null;
  description: string | null;
  policy_classes: Named;
  brokers: Named;
};

function toPolicy(p: PolicyRow): PolicyRecord {
  return {
    id: p.id,
    policyNo: p.policy_no,
    className: one(p.policy_classes)?.name ?? "Unclassified",
    insuredEntity: p.insured_entity,
    brokerName: one(p.brokers)?.name ?? null,
    periodStart: p.period_start,
    periodEnd: p.period_end,
    status: p.status,
    currency: (p.currency ?? "INR").trim(),
    territory: p.territory,
    description: p.description,
  };
}

type LayerRow = {
  policy_id: string;
  role: "lead" | "follower";
  share_pct: number | string;
  layer_from: number | string;
  layer_to: number | string;
  insurers: Embed<{ name: string; type: string | null }>;
};

function toLayer(l: LayerRow): LayerRecord {
  const ins = one(l.insurers);
  return {
    policyId: l.policy_id,
    insurer: ins?.name ?? "Unknown insurer",
    insurerType: ins?.type ?? null,
    role: l.role,
    sharePct: Number(l.share_pct),
    layerFrom: Number(l.layer_from),
    layerTo: Number(l.layer_to),
  };
}

type PremiumRow = {
  policy_id: string;
  financial_year: string;
  premium: number | string;
  sum_insured: number | string | null;
  deductible: number | string | null;
  rate_on_line: number | string | null;
};

const num = (v: number | string | null) => (v === null ? null : Number(v));

function toPremium(r: PremiumRow): PremiumRecord {
  return {
    policyId: r.policy_id,
    fy: r.financial_year,
    premium: Number(r.premium),
    sumInsured: num(r.sum_insured),
    deductible: num(r.deductible),
    rateOnLine: num(r.rate_on_line),
  };
}

const LAYER_COLUMNS = "policy_id, role, share_pct, layer_from, layer_to, insurers(name, type)";
const PREMIUM_COLUMNS = "policy_id, financial_year, premium, sum_insured, deductible, rate_on_line";

/** Everything the policy list needs. The data set is small (tens of policies). */
export async function fetchPolicyList(): Promise<{
  policies: PolicyRecord[];
  layers: LayerRecord[];
  premiums: PremiumRecord[];
}> {
  const db = getSupabaseServerClient();
  const [policies, layers, premiums] = await Promise.all([
    db.from("policies").select(POLICY_COLUMNS),
    db.from("policy_layers").select(LAYER_COLUMNS),
    db.from("premium_history").select(PREMIUM_COLUMNS),
  ]);
  if (policies.error) fail("policies", policies.error.message);
  if (layers.error) fail("policy_layers", layers.error.message);
  if (premiums.error) fail("premium_history", premiums.error.message);

  return {
    policies: (policies.data as unknown as PolicyRow[]).map(toPolicy),
    layers: (layers.data as unknown as LayerRow[]).map(toLayer),
    premiums: (premiums.data as unknown as PremiumRow[]).map(toPremium),
  };
}

export type PolicyDetailData = {
  policy: PolicyRecord;
  layers: LayerRecord[];
  premiums: PremiumRecord[];
  claims: ClaimRecord[];
  documents: DocumentRecord[];
  analyses: AnalysisRecord[];
};

/**
 * One policy with its layers, premium history, claims, documents (on the
 * policy or on any of its claims) and AI analyses. Returns null when the id is
 * not a UUID or no policy has it. Cached per request so generateMetadata and
 * the page share one fetch.
 */
export const fetchPolicyDetail = cache(async (id: string): Promise<PolicyDetailData | null> => {
  if (!UUID.test(id)) return null;
  const db = getSupabaseServerClient();

  const policyRes = await db.from("policies").select(POLICY_COLUMNS).eq("id", id).maybeSingle();
  if (policyRes.error) fail("policies", policyRes.error.message);
  if (!policyRes.data) return null;
  const policy = toPolicy(policyRes.data as unknown as PolicyRow);

  const [layers, premiums, claims, analyses] = await Promise.all([
    db.from("policy_layers").select(LAYER_COLUMNS).eq("policy_id", id),
    db.from("premium_history").select(PREMIUM_COLUMNS).eq("policy_id", id),
    db
      .from("claims")
      .select("id, claim_no, date_of_loss, intimation_date, cause_of_loss, location, status, surveyor, reserve, paid, closed_date")
      .eq("policy_id", id)
      .neq("status", "draft"),
    db.from("policy_analyses").select("id, created_at, verified, extracted").eq("policy_id", id),
  ]);
  if (layers.error) fail("policy_layers", layers.error.message);
  if (premiums.error) fail("premium_history", premiums.error.message);
  if (claims.error) fail("claims", claims.error.message);
  if (analyses.error) fail("policy_analyses", analyses.error.message);

  // Documents attached to the policy itself or to one of its claims.
  const claimNoById = new Map(claims.data.map((c) => [c.id as string, c.claim_no as string]));
  const parents = [`policy_id.eq.${id}`];
  // Only UUIDs go into the PostgREST filter string (the ids come from the database, checked anyway).
  const claimIds = Array.from(claimNoById.keys()).filter((cid) => UUID.test(cid));
  if (claimIds.length) parents.push(`claim_id.in.(${claimIds.join(",")})`);
  const documents = await db
    .from("documents")
    .select("id, name, doc_type, storage_path, created_at, claim_id")
    .or(parents.join(","));
  if (documents.error) fail("documents", documents.error.message);

  return {
    policy,
    layers: (layers.data as unknown as LayerRow[]).map(toLayer),
    premiums: (premiums.data as unknown as PremiumRow[]).map(toPremium),
    claims: claims.data.map(
      (c): ClaimRecord => ({
        id: c.id,
        claimNo: c.claim_no,
        className: policy.className,
        policyNo: policy.policyNo,
        dateOfLoss: c.date_of_loss,
        intimationDate: c.intimation_date,
        cause: c.cause_of_loss,
        location: c.location,
        status: c.status,
        surveyor: c.surveyor,
        reserve: Number(c.reserve),
        paid: Number(c.paid),
        closedDate: c.closed_date,
      }),
    ),
    documents: documents.data.map(
      (d): DocumentRecord => ({
        id: d.id,
        name: d.name,
        docType: d.doc_type,
        storagePath: d.storage_path,
        createdAt: d.created_at,
        claimNo: d.claim_id ? (claimNoById.get(d.claim_id) ?? null) : null,
      }),
    ),
    analyses: analyses.data.map(
      (a): AnalysisRecord => ({
        id: a.id,
        createdAt: a.created_at,
        verified: a.verified,
        extracted: (a.extracted ?? {}) as Record<string, unknown>,
      }),
    ),
  };
});
