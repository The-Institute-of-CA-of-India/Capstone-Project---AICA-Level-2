import {
  CalendarClock,
  DatabaseZap,
  FileText,
  IndianRupee,
  PieChart as PieIcon,
  ShieldAlert,
  Umbrella,
  Wallet,
  BarChart3,
} from "lucide-react";
import type { Metadata } from "next";

import { AsOfChip, DashboardHeader } from "@/components/dashboard/dashboard-header";
import { EmptyState } from "@/components/empty-state";
import { ExpiringTable, RagLegend } from "@/components/dashboard/expiring-table";
import { InsurerShareBar } from "@/components/dashboard/insurer-share-bar";
import { KpiTile } from "@/components/dashboard/kpi-tile";
import { PremiumClassDonut } from "@/components/dashboard/premium-class-donut";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { buildDashboard, EXPIRY_TABLE_DAYS } from "@/lib/dashboard/compute";
import { fetchDashboardRows, resolveAsOf } from "@/lib/dashboard/data";
import { formatDate } from "@/lib/format";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Dashboard" };
export const dynamic = "force-dynamic";

const AS_OF_NOTE = {
  url: "set in the URL",
  env: "data snapshot date",
  today: "today",
} as const;

export default async function DashboardPage({
  searchParams,
}: {
  searchParams: { asOf?: string | string[] };
}) {
  const { asOf, source } = resolveAsOf(searchParams.asOf);
  const chip = <AsOfChip label={formatDate(asOf)} note={AS_OF_NOTE[source]} />;

  if (!isSupabaseConfigured()) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <DashboardHeader>{chip}</DashboardHeader>
        <EmptyState
          icon={DatabaseZap}
          title="Supabase is not configured"
          description="Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env, then restart the dev server."
        />
      </div>
    );
  }

  const rows = await fetchDashboardRows();
  const data = buildDashboard(rows, asOf);
  const { kpis, latestFy } = data;

  if (rows.policies.length === 0 && rows.claims.length === 0) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <DashboardHeader>{chip}</DashboardHeader>
        <EmptyState
          icon={DatabaseZap}
          title="No data yet"
          description="The database is connected but empty. Load the synthetic data with: python db/seed.py"
        />
      </div>
    );
  }

  const latestTotal = kpis.premium.value;

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <DashboardHeader>{chip}</DashboardHeader>

      {/* Row 1: KPI tiles */}
      <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
        <KpiTile
          title="Active policies"
          kpi={kpis.activePolicies}
          icon={FileText}
          accent="violet"
          valueType="count"
          sparkLabel="Policies with premium"
        />
        <KpiTile
          title="Total sum insured"
          kpi={kpis.sumInsured}
          icon={Umbrella}
          accent="sky"
          valueType="crore"
          sparkLabel="Sum insured"
        />
        <KpiTile
          title={`Annual premium${latestFy ? ` ${latestFy}` : ""}`}
          kpi={kpis.premium}
          icon={IndianRupee}
          accent="teal"
          valueType="crore"
          sparkLabel="Premium"
        />
        <KpiTile
          title="Open claims"
          kpi={kpis.openClaims}
          icon={ShieldAlert}
          accent="coral"
          valueType="count"
          secondaryLabel="outstanding"
          sparkLabel="Outstanding"
        />
        <KpiTile
          title="Expiring within 90 days"
          kpi={kpis.expiring90}
          icon={CalendarClock}
          accent="amber"
          valueType="count"
          sparkLabel="Expiries"
        />
        <KpiTile
          title="Claims paid, 10 years"
          kpi={kpis.paid10y}
          icon={Wallet}
          accent="violet"
          valueType="crore"
          sparkLabel="Paid"
        />
      </section>

      {/* Row 2: premium mix */}
      <section aria-label="Premium mix" className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Premium by policy class</CardTitle>
            <CardDescription>
              {latestFy ? `${latestFy} · top 5 classes, the rest grouped` : "Latest financial year"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {latestFy && data.premiumByClass.length > 0 ? (
              <PremiumClassDonut data={data.premiumByClass} total={latestTotal} fy={latestFy} />
            ) : (
              <EmptyState
                icon={PieIcon}
                title="No premium recorded"
                description="Premium history for the current financial year will show here."
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Premium share by insurer</CardTitle>
            <CardDescription>
              {latestFy ? `${latestFy} premium split by each insurer's share, lead vs follower` : "Latest financial year"}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {latestFy && data.insurerShare.length > 0 ? (
              <InsurerShareBar data={data.insurerShare} fy={latestFy} />
            ) : (
              <EmptyState
                icon={BarChart3}
                title="No insurer shares to show"
                description="Add policy layers with insurer shares to see how premium is placed."
              />
            )}
          </CardContent>
        </Card>
      </section>

      {/* Row 3: renewals */}
      <section aria-label="Upcoming expiries">
        <Card>
          <CardHeader className="gap-2 sm:flex-row sm:items-start sm:justify-between sm:space-y-0">
            <div className="space-y-1.5">
              <CardTitle className="text-base">Policies expiring in the next {EXPIRY_TABLE_DAYS} days</CardTitle>
              <CardDescription>
                {data.expiring.length} {data.expiring.length === 1 ? "policy" : "policies"} from{" "}
                {formatDate(asOf)} · premium and sum insured for {latestFy ?? "the latest FY"}
              </CardDescription>
            </div>
            <RagLegend />
          </CardHeader>
          <CardContent>
            <ExpiringTable rows={data.expiring} />
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
