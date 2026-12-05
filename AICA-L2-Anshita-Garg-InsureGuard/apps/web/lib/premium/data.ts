import "server-only";

import { getSupabaseServerClient } from "@/lib/supabase/server";

import type { PremiumRecord } from "./compute";

type Embed<T> = T | T[] | null;
const one = <T,>(e: Embed<T>): T | null => (Array.isArray(e) ? (e[0] ?? null) : e);

type PolicyEmbed = {
  policy_no: string;
  insured_entity: string;
  policy_classes: Embed<{ name: string }>;
};

/** All premium_history rows with their policy and class, via the server-only client. */
export async function fetchPremiumRecords(): Promise<PremiumRecord[]> {
  const { data, error } = await getSupabaseServerClient()
    .from("premium_history")
    .select(
      "financial_year, premium, sum_insured, deductible, rate_on_line, tax, policies(policy_no, insured_entity, policy_classes(name))",
    );
  if (error) throw new Error(`Could not load premium_history from Supabase: ${error.message}`);

  return data.map((r) => {
    const policy = one(r.policies as Embed<PolicyEmbed>);
    const num = (v: unknown) => (v === null || v === undefined ? null : Number(v));
    return {
      fy: r.financial_year,
      className: one(policy?.policy_classes ?? null)?.name ?? "Unclassified",
      policyNo: policy?.policy_no ?? "",
      insured: policy?.insured_entity ?? "",
      premium: Number(r.premium),
      sumInsured: num(r.sum_insured),
      deductible: num(r.deductible),
      rateOnLine: num(r.rate_on_line),
      tax: num(r.tax),
    };
  });
}
