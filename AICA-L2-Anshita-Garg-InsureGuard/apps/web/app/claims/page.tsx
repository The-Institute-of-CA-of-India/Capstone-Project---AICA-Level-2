import { CheckCircle2, DatabaseZap, Download, Info, LineChart as LineIcon, SearchX, ShieldAlert } from "lucide-react";
import type { Metadata } from "next";

import { AgeingChart } from "@/components/claims/ageing-chart";
import { CauseChart } from "@/components/claims/cause-chart";
import { ClaimsFilterBar } from "@/components/claims/claims-filters";
import { ClaimsRegister } from "@/components/claims/claims-register";
import { DraftClaims } from "@/components/claims/draft-claims";
import { FrequencySeverityScatter } from "@/components/claims/frequency-severity-scatter";
import { ClaimsKpiStrip } from "@/components/claims/kpi-strip";
import { LossRatioChart } from "@/components/claims/loss-ratio-chart";
import { PaidOutstandingChart } from "@/components/claims/paid-outstanding-chart";
import { TopLossesTable } from "@/components/claims/top-losses-table";
import { AsOfChip } from "@/components/dashboard/dashboard-header";
import { EmptyState } from "@/components/empty-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { buildClaimsView, claimsOptions, DELAY_DAYS, normaliseClaimsFilters } from "@/lib/claims/compute";
import { fetchClaimsData, fetchDraftClaims } from "@/lib/claims/data";
import { buildDraftRows } from "@/lib/claims/drafts";
import { claimsQuery } from "@/lib/claims/query";
import { resolveAsOf } from "@/lib/dashboard/data";
import { formatDate } from "@/lib/format";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Claims" };
export const dynamic = "force-dynamic";

const AS_OF_NOTE = { url: "set in the URL", env: "data snapshot date", today: "today" } as const;

function Header({ chip, downloadHref }: { chip: React.ReactNode; downloadHref?: string }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-coral/10 text-brand-coral ring-1 ring-brand-coral/30">
          <ShieldAlert className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Claims</h1>
          <p className="text-sm text-muted-foreground">
            Losses by financial year of loss, cause, size and age. All amounts in INR crore.
          </p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {chip}
        {downloadHref ? (
          <Button asChild variant="outline" size="sm" className="gap-2">
            <a href={downloadHref} download>
              <Download className="h-4 w-4" />
              Download CSV
            </a>
          </Button>
        ) : null}
      </div>
    </div>
  );
}

function Section({
  title,
  description,
  children,
  className,
}: {
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
        {description ? <CardDescription>{description}</CardDescription> : null}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export default async function ClaimsPage({
  searchParams,
}: {
  searchParams: { class?: string | string[]; from?: string | string[]; to?: string | string[]; status?: string | string[]; asOf?: string | string[] };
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

  const [{ claims, premiums }, draftData] = await Promise.all([fetchClaimsData(), fetchDraftClaims()]);
  const draftsSection = draftData.ok ? (
    <DraftClaims drafts={buildDraftRows(draftData.drafts, asOf, draftData.claimNos)} asOfLabel={formatDate(asOf)} />
  ) : (
    <p className="flex gap-2 rounded-lg border border-brand-sky/30 bg-brand-sky/5 px-3 py-2 text-xs text-muted-foreground">
      <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-sky" aria-hidden />
      <span>
        Draft claims from incident emails need database migration 003. Run db/migrations/003_draft_claims.sql in the Supabase SQL Editor.
      </span>
    </p>
  );
  if (claims.length === 0) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <Header chip={chip} />
        {draftsSection}
        <EmptyState icon={DatabaseZap} title="No claims yet" description="The claims table is empty. Load the synthetic data with: python db/seed.py" />
      </div>
    );
  }

  const options = claimsOptions(claims, asOf, premiums);
  const filters = normaliseClaimsFilters(
    { classes: searchParams.class, from: searchParams.from, to: searchParams.to, statuses: searchParams.status },
    options,
  );
  const view = buildClaimsView(claims, premiums, filters, asOf);
  const asOfParam = source === "url" ? asOf : null;
  const qs = claimsQuery(filters, options, asOfParam);
  const range = view.fys.length ? (view.fys.length === 1 ? view.fys[0] : `${view.fys[0]} to ${view.fys.at(-1)}`) : "no FYs";
  const hasOpen = view.ageing.some((b) => b.count > 0);
  const premiumFrom = premiums.map((p) => p.fy).sort()[0];

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <Header chip={chip} downloadHref={`/claims/export${qs ? `?${qs}` : ""}`} />

      {/* Drafts from incident emails: a worklist, not affected by the filters below */}
      {draftsSection}

      <ClaimsFilterBar options={options} filters={filters} asOfParam={asOfParam} claimCount={view.register.length} />

      {view.register.length === 0 ? (
        <EmptyState
          icon={SearchX}
          title="No claims match these filters"
          description="Try a wider FY range, more classes or more statuses, or reset the filters."
        />
      ) : (
        <>
          {/* (1) KPI strip */}
          <ClaimsKpiStrip kpis={view.kpis} />

          <div className="grid gap-4 xl:grid-cols-2">
            {/* (2) Paid and outstanding */}
            <Section title="Paid and outstanding by FY of loss" description={`${range} · incurred = paid + outstanding`}>
              <PaidOutstandingChart data={view.paidOutstanding} />
            </Section>

            {/* (3) Cause */}
            <Section title="Incurred by cause of loss" description="Largest causes first; smaller causes grouped as Other">
              <CauseChart data={view.byCause} />
            </Section>
          </div>

          {/* (4) Top 10 */}
          <Section title="Top 10 large losses" description={`Ranked by incurred · ${range}`}>
            <TopLossesTable rows={view.topLosses} />
          </Section>

          <div className="grid gap-4 xl:grid-cols-2">
            {/* (5) Frequency vs severity */}
            <Section
              title="Claim count vs average severity"
              description="One point per FY of loss. Severity is average incurred per claim, excluding repudiated and withdrawn (nil) claims."
            >
              <FrequencySeverityScatter data={view.scatter} />
            </Section>

            {/* (6) Ageing */}
            <Section title="Open-claim ageing" description={`Days from date of loss to ${formatDate(asOf)} · open = intimated, under survey or open`}>
              {hasOpen ? (
                <AgeingChart data={view.ageing} />
              ) : (
                <EmptyState
                  icon={CheckCircle2}
                  title="No open claims in this selection"
                  description="Every claim in the selection is closed, settled, repudiated or withdrawn."
                />
              )}
            </Section>
          </div>

          {/* (7) Loss ratio */}
          <Section
            title="Loss ratio by financial year"
            description="Incurred ÷ premium for the selected classes. All claim statuses count, because a ratio needs every claim."
          >
            <div className="flex flex-col gap-4">
              {view.lossRatio.length ? (
                <LossRatioChart data={view.lossRatio} />
              ) : (
                <EmptyState
                  icon={LineIcon}
                  title="No premium for the selected years"
                  description="Choose an FY range that includes years with premium history to see the loss ratio."
                />
              )}
              {view.noPremiumFys.length ? (
                <p className="flex gap-2 rounded-lg border border-brand-sky/30 bg-brand-sky/5 px-3 py-2 text-xs text-muted-foreground">
                  <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-sky" aria-hidden />
                  <span>
                    <span className="font-medium text-foreground">Why not all 10 years?</span> Premium history starts in{" "}
                    {premiumFrom ?? "a later year"}, so a loss ratio cannot be calculated for{" "}
                    {view.noPremiumFys.length === 1
                      ? view.noPremiumFys[0]
                      : `${view.noPremiumFys[0]} to ${view.noPremiumFys.at(-1)}`}
                    . Claims for those years still appear in the charts above.
                  </span>
                </p>
              ) : null}
            </div>
          </Section>

          {/* (8) Register with delayed-intimation flag */}
          <Section
            title="Claims register"
            description={`Every claim in the selection, with a flag where intimation came more than ${DELAY_DAYS} days after the loss. Click a column to sort.`}
          >
            <ClaimsRegister rows={view.register} />
          </Section>
        </>
      )}
    </div>
  );
}
