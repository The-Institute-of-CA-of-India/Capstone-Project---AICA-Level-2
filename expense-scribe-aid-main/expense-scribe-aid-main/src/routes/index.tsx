import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/hooks/use-auth";
import { AppShell, Panel } from "@/components/AppShell";
import { money, prettyDate } from "@/lib/format";
import { currencyTotals } from "@/lib/currency";
import type { Expense, Trip } from "@/lib/types";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "TripRecon — travel reimbursement claim tracker" },
      {
        name: "description",
        content:
          "Capture travel bills as screenshots, auto-read vendor, date and amount, and export day-wise, bill-wise and vendor-wise reimbursement claim PDFs.",
      },
      { property: "og:title", content: "TripRecon — travel reimbursement claim tracker" },
      {
        property: "og:description",
        content:
          "Snap receipts on the road, keep the trip ledger updated automatically and export a claim PDF at trip end.",
      },
    ],
  }),
  component: Dashboard,
});

function Dashboard() {
  const { user, loading } = useAuth();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [destination, setDestination] = useState("");
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10));

  const trips = useQuery({
    queryKey: ["trips", user?.id],
    enabled: !!user,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("trips")
        .select("*")
        .order("start_date", { ascending: false });
      if (error) throw error;
      return data as Trip[];
    },
  });

  const expenses = useQuery({
    queryKey: ["all-expenses", user?.id],
    enabled: !!user,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("expenses")
        .select("*")
        .order("expense_date", { ascending: false });
      if (error) throw error;
      return data as Expense[];
    },
  });

  const createTrip = useMutation({
    mutationFn: async () => {
      if (!user) throw new Error("Not signed in");
      if (!name.trim()) throw new Error("Give the trip a name");
      const { data, error } = await supabase
        .from("trips")
        .insert({
          user_id: user.id,
          name: name.trim().slice(0, 120),
          destination: destination.trim().slice(0, 120) || null,
          start_date: startDate,
        })
        .select()
        .single();
      if (error) throw error;
      return data as Trip;
    },
    onSuccess: (trip) => {
      setName("");
      setDestination("");
      qc.invalidateQueries({ queryKey: ["trips"] });
      navigate({ to: "/trips/$tripId", params: { tripId: trip.id } });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (loading) return <AppShell><div className="pt-20 text-center text-sm text-ink/50">Loading…</div></AppShell>;

  if (!user) {
    return (
      <AppShell>
        <div className="pt-8">
          <div className="text-[11px] font-semibold tracking-[0.2em] text-brand uppercase">
            Travel claims, captured
          </div>
          <h1 className="mt-1 font-display text-4xl font-extrabold">Stop keying in expense bills</h1>
          <p className="mt-2 max-w-xl text-sm text-ink/55">
            Snap or upload every bill while you travel. TripRecon reads the vendor, date and amount, keeps
            the trip ledger updated until the trip ends, then exports a day-wise, bill-wise and vendor-wise
            claim PDF.
          </p>
          <Link
            to="/auth"
            className="mt-6 inline-block rounded-full bg-success px-5 py-3 text-sm font-bold text-success-foreground shadow-xl shadow-success/30 ring-2 ring-card/60 transition-colors hover:bg-success/90"
          >
            Start capturing
          </Link>

        </div>
      </AppShell>
    );
  }

  const all = expenses.data ?? [];
  const list = trips.data ?? [];
  const active = list.filter((t) => t.status === "active");
  const today = new Date().toISOString().slice(0, 10);
  const totals = currencyTotals(all, "INR");
  const todayTotals = currencyTotals(
    all.filter((e) => e.expense_date === today),
    "INR",
  );

  return (
    <AppShell>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold tracking-[0.2em] text-brand uppercase">
            {active.length} active {active.length === 1 ? "trip" : "trips"}
          </div>
          <h1 className="mt-1 font-display text-3xl font-extrabold">Your trips</h1>
          <div className="mt-1 text-sm text-ink/55">
            Auto-capturing from receipts &amp; screenshots — no manual entry
          </div>
        </div>
      </div>

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat
          label="Total captured"
          value={totals.length ? totals.map(([c, v]) => money(v.total, c)).join("  ·  ") : money(0)}
          sub={`+${
            todayTotals.length ? todayTotals.map(([c, v]) => money(v.total, c)).join(" · ") : money(0)
          } today`}
          tone="mint"
        />
        <Stat label="Bills captured" value={String(all.length)} sub={`${list.length} trips`} />
        <Stat label="Active trips" value={String(active.length)} sub="ledger updating" tone="peach" />
        <Stat
          label="Completed trips"
          value={String(list.length - active.length)}
          sub="claims exported"
          tone="accent"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Panel className="overflow-hidden lg:col-span-2">
          <div className="chk gloss-top mb-4 h-1.5 w-full rounded-full" />
          <div className="mb-4 flex items-center justify-between">
            <div className="font-display text-lg font-bold">Trip ledger</div>
            <div className="text-[11px] font-semibold text-ink/45">updates live till trip end</div>
          </div>

          {list.length === 0 ? (
            <p className="py-8 text-center text-sm text-ink/50">
              No trips yet — start one on the right and drop your first bill in.
            </p>
          ) : (
            <div className="space-y-3">
              {list.map((trip) => {
                const tripExpenses = all.filter((e) => e.trip_id === trip.id);
                const tripTotals = currencyTotals(tripExpenses, trip.currency);
                return (
                  <Link
                    key={trip.id}
                    to="/trips/$tripId"
                    params={{ tripId: trip.id }}
                    className="flex items-center gap-3 rounded-xl border border-brand/10 bg-card p-3"
                  >
                    <div className="chk grid size-10 place-items-center rounded-lg text-xs font-bold text-primary-foreground">
                      {trip.name.slice(0, 1).toUpperCase()}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="truncate text-sm font-bold">{trip.name}</span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                            trip.status === "active" ? "bg-mint/20 text-mint" : "bg-accent/20 text-accent"
                          }`}
                        >
                          {trip.status === "active" ? "Active" : "Closed"}
                        </span>
                      </div>
                      <div className="text-[11px] text-ink/50">
                        {trip.destination ? `${trip.destination} · ` : ""}
                        {prettyDate(trip.start_date)} · {tripExpenses.length} bills
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="font-display flex flex-wrap justify-end gap-x-2 font-bold">
                        {tripTotals.length ? (
                          tripTotals.map(([c, v]) => <span key={c}>{money(v.total, c)}</span>)
                        ) : (
                          <span>{money(0, trip.currency)}</span>
                        )}
                      </div>
                      <div className="text-[10px] text-ink/40">open ledger</div>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </Panel>

        <Panel>
          <div className="font-display text-lg font-bold">Start a trip</div>
          <div className="mb-4 text-[11px] text-ink/45">bills get filed against it automatically</div>
          <div className="space-y-3">
            <input
              value={name}
              maxLength={120}
              onChange={(e) => setName(e.target.value)}
              placeholder="Trip name, e.g. Bangalore client sprint"
              className="w-full rounded-xl border border-input bg-card px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-ring"
            />
            <input
              value={destination}
              maxLength={120}
              onChange={(e) => setDestination(e.target.value)}
              placeholder="Destination"
              className="w-full rounded-xl border border-input bg-card px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-ring"
            />
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full rounded-xl border border-input bg-card px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-ring"
            />
            <button
              onClick={() => createTrip.mutate()}
              disabled={createTrip.isPending}
              className="action-green-label w-full rounded-full border-2 border-success bg-card px-5 py-3 text-sm font-extrabold shadow-lg transition-colors hover:bg-success/10 disabled:bg-card disabled:opacity-100"
            >
              {createTrip.isPending ? "Creating…" : "+ New trip"}
            </button>

          </div>
        </Panel>
      </div>
    </AppShell>
  );
}

function Stat({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub: string;
  tone?: "mint" | "peach" | "accent";
}) {
  const toneClass = tone === "mint" ? "text-mint" : tone === "peach" ? "text-peach" : tone === "accent" ? "text-accent" : "";
  return (
    <div className="rounded-2xl border border-border bg-card/70 p-4 shadow-sm">
      <div className="text-[11px] font-semibold text-ink/50">{label}</div>
      <div className={`mt-1 font-display text-2xl font-extrabold ${toneClass}`}>{value}</div>
      <div className="mt-1 text-[11px] text-ink/45">{sub}</div>
    </div>
  );
}
