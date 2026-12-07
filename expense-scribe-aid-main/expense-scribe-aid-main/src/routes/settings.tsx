import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/hooks/use-auth";
import { AppShell, Panel } from "@/components/AppShell";
import { money, prettyDate } from "@/lib/format";
import { currencyTotals } from "@/lib/currency";
import { buildClaimPdf } from "@/lib/claim-pdf";
import { buildClaimWorkbook } from "@/lib/claim-xlsx";
import type { Expense, Trip } from "@/lib/types";

export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [
      { title: "Settings — clean up closed trips | TripRecon" },
      {
        name: "description",
        content:
          "Review closed TripRecon trips, pick the ones you no longer need and delete them along with their bills and receipt images.",
      },
      { property: "og:title", content: "Settings — clean up closed trips | TripRecon" },
      {
        property: "og:description",
        content: "Choose which closed trips to delete and which to retain in your TripRecon ledger.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
  }),
  component: Settings,
});

function formatBytes(bytes: number) {
  if (!bytes) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  let v = bytes;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v >= 10 || i === 0 ? Math.round(v) : v.toFixed(1)} ${units[i]}`;
}

function Settings() {
  const { user, loading } = useAuth();
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState<"pdf" | "xlsx" | null>(null);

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
      const { data, error } = await supabase.from("expenses").select("*");
      if (error) throw error;
      return data as Expense[];
    },
  });

  const storage = useQuery({
    queryKey: ["trip-storage", user?.id, (trips.data ?? []).map((t) => t.id).join(",")],
    enabled: !!user && !!trips.data?.length,
    queryFn: async () => {
      const sizes: Record<string, number> = {};
      for (const trip of trips.data ?? []) {
        let total = 0;
        let offset = 0;
        for (;;) {
          const { data, error } = await supabase.storage
            .from("receipts")
            .list(`${user!.id}/${trip.id}`, { limit: 100, offset });
          if (error) break;
          const files = data ?? [];
          for (const f of files) total += Number(f.metadata?.["size"] ?? 0);
          if (files.length < 100) break;
          offset += files.length;
        }
        sizes[trip.id] = total;
      }
      return sizes;
    },
  });

  const remove = useMutation({
    mutationFn: async (ids: string[]) => {
      if (!ids.length) throw new Error("Pick at least one closed trip to delete");
      const rows = (expenses.data ?? []).filter((e) => ids.includes(e.trip_id));
      const paths = rows.map((e) => e.receipt_path).filter((p): p is string => !!p);
      if (paths.length) await supabase.storage.from("receipts").remove(paths);
      const delExpenses = await supabase.from("expenses").delete().in("trip_id", ids);
      if (delExpenses.error) throw delExpenses.error;
      const delTrips = await supabase.from("trips").delete().in("id", ids);
      if (delTrips.error) throw delTrips.error;
      return ids.length;
    },
    onSuccess: (count) => {
      setSelected([]);
      setConfirming(false);
      qc.invalidateQueries({ queryKey: ["trips"] });
      qc.invalidateQueries({ queryKey: ["all-expenses"] });
      toast.success(`${count} closed ${count === 1 ? "trip" : "trips"} deleted`);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  async function download(kind: "pdf" | "xlsx") {
    const picked = (trips.data ?? []).filter((t) => selected.includes(t.id));
    if (!picked.length) {
      toast.error("Pick at least one closed trip to download");
      return;
    }
    setBusy(kind);
    try {
      for (const trip of picked) {
        const rows = (expenses.data ?? []).filter((e) => e.trip_id === trip.id);
        const dates = rows.map((e) => e.expense_date).sort();
        const from = trip.start_date || dates[0] || trip.start_date;
        const to = trip.end_date || dates[dates.length - 1] || from;
        if (kind === "pdf") buildClaimPdf(trip, rows, { from, to });
        else buildClaimWorkbook(trip, rows, { from, to });
        await new Promise((r) => setTimeout(r, 300));
      }
      toast.success(`Downloaded ${picked.length} ${picked.length === 1 ? "trip" : "trips"}`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Download failed");
    } finally {
      setBusy(null);
    }
  }

  if (loading)
    return (
      <AppShell>
        <div className="pt-20 text-center text-sm text-ink/50">Loading…</div>
      </AppShell>
    );

  if (!user)
    return (
      <AppShell>
        <div className="pt-16 text-center">
          <h1 className="font-display text-2xl font-extrabold">Settings</h1>
          <p className="mt-2 text-sm text-ink/55">Sign in to manage your trips.</p>
          <Link
            to="/auth"
            className="mt-6 inline-block rounded-full bg-success px-5 py-3 text-sm font-bold text-success-foreground shadow-xl"
          >
            Sign in
          </Link>
        </div>
      </AppShell>
    );

  const all = expenses.data ?? [];
  const closed = (trips.data ?? []).filter((t) => t.status !== "active");
  const sizes = storage.data ?? {};
  const closedBytes = closed.reduce((s, t) => s + (sizes[t.id] ?? 0), 0);
  const toggle = (id: string) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  return (
    <AppShell>
      <div className="mb-6">
        <div className="text-[11px] font-semibold tracking-[0.2em] text-brand uppercase">Settings</div>
        <h1 className="mt-1 font-display text-3xl font-extrabold">Manage closed trips</h1>
        <div className="mt-1 text-sm text-ink/55">
          Pick the closed trips you no longer need. Active trips can&apos;t be deleted here.
        </div>
      </div>

      <Panel>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="font-display text-lg font-bold">
              Closed trips <span className="text-ink/40">({closed.length})</span>
            </div>
            <div className="text-[11px] text-ink/50">
              {storage.isLoading
                ? "Measuring stored bill images…"
                : `${formatBytes(closedBytes)} of bill images stored across closed trips`}
            </div>
          </div>
          {closed.length > 0 && (
            <div className="flex items-center gap-2">
              <button
                onClick={() => setSelected(selected.length === closed.length ? [] : closed.map((t) => t.id))}
                className="rounded-full border border-border bg-card px-3 py-1.5 text-[11px] font-semibold text-ink/60"
              >
                {selected.length === closed.length ? "Clear all" : "Select all"}
              </button>
              <span className="text-[11px] text-ink/45">{selected.length} selected</span>
            </div>
          )}
        </div>

        {closed.length === 0 ? (
          <p className="py-8 text-center text-sm text-ink/50">
            No closed trips yet — end a trip to see it listed here.
          </p>
        ) : (
          <div className="space-y-3">
            {closed.map((trip) => {
              const rows = all.filter((e) => e.trip_id === trip.id);
              const totals = currencyTotals(rows, trip.currency);
              const checked = selected.includes(trip.id);
              return (
                <label
                  key={trip.id}
                  className={`flex cursor-pointer items-center gap-3 rounded-xl border p-3 transition-colors ${
                    checked ? "border-destructive/50 bg-destructive/5" : "border-brand/10 bg-card"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggle(trip.id)}
                    className="size-4 accent-current"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-sm font-bold">{trip.name}</div>
                    <div className="text-[11px] text-ink/50">
                      {trip.destination ? `${trip.destination} · ` : ""}
                      {prettyDate(trip.start_date)}
                      {trip.end_date ? ` → ${prettyDate(trip.end_date)}` : ""} · {rows.length} bills ·{" "}
                      {storage.isLoading ? "measuring storage…" : `${formatBytes(sizes[trip.id] ?? 0)} stored`}
                    </div>
                  </div>
                  <div className="font-display flex flex-wrap justify-end gap-x-2 text-sm font-bold">
                    {totals.length ? (
                      totals.map(([c, v]) => <span key={c}>{money(v.total, c)}</span>)
                    ) : (
                      <span>{money(0, trip.currency)}</span>
                    )}
                  </div>
                </label>
              );
            })}

            <div className="flex flex-wrap gap-2 pt-2">
              <button
                onClick={() => download("pdf")}
                disabled={busy !== null}
                className="rounded-full border-2 border-success bg-card px-5 py-3 text-sm font-extrabold text-success transition-colors hover:bg-success/10 disabled:opacity-70"
              >
                {busy === "pdf" ? "Preparing…" : "Download PDF reports"}
              </button>
              <button
                onClick={() => download("xlsx")}
                disabled={busy !== null}
                className="rounded-full border-2 border-success bg-card px-5 py-3 text-sm font-extrabold text-success transition-colors hover:bg-success/10 disabled:opacity-70"
              >
                {busy === "xlsx" ? "Preparing…" : "Download Excel files"}
              </button>
            </div>

            <div className="pt-2">
              {confirming ? (
                <div className="rounded-xl border border-destructive/40 bg-destructive/5 p-4">
                  <div className="text-sm font-bold">
                    Delete {selected.length} closed {selected.length === 1 ? "trip" : "trips"}?
                  </div>
                  <div className="mt-1 text-[11px] text-ink/55">
                    Their bills and receipt images are removed too. This can&apos;t be undone.
                  </div>
                  <div className="mt-3 flex gap-2">
                    <button
                      onClick={() => remove.mutate(selected)}
                      disabled={remove.isPending}
                      className="rounded-full bg-destructive px-4 py-2 text-xs font-extrabold text-destructive-foreground shadow-lg disabled:opacity-70"
                    >
                      {remove.isPending ? "Deleting…" : "Yes, delete"}
                    </button>
                    <button
                      onClick={() => setConfirming(false)}
                      className="rounded-full border border-border bg-card px-4 py-2 text-xs font-bold text-ink/60"
                    >
                      Keep them
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  onClick={() =>
                    selected.length
                      ? setConfirming(true)
                      : toast.error("Pick at least one closed trip to delete")
                  }
                  className="rounded-full border-2 border-destructive bg-card px-5 py-3 text-sm font-extrabold text-destructive transition-colors hover:bg-destructive/10"
                >
                  Delete selected trips
                </button>
              )}
            </div>
          </div>
        )}
      </Panel>
    </AppShell>
  );
}
