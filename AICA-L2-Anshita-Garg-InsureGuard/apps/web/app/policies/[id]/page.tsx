import { ArrowLeft, DatabaseZap, ExternalLink, FileText, LineChart as LineIcon, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ClaimsRegister } from "@/components/claims/claims-register";
import { AsOfChip } from "@/components/dashboard/dashboard-header";
import { EmptyState } from "@/components/empty-state";
import { ExpiryChip, PolicyStatus } from "@/components/policies/chips";
import { DeductiblePanel } from "@/components/policies/deductible-panel";
import { DocumentsList } from "@/components/policies/documents-list";
import { LayersTable } from "@/components/policies/layers-table";
import { PremiumRateChart } from "@/components/policies/premium-rate-chart";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DELAY_DAYS } from "@/lib/claims/compute";
import { resolveAsOf } from "@/lib/dashboard/data";
import { formatChange, formatCrore, formatDate, formatRate } from "@/lib/format";
import { buildPolicyDetail } from "@/lib/policies/compute";
import { fetchPolicyDetail } from "@/lib/policies/data";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const dynamic = "force-dynamic";

const AS_OF_NOTE = { url: "set in the URL", env: "data snapshot date", today: "today" } as const;

type Props = { params: { id: string }; searchParams: { asOf?: string | string[] } };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  if (!isSupabaseConfigured()) return { title: "Policy" };
  const data = await fetchPolicyDetail(params.id);
  return { title: data ? `${data.policy.policyNo} · Policies` : "Policy not found" };
}

function Stat({ label, value, detail }: { label: string; value: React.ReactNode; detail?: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1 bg-card px-4 py-3">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <span className="truncate text-xl font-semibold tabular-nums tracking-tight">{value}</span>
      {detail ? <span className="truncate text-xs text-muted-foreground">{detail}</span> : null}
    </div>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-sm">{children}</dd>
    </div>
  );
}

function Section({
  title,
  description,
  action,
  children,
  className,
}: {
  title: string;
  description?: React.ReactNode;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Card className={className}>
      <CardHeader className="flex flex-row items-start justify-between gap-3 space-y-0">
        <div className="flex flex-col gap-1.5">
          <CardTitle className="text-base">{title}</CardTitle>
          {description ? <CardDescription>{description}</CardDescription> : null}
        </div>
        {action}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export default async function PolicyPage({ params, searchParams }: Props) {
  const { asOf, source } = resolveAsOf(searchParams.asOf);
  const asOfParam = source === "url" ? asOf : null;
  const backHref = `/policies${asOfParam ? `?asOf=${asOfParam}` : ""}`;

  if (!isSupabaseConfigured()) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <EmptyState
          icon={DatabaseZap}
          title="Supabase is not configured"
          description="Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env, then restart the dev server."
        />
      </div>
    );
  }
  const data = await fetchPolicyDetail(params.id);
  if (!data) notFound();

  const d = buildPolicyDetail({ ...data, asOf });
  const p = d.policy;
  // The Claims page filters by class, not by policy.
  const claimsParams = new URLSearchParams({ class: p.className });
  if (asOfParam) claimsParams.set("asOf", asOfParam);
  const claimsHref = `/claims?${claimsParams}`;

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      {/* Header summary */}
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button asChild variant="ghost" size="sm" className="-ml-2 h-8 gap-1.5 text-muted-foreground">
            <Link href={backHref}>
              <ArrowLeft className="h-4 w-4" />
              All policies
            </Link>
          </Button>
          <AsOfChip label={formatDate(asOf)} note={AS_OF_NOTE[source]} />
        </div>

        <div className="flex items-start gap-4">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-violet/10 text-brand-violet ring-1 ring-brand-violet/30">
            <FileText className="h-6 w-6" />
          </span>
          <div className="flex min-w-0 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h1 className="break-all font-mono text-xl font-semibold tracking-tight sm:text-2xl">{p.policyNo}</h1>
              <PolicyStatus status={p.status} />
              <ExpiryChip days={d.daysToExpiry} rag={d.rag} />
            </div>
            <p className="text-sm text-muted-foreground">
              {p.className} · {p.insuredEntity}
            </p>
          </div>
        </div>

        <Card>
          <CardContent className="grid grid-cols-1 gap-px overflow-hidden rounded-xl bg-border p-0 sm:grid-cols-2 lg:grid-cols-5">
            <Stat
              label="Sum insured"
              value={formatCrore(d.latest?.sumInsured)}
              detail={d.latest ? d.latest.fy : "No premium history"}
            />
            <Stat
              label="Latest premium"
              value={formatCrore(d.latest?.premium)}
              detail={d.latest ? `${d.latest.fy} · ${formatChange(d.latest.premiumChange) ?? "first year"}${d.latest.premiumChange !== null ? " YoY" : ""}` : undefined}
            />
            <Stat label="Rate on line" value={formatRate(d.latest?.rateOnLine)} detail="premium ÷ limit" />
            <Stat
              label="Claims"
              value={d.claimTotals.count.toLocaleString("en-IN")}
              detail={`${formatCrore(d.claimTotals.incurred)} incurred · ${d.claimTotals.open} open`}
            />
            <Stat
              label="Loss ratio"
              value={d.lossRatio.ratio === null ? "—" : `${(d.lossRatio.ratio * 100).toFixed(1)}%`}
              detail={d.lossRatio.from ? `${d.lossRatio.from} to ${d.lossRatio.to}` : "No premium history"}
            />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Fact label="Policy period">
                {formatDate(p.periodStart)} to {formatDate(p.periodEnd)}
              </Fact>
              <Fact label="Lead insurer">{d.leadInsurer ?? "—"}</Fact>
              <Fact label="Broker">{p.brokerName ?? "Direct"}</Fact>
              <Fact label="Territory">{p.territory ?? "—"}</Fact>
              {p.description ? (
                <div className="sm:col-span-2 lg:col-span-4">
                  <Fact label="Description">{p.description}</Fact>
                </div>
              ) : null}
              {p.currency !== "INR" ? (
                <Fact label="Original currency">{p.currency} (amounts shown in INR)</Fact>
              ) : null}
            </dl>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-4 2xl:grid-cols-5">
        {/* Layers */}
        <Section
          className="2xl:col-span-3"
          title="Insurer panel"
          description={`Lead and follower shares on each layer, with each insurer's part of the limit and of the ${d.latest?.fy ?? "latest"} premium.`}
        >
          <LayersTable bands={d.bands} latestFy={d.latest?.fy ?? null} />
        </Section>

        {/* Deductible and sub-limits */}
        <Section className="2xl:col-span-2" title="Deductible and sub-limits">
          <DeductiblePanel deductible={d.deductible} history={d.history} subLimits={d.subLimits} />
        </Section>
      </div>

      {/* Premium and rate */}
      <Section
        title="Premium and rate on line"
        description={
          d.history.length
            ? `${d.history[0].fy} to ${d.history.at(-1)!.fy}. Hover a year for sum insured, deductible, claims and loss ratio (claims by FY of loss).`
            : undefined
        }
      >
        {d.history.length ? (
          <PremiumRateChart data={d.history} />
        ) : (
          <EmptyState icon={LineIcon} title="No premium history" description="premium_history has no rows for this policy." />
        )}
      </Section>

      {/* Claims */}
      <Section
        title="Linked claims"
        description={
          d.claims.length
            ? `${d.claimTotals.count} claims · paid ${formatCrore(d.claimTotals.paid)} · outstanding ${formatCrore(d.claimTotals.outstanding)} · ${d.claimTotals.delayed} intimated more than ${DELAY_DAYS} days after the loss. Losses up to ${formatDate(asOf)}.`
            : undefined
        }
        action={
          d.claims.length ? (
            <Button asChild variant="outline" size="sm" className="shrink-0 gap-1.5">
              <Link href={claimsHref} title={`Claims page filtered to ${p.className}`}>
                <ExternalLink className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">{p.className} in Claims</span>
                <span className="sm:hidden">Claims</span>
              </Link>
            </Button>
          ) : null
        }
      >
        {d.claims.length ? (
          <ClaimsRegister rows={d.claims} hideClass />
        ) : (
          <EmptyState icon={ShieldCheck} title="No claims on this policy" description={`No losses on or before ${formatDate(asOf)}.`} />
        )}
      </Section>

      {/* Documents */}
      <Section title="Documents" description="Files attached to this policy or to any of its claims.">
        <DocumentsList documents={d.documents} />
      </Section>
    </div>
  );
}
