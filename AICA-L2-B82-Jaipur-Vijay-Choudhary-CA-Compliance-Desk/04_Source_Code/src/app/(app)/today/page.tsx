import type { Metadata } from "next";
import Link from "next/link";
import { FiledBanner } from "@/components/filed-banner";
import { FilingCard } from "@/components/filing-card";
import { Page } from "@/components/page";
import { requireMember } from "@/lib/auth";
import { type Filing, FILING_COLUMNS, loadClientRules, loadClients, loadHolidays, loadRules } from "@/lib/data";
import { addDays, formatDate, todayInIndia } from "@/lib/dates";
import { applicableCompliances, ruleDueDate } from "@/lib/due-dates";
import { loadBalances } from "@/lib/balances";
import { formatMoney, sumMoney } from "@/lib/ledger";
import { createClient } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Today" };

const VIEWS = [
  { key: "attention", label: "Needs attention", days: 2 },
  { key: "week", label: "This week", days: 6 },
  { key: "all", label: "All pending", days: null },
] as const;

const PAGE_SIZE = 50;

export default async function TodayPage({
  searchParams,
}: {
  searchParams: Promise<{ view?: string; show?: string; filed?: string }>;
}) {
  const profile = await requireMember();
  const params = await searchParams;
  const view = VIEWS.find((v) => v.key === params.view) ?? VIEWS[0];
  const show = Math.min(Math.max(Number(params.show) || PAGE_SIZE, PAGE_SIZE), 1000);
  const today = todayInIndia();
  const db = await createClient();

  const pending = (columns: string, head = false) =>
    db
      .from("filings")
      .select(columns, { count: "exact", head })
      .eq("status", "pending")
      .eq("clients.active", true);

  let list = pending(FILING_COLUMNS);
  if (view.days !== null) list = list.lte("due_date", addDays(today, view.days));

  const [rows, overdue, week, holidays, queued] = await Promise.all([
    list.order("due_date").order("id").limit(show),
    pending("id, clients!inner(active)", true).lt("due_date", today),
    pending("id, clients!inner(active)", true).gte("due_date", today).lte("due_date", addDays(today, 6)),
    loadHolidays(),
    db.from("reminders").select("id", { count: "exact", head: true }).eq("status", "queued"),
  ]);
  for (const { error } of [rows, overdue, week]) if (error) throw new Error(error.message);
  const filings = rows.data as unknown as Filing[];

  return (
    <Page title="Today">
      <p className="-mt-3 text-slate-600">{formatDate(today)}</p>
      <FiledBanner filingId={params.filed} />

      <div className="grid grid-cols-2 gap-3">
        <div className="card border-red-300">
          <p className="text-3xl font-bold text-red-700">{overdue.count ?? 0}</p>
          <p className="text-sm text-slate-700">Overdue</p>
        </div>
        <div className="card">
          <p className="text-3xl font-bold">{week.count ?? 0}</p>
          <p className="text-sm text-slate-700">Due in next 7 days</p>
        </div>
        {profile.role === "owner" && <Outstanding />}
      </div>

      {profile.role === "owner" && <JobWarning today={today} />}
      <SetupWarnings />
      {Boolean(queued.count) && (
        <Link href="/remind" className="btn btn-secondary w-full">
          {queued.count} reminder(s) waiting to be sent
        </Link>
      )}

      <nav aria-label="Filter" className="grid grid-cols-3 gap-2">
        {VIEWS.map((v) => (
          <Link
            key={v.key}
            href={`/today?view=${v.key}`}
            aria-current={v.key === view.key ? "page" : undefined}
            className={`btn px-1 text-center text-sm leading-tight ${v.key === view.key ? "btn-primary" : "btn-secondary"}`}
          >
            {v.label}
          </Link>
        ))}
      </nav>

      {filings.length === 0 ? (
        <p className="card text-slate-600">Nothing pending here.</p>
      ) : (
        <ul className="space-y-3">
          {filings.map((filing) => (
            <FilingCard key={filing.id} filing={filing} today={today} holidays={holidays} returnTo="/today" showClient />
          ))}
        </ul>
      )}

      {(rows.count ?? 0) > filings.length && (
        <Link href={`/today?view=${view.key}&show=${show + PAGE_SIZE}`} className="btn btn-secondary w-full">
          Show more ({filings.length} of {rows.count})
        </Link>
      )}
    </Page>
  );
}

async function Outstanding() {
  const balances = await loadBalances();
  return (
    <Link href="/payments" className="card col-span-2">
      <p className="text-2xl font-bold">₹{formatMoney(sumMoney(balances.filter((b) => b.net_due > 0).map((b) => b.net_due)))}</p>
      <p className="text-sm text-slate-700">Outstanding payments</p>
    </Link>
  );
}

/** Tells the owner if the 9:00 AM job has stopped running or is failing. */
async function JobWarning({ today }: { today: string }) {
  const db = await createClient();
  const { data } = await db.from("job_runs").select("run_date, status").order("run_date", { ascending: false }).limit(1);
  const last = data?.[0];
  // Yesterday is fine: today's run may not have happened yet.
  if (last?.status === "ok" && last.run_date >= addDays(today, -1)) return null;
  return (
    <p className="rounded-xl border border-orange-400 bg-orange-50 p-3 text-orange-900">
      ⚠ {!last
        ? "The daily job has never run."
        : last.status === "ok"
          ? `The daily job last ran on ${formatDate(last.run_date)}.`
          : `The daily job failed on ${formatDate(last.run_date)}.`}
    </p>
  );
}

/** Points out clients for whom due dates cannot be generated, so nothing is silently missed. */
async function SetupWarnings() {
  const [clients, rules, clientRules] = await Promise.all([loadClients(), loadRules(), loadClientRules()]);
  const active = clients.filter((c) => c.active);
  const noType = active.filter((c) => !c.type_id);
  const noDate = active.filter((client) =>
    applicableCompliances(client, rules.compliances, rules.typeCompliances, clientRules).some(
      ({ compliance, rule }) =>
        compliance.frequency === "per_client" && !ruleDueDate(compliance, client.track_from, [], rule),
    ),
  );

  return [
    { clients: noType, problem: "have no client type, so only compliances added to them individually are tracked" },
    { clients: noDate, problem: "need their own date (such as ROC)" },
  ]
    .filter((w) => w.clients.length)
    .map((w) => (
      <details key={w.problem} className="rounded-xl border border-orange-400 bg-orange-50 p-3">
        <summary className="min-h-8 cursor-pointer font-medium text-orange-900">
          ⚠ {w.clients.length} client(s) {w.problem}
        </summary>
        <ul className="mt-2">
          {w.clients.map((c) => (
            <li key={c.id}>
              <Link href={`/clients/${c.id}`} className="block py-2 underline">
                {c.firm_name}
              </Link>
            </li>
          ))}
        </ul>
      </details>
    ));
}
