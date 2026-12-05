import { DatabaseZap, FileText, SearchX } from "lucide-react";
import type { Metadata } from "next";

import { AsOfChip } from "@/components/dashboard/dashboard-header";
import { EmptyState } from "@/components/empty-state";
import { PolicyFilterBar } from "@/components/policies/policy-filters";
import { PolicyTable } from "@/components/policies/policy-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { resolveAsOf } from "@/lib/dashboard/data";
import { formatCrore, formatDate } from "@/lib/format";
import {
  buildPolicyRows,
  filterPolicyRows,
  normalisePolicyFilters,
  policyOptions,
  policyTotals,
} from "@/lib/policies/compute";
import { fetchPolicyList } from "@/lib/policies/data";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Policies" };
export const dynamic = "force-dynamic";

const AS_OF_NOTE = { url: "set in the URL", env: "data snapshot date", today: "today" } as const;

type Param = string | string[] | undefined;

function Header({ chip }: { chip: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-violet/10 text-brand-violet ring-1 ring-brand-violet/30">
          <FileText className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Policies</h1>
          <p className="text-sm text-muted-foreground">
            Every policy in the programme, with its latest sum insured, premium and expiry. Amounts in INR crore.
          </p>
        </div>
      </div>
      {chip}
    </div>
  );
}

export default async function PoliciesPage({
  searchParams,
}: {
  searchParams: { q?: Param; class?: Param; insurer?: Param; status?: Param; expiry?: Param; asOf?: Param };
}) {
  const { asOf, source } = resolveAsOf(searchParams.asOf);
  const chip = <AsOfChip label={formatDate(asOf)} note={AS_OF_NOTE[source]} />;

  if (!isSupabaseConfigured()) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <Header chip={chip} />
        <EmptyState
          icon={DatabaseZap}
          title="Supabase is not configured"
          description="Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env, then restart the dev server."
        />
      </div>
    );
  }

  const { policies, layers, premiums } = await fetchPolicyList();
  if (policies.length === 0) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <Header chip={chip} />
        <EmptyState icon={DatabaseZap} title="No policies yet" description="The policies table is empty. Load the synthetic data with: python db/seed.py" />
      </div>
    );
  }

  const options = policyOptions(policies, layers);
  const filters = normalisePolicyFilters(
    {
      q: searchParams.q,
      classes: searchParams.class,
      insurers: searchParams.insurer,
      statuses: searchParams.status,
      expiry: searchParams.expiry,
    },
    options,
  );
  const rows = filterPolicyRows(buildPolicyRows(policies, layers, premiums, asOf), filters);
  const totals = policyTotals(rows);
  const asOfParam = source === "url" ? asOf : null;

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <Header chip={chip} />

      <PolicyFilterBar options={options} filters={filters} asOfParam={asOfParam} count={rows.length} />

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Policy register</CardTitle>
          <CardDescription>
            {rows.length} of {policies.length} policies · sum insured {formatCrore(totals.sumInsured)} · premium{" "}
            {formatCrore(totals.premium)} (each policy&apos;s latest FY) · days to expiry counted from {formatDate(asOf)}.
            Click a column to sort, or a policy number to open it.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {rows.length ? (
            <PolicyTable rows={rows} asOfParam={asOfParam} totals={totals} />
          ) : (
            <EmptyState
              icon={SearchX}
              title="No policies match"
              description="Try a shorter search, more classes, insurers or statuses, a wider expiry window, or reset the filters."
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
