import { DatabaseZap, Download, IndianRupee, SearchX } from "lucide-react";
import type { Metadata } from "next";

import { EmptyState } from "@/components/empty-state";
import { ClassLegend } from "@/components/premium/class-legend";
import { PremiumByClassChart } from "@/components/premium/premium-by-class-chart";
import { PremiumFilters } from "@/components/premium/premium-filters";
import { RateOnLineChart } from "@/components/premium/rate-on-line-chart";
import { SumInsuredPremiumChart } from "@/components/premium/sum-insured-premium-chart";
import { SummaryStrip } from "@/components/premium/summary-strip";
import { YoyHeatmap } from "@/components/premium/yoy-heatmap";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { buildPremiumView, normaliseFilters, premiumOptions } from "@/lib/premium/compute";
import { fetchPremiumRecords } from "@/lib/premium/data";
import { premiumQuery } from "@/lib/premium/query";
import { isSupabaseConfigured } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Premium" };
export const dynamic = "force-dynamic";

function Header({ downloadHref }: { downloadHref?: string }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-amber/10 text-brand-amber ring-1 ring-brand-amber/30">
          <IndianRupee className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Premium</h1>
          <p className="text-sm text-muted-foreground">
            Premium, sum insured and pricing by class and financial year. All amounts in INR crore.
          </p>
        </div>
      </div>
      {downloadHref ? (
        <Button asChild variant="outline" size="sm" className="gap-2 self-start sm:self-auto">
          <a href={downloadHref} download>
            <Download className="h-4 w-4" />
            Download CSV
          </a>
        </Button>
      ) : null}
    </div>
  );
}

export default async function PremiumPage({
  searchParams,
}: {
  searchParams: { class?: string | string[]; fy?: string | string[] };
}) {
  if (!isSupabaseConfigured()) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <Header />
        <EmptyState
          icon={DatabaseZap}
          title="Supabase is not configured"
          description="Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env, then restart the dev server."
        />
      </div>
    );
  }

  const records = await fetchPremiumRecords();
  if (records.length === 0) {
    return (
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
        <Header />
        <EmptyState
          icon={DatabaseZap}
          title="No premium history yet"
          description="premium_history is empty. Load the synthetic data with: python db/seed.py"
        />
      </div>
    );
  }

  const options = premiumOptions(records);
  const filters = normaliseFilters({ classes: searchParams.class, fys: searchParams.fy }, options);
  const view = buildPremiumView(records, filters);
  const qs = premiumQuery(filters, options);
  const fys = view.combo.map((c) => c.fy);
  const latest = view.combo.at(-1);
  const latestRol = latest && latest.sumInsured > 0 ? latest.premium / latest.sumInsured : null;
  const scope = `${view.series.length} ${view.series.length === 1 ? "class" : "classes"} · ${fys.length === 1 ? fys[0] : `${fys[0]} to ${fys.at(-1)}`}`;

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <Header downloadHref={`/premium/export${qs ? `?${qs}` : ""}`} />

      <PremiumFilters options={options} selected={filters} rowCount={view.rows.length} />

      {view.rows.length === 0 ? (
        <EmptyState
          icon={SearchX}
          title="No premium rows match these filters"
          description="Try selecting more classes or financial years, or reset the filters."
        />
      ) : (
        <>
          {/* (5) Summary strip */}
          <SummaryStrip cagr={view.cagr} latestRol={latestRol} />

          <div className="grid gap-4 xl:grid-cols-2">
            {/* (1) Stacked bar */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Premium by class</CardTitle>
                <CardDescription>Stacked by policy class for each financial year · {scope}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <PremiumByClassChart data={view.stacked} series={view.series} />
                <ClassLegend series={view.series} variant="bar" />
              </CardContent>
            </Card>

            {/* (4) Combo */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Sum insured vs premium</CardTitle>
                <CardDescription>Total sum insured (bars) against total premium (line) · {scope}</CardDescription>
              </CardHeader>
              <CardContent>
                <SumInsuredPremiumChart data={view.combo} />
              </CardContent>
            </Card>
          </div>

          {/* (2) Rate on line */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Rate on line by class</CardTitle>
              <CardDescription>
                Premium ÷ sum insured for each class and FY. Rates range from hundredths of a percent to a few
                percent, so the default view uses a log scale; switch to the index to compare movement.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <RateOnLineChart data={view.rateOnLine} series={view.series} classTotals={view.classTotals} />
              <ClassLegend series={view.series} variant="line" />
            </CardContent>
          </Card>

          {/* (3) YoY heatmap */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Year-on-year change in premium</CardTitle>
              <CardDescription>
                Red where premium rose, green where it fell, against the previous FY. Hover a cell for the amounts.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <YoyHeatmap rows={view.yoy} total={view.yoyTotal} fys={fys} />
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
