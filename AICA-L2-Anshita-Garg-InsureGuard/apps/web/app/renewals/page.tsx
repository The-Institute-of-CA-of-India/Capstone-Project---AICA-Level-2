import { CalendarCheck, CalendarClock, CalendarDays, DatabaseZap, GanttChart, ListChecks, TriangleAlert } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { AsOfChip } from "@/components/dashboard/dashboard-header";
import { EmptyState } from "@/components/empty-state";
import { RenewalCalendar } from "@/components/renewals/renewal-calendar";
import { RenewalChecklists } from "@/components/renewals/renewal-checklists";
import { RenewalTimeline } from "@/components/renewals/renewal-timeline";
import { RenewalSummaryStrip } from "@/components/renewals/summary-strip";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { resolveAsOf } from "@/lib/dashboard/data";
import { formatDate } from "@/lib/format";
import { buildRenewals, RENEWAL_STEPS, summarise, WINDOW_DAYS } from "@/lib/renewals/compute";
import { fetchRenewalData } from "@/lib/renewals/data";
import { isSupabaseConfigured } from "@/lib/supabase/server";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Renewals" };
export const dynamic = "force-dynamic";

const AS_OF_NOTE = { url: "set in the URL", env: "data snapshot date", today: "today" } as const;
type Param = string | string[] | undefined;
type View = "timeline" | "calendar";

function Header({ chip }: { chip: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="flex items-start gap-4">
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-sky/10 text-brand-sky ring-1 ring-brand-sky/30">
          <CalendarClock className="h-6 w-6" />
        </span>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Renewals</h1>
          <p className="text-sm text-muted-foreground">Policy expiries over the next 12 months and the checklist for each renewal.</p>
        </div>
      </div>
      {chip}
    </div>
  );
}

function ViewToggle({ view, hrefFor }: { view: View; hrefFor: (v: View) => string }) {
  const items: { v: View; label: string; icon: typeof GanttChart }[] = [
    { v: "timeline", label: "Timeline", icon: GanttChart },
    { v: "calendar", label: "Calendar", icon: CalendarDays },
  ];
  return (
    <nav aria-label="Expiry view" className="flex items-center gap-1 rounded-lg border p-0.5">
      {items.map(({ v, label, icon: Icon }) => (
        <Link
          key={v}
          href={hrefFor(v)}
          scroll={false}
          aria-current={view === v ? "page" : undefined}
          className={cn(
            "inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
            view === v && "bg-accent text-accent-foreground",
          )}
        >
          <Icon className="h-3.5 w-3.5" aria-hidden />
          {label}
        </Link>
      ))}
    </nav>
  );
}

export default async function RenewalsPage({ searchParams }: { searchParams: { view?: Param; asOf?: Param } }) {
  const { asOf, source } = resolveAsOf(searchParams.asOf);
  const chip = <AsOfChip label={formatDate(asOf)} note={AS_OF_NOTE[source]} />;
  const asOfParam = source === "url" ? asOf : null;
  const view: View = (Array.isArray(searchParams.view) ? searchParams.view[0] : searchParams.view) === "calendar" ? "calendar" : "timeline";
  const hrefFor = (v: View) => {
    const p = new URLSearchParams();
    if (v === "calendar") p.set("view", "calendar");
    if (asOfParam) p.set("asOf", asOfParam);
    const qs = p.toString();
    return `/renewals${qs ? `?${qs}` : ""}`;
  };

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

  const data = await fetchRenewalData();
  const rows = buildRenewals(data.policies, data.layers, data.premiums, data.tasks, asOf);
  const summary = summarise(rows);
  const upcoming = rows.length - summary.counts.lapsed;

  return (
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-6">
      <Header chip={chip} />

      {data.tasksTableMissing ? (
        <div role="status" className="flex gap-3 rounded-lg border border-brand-amber/40 bg-brand-amber/10 px-4 py-3 text-sm">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-brand-amber" aria-hidden />
          <div className="flex flex-col gap-1">
            <span className="font-medium">The checklist can&apos;t be saved yet</span>
            <span className="text-muted-foreground">
              The <code className="rounded bg-muted px-1 font-mono text-xs">renewal_tasks</code> table is missing. Open the Supabase SQL
              Editor, paste <code className="rounded bg-muted px-1 font-mono text-xs">db/migrations/001_renewal_tasks.sql</code> and click
              Run, then reload this page. Until then the checklist is read-only.
            </span>
          </div>
        </div>
      ) : null}

      <RenewalSummaryStrip summary={summary} />

      <Card>
        <CardHeader className="flex flex-col gap-3 space-y-0 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex flex-col gap-1.5">
            <CardTitle className="text-base">{view === "timeline" ? "Expiry timeline" : "Expiries by month"}</CardTitle>
            <CardDescription>
              {upcoming} {upcoming === 1 ? "policy" : "policies"} expiring in the {WINDOW_DAYS} days from {formatDate(asOf)}
              {summary.counts.lapsed ? `, plus ${summary.counts.lapsed} lapsed (past expiry, renewal not completed)` : ""}.
            </CardDescription>
          </div>
          <ViewToggle view={view} hrefFor={hrefFor} />
        </CardHeader>
        <CardContent>
          {rows.length === 0 ? (
            <EmptyState icon={CalendarCheck} title="No renewals in the next 12 months" description="No active policy expires within a year of the as-at date." />
          ) : view === "timeline" ? (
            <RenewalTimeline rows={rows} asOf={asOf} />
          ) : (
            <RenewalCalendar rows={rows} asOf={asOf} />
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ListChecks className="h-4 w-4 text-brand-sky" aria-hidden />
            Renewal checklists
          </CardTitle>
          <CardDescription>
            Six steps per renewal, each with a target date before expiry:{" "}
            {RENEWAL_STEPS.map((s) => `${s.label.toLowerCase()} ${s.daysBefore ? `${s.daysBefore} days before` : "by expiry"}`).join(", ")}.
            Ticks and notes save straight away.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {rows.length ? (
            <RenewalChecklists rows={rows} readOnly={data.tasksTableMissing} asOfParam={asOfParam} />
          ) : (
            <EmptyState icon={ListChecks} title="Nothing to renew" description="Checklists appear here for policies due in the next 12 months." />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
