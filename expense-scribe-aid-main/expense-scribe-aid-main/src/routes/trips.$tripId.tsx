import { canonicalCity } from "@/lib/city";
import { vendorGrouper } from "@/lib/vendor";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useServerFn } from "@tanstack/react-start";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/hooks/use-auth";
import { AppShell, Panel } from "@/components/AppShell";
import { ScrollFeed } from "@/components/ScrollFeed";
import { extractReceipt } from "@/lib/receipt.functions";
import { CATEGORIES, type Expense, type Trip } from "@/lib/types";
import { buildClaimPdf } from "@/lib/claim-pdf";
import { buildClaimWorkbook } from "@/lib/claim-xlsx";
import { fetchInvoices } from "@/lib/receipt-images";
import { dayName, money, prettyDate, shortDate } from "@/lib/format";
import { currencyTotals } from "@/lib/currency";
import { queueExpense } from "@/lib/offline-queue";
import { isNetworkError, syncQueuedExpenses } from "@/lib/offline-sync";
import { useOnlineStatus, usePendingCount } from "@/hooks/use-offline";

export const Route = createFileRoute("/trips/$tripId")({
  head: () => ({
    meta: [
      { title: "Trip ledger — TripRecon" },
      {
        name: "description",
        content:
          "Live trip ledger: captured receipts grouped day-wise with vendor and category totals, ready to export as a reimbursement claim PDF.",
      },
      { property: "og:title", content: "Trip ledger — TripRecon" },
      {
        property: "og:description",
        content: "Every captured bill for this trip, summarised day-wise, bill-wise and vendor-wise.",
      },
    ],
  }),
  component: TripPage,
});

type Draft = {
  vendor: string;
  expense_date: string;
  amount: string;
  currency: string;
  category: string;
  bill_number: string;
  payment_method: string;
  city: string;
  country: string;
  address: string;
  latitude: number | null;
  longitude: number | null;
  captured_via: "camera" | "upload";
  raw_text: string;
  needsScan: boolean;
  file: File;
  previewUrl: string;
};

function TripPage() {
  const { tripId } = Route.useParams();
  const { user, loading } = useAuth();
  const qc = useQueryClient();
  const extract = useServerFn(extractReceipt);
  const fileRef = useRef<HTMLInputElement>(null);
  const uploadRef = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [scanning, setScanning] = useState(false);
  const online = useOnlineStatus();
  const pending = usePendingCount(tripId);
  const [syncing, setSyncing] = useState(false);
  const [tab, setTab] = useState<
    "day" | "vendor" | "category" | "currency" | "city" | "country"
  >("day");

  const trip = useQuery({
    queryKey: ["trip", tripId],
    enabled: !!user,
    queryFn: async () => {
      const { data, error } = await supabase.from("trips").select("*").eq("id", tripId).maybeSingle();
      if (error) throw error;
      return data as Trip | null;
    },
  });

  const expenses = useQuery({
    queryKey: ["expenses", tripId],
    enabled: !!user,
    queryFn: async () => {
      const { data, error } = await supabase
        .from("expenses")
        .select("*")
        .eq("trip_id", tripId)
        .order("expense_date", { ascending: false })
        .order("created_at", { ascending: false });
      if (error) throw error;
      return data as Expense[];
    },
  });

  const [preview, setPreview] = useState<Expense | null>(null);
  const rows = useMemo(() => expenses.data ?? [], [expenses.data]);
  const currency = trip.data?.currency ?? "INR";
  const totalsByCurrency = useMemo(() => currencyTotals(rows, currency), [rows, currency]);

  const byDay = useMemo(
    () =>
      summarise(rows, (e) => e.expense_date).sort((a, b) => b[0].localeCompare(a[0])),
    [rows],
  );
  const byVendor = useMemo(() => summarise(rows, vendorGrouper(rows)), [rows]);
  const byCategory = useMemo(() => summarise(rows, (e) => e.category), [rows]);
  const byCurrency = useMemo(
    () => summarise(rows, (e) => e.currency || currency),
    [rows, currency],
  );
  const byCity = useMemo(() => summarise(rows, (e) => canonicalCity(e.city, e.address) || "City not captured"), [rows]);
  const byCountry = useMemo(
    () => summarise(rows, (e) => e.country || "Country not captured"),
    [rows],
  );

  const today = new Date().toISOString().slice(0, 10);
  const tripStart = trip.data?.start_date ?? today;
  const rangeMax = trip.data?.end_date ?? today;
  const [from, setFrom] = useState<string>("");
  const [to, setTo] = useState<string>("");
  const rangeFrom = from || tripStart;
  const rangeTo = to || rangeMax;
  const rangeRows = useMemo(
    () => rows.filter((r) => r.expense_date >= rangeFrom && r.expense_date <= rangeTo),
    [rows, rangeFrom, rangeTo],
  );
  const rangeTotals = useMemo(() => currencyTotals(rangeRows, currency), [rangeRows, currency]);
  const [bundling, setBundling] = useState(false);

  async function exportWithInvoices() {
    if (!trip.data) return;
    setBundling(true);
    try {
      const invoices = await fetchInvoices(rangeRows);
      buildClaimPdf(trip.data, rangeRows, { from: rangeFrom, to: rangeTo, invoices });
      if (invoices.length < rangeRows.length) {
        toast.message(`${invoices.length} of ${rangeRows.length} invoice images attached`);
      }
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Could not attach invoices");
    } finally {
      setBundling(false);
    }
  }



  async function runSync(quiet = false) {
    if (!user || syncing) return;
    setSyncing(true);
    try {
      const { synced, failed } = await syncQueuedExpenses(user.id, extract);
      if (synced) {
        qc.invalidateQueries({ queryKey: ["expenses", tripId] });
        toast.success(`${synced} offline ${synced === 1 ? "bill" : "bills"} filed into the ledger`);
      } else if (!quiet && !failed) {
        toast.message("Nothing waiting to sync");
      }
      if (failed) toast.error(`${failed} offline ${failed === 1 ? "bill" : "bills"} could not be filed yet`);
    } finally {
      setSyncing(false);
    }
  }

  useEffect(() => {
    if (online && user && pending > 0 && !syncing) void runSync(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [online, user?.id, pending]);

  async function currentPosition(): Promise<{ lat: number; lon: number } | null> {
    if (typeof navigator === "undefined" || !navigator.geolocation) return null;
    return new Promise((resolve) => {
      navigator.geolocation.getCurrentPosition(
        (pos) => resolve({ lat: pos.coords.latitude, lon: pos.coords.longitude }),
        () => resolve(null),
        { enableHighAccuracy: true, timeout: 8000, maximumAge: 60_000 },
      );
    });
  }

  async function onFile(original: File, source: "camera" | "upload") {
    if (original.size > 15 * 1024 * 1024) {
      toast.error("File is larger than 15MB.");
      return;
    }
    let file = original;
    if (file.type === "application/pdf") {
      try {
        file = await pdfToImageFile(file);
      } catch {
        toast.error("Could not read this PDF. Try a clearer file or a photo instead.");
        return;
      }
    }
    if (!file.type.startsWith("image/")) {
      toast.error("Upload a receipt image, screenshot or PDF.");
      return;
    }
    const coordsPromise = source === "camera" ? currentPosition() : Promise.resolve(null);

    function offlineDraft(coords: { lat: number; lon: number } | null) {
      setDraft({
        vendor: "",
        expense_date: new Date().toISOString().slice(0, 10),
        amount: "",
        currency,
        category: "Misc",
        bill_number: "",
        payment_method: "",
        city: "",
        country: "",
        address: "",
        latitude: coords?.lat ?? null,
        longitude: coords?.lon ?? null,
        captured_via: source,
        raw_text: "",
        needsScan: true,
        file,
        previewUrl: URL.createObjectURL(file),
      });
      toast.message(
        "No connection — fill in what you can. The bill stays on this device and is read automatically once you're back online.",
      );
    }

    if (!online) {
      offlineDraft(await coordsPromise);
      return;
    }

    setScanning(true);
    try {
      const base64 = await toBase64(file);
      const coords = await coordsPromise;
      let result;
      try {
        result = await extract({ data: { imageBase64: base64, mimeType: file.type } });
      } catch (err) {
        if (isNetworkError(err)) {
          offlineDraft(coords);
          return;
        }
        throw err;
      }
      if (source === "camera" && !coords) {
        toast.message("Location unavailable — allow location access to stamp GPS coordinates.");
      }
      setDraft({
        vendor: result.vendor,
        expense_date: saneBillDate(result.expense_date),
        amount: String(result.amount),
        currency: result.currency || currency,
        category: result.category,
        bill_number: result.bill_number ?? "",
        payment_method: result.payment_method ?? "",
        city: canonicalCity(result.city, result.address) || (result.city ?? ""),
        country: result.country ?? "",
        address: result.address ?? "",
        latitude: coords?.lat ?? null,
        longitude: coords?.lon ?? null,
        captured_via: source,
        raw_text: result.raw_text,
        needsScan: false,
        file,
        previewUrl: URL.createObjectURL(file),
      });
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Receipt scan failed");
    } finally {
      setScanning(false);
    }
  }

  const save = useMutation({
    mutationFn: async () => {
      if (!draft || !user) throw new Error("Nothing to save");

      const d = draft;
      const u = user;
      async function queueIt() {
        await queueExpense({
          id: crypto.randomUUID(),
          userId: u.id,
          tripId,
          vendor: d.vendor.trim().slice(0, 120) || "Unknown vendor",
          expense_date: d.expense_date,
          amount: Number(d.amount) || 0,
          currency: d.currency || currency,
          category: d.category,
          bill_number: d.bill_number.trim().slice(0, 60) || null,
          payment_method: d.payment_method.trim().slice(0, 60) || null,
          city: (canonicalCity(d.city, d.address) || d.city.trim()).slice(0, 80) || null,
          country: d.country.trim().slice(0, 80) || null,
          address: d.address.trim().slice(0, 300) || null,
          latitude: d.latitude,
          longitude: d.longitude,
          captured_via: d.captured_via,
          raw_text: d.raw_text,
          needsScan: d.needsScan,
          fileName: d.file.name,
          fileType: d.file.type,
          blob: d.file,
          createdAt: Date.now(),
        });
        return "queued" as const;
      }

      if (!online || d.needsScan) return queueIt();

      try {
        const ext = d.file.name.split(".").pop() ?? "jpg";
        const path = `${u.id}/${tripId}/${crypto.randomUUID()}.${ext}`;
        const { error: upErr } = await supabase.storage
          .from("receipts")
          .upload(path, d.file, { contentType: d.file.type });
        if (upErr) throw upErr;

        const { error } = await supabase.from("expenses").insert({
          user_id: u.id,
          trip_id: tripId,
          vendor: d.vendor.trim().slice(0, 120) || "Unknown vendor",
          expense_date: d.expense_date,
          amount: Number(d.amount) || 0,
          currency: d.currency,
          category: d.category,
          bill_number: d.bill_number.trim().slice(0, 60) || null,
          payment_method: d.payment_method.trim().slice(0, 60) || null,
          raw_text: d.raw_text.slice(0, 8000),
          city: (canonicalCity(d.city, d.address) || d.city.trim()).slice(0, 80) || null,
          country: d.country.trim().slice(0, 80) || null,
          address: d.address.trim().slice(0, 300) || null,
          latitude: d.latitude,
          longitude: d.longitude,
          captured_via: d.captured_via,
          receipt_path: path,
        });
        if (error) throw error;
        return "saved" as const;
      } catch (err) {
        if (isNetworkError(err)) return queueIt();
        throw err;
      }
    },
    onSuccess: (mode) => {
      setDraft(null);
      qc.invalidateQueries({ queryKey: ["expenses", tripId] });
      toast.success(
        mode === "queued"
          ? "Saved offline — it will be filed automatically when you're back online"
          : "Bill filed into the ledger",
      );
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const remove = useMutation({
    mutationFn: async (id: string) => {
      const { error } = await supabase.from("expenses").delete().eq("id", id);
      if (error) throw error;
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["expenses", tripId] }),
    onError: (e: Error) => toast.error(e.message),
  });

  const closeTrip = useMutation({
    mutationFn: async () => {
      const { error } = await supabase
        .from("trips")
        .update({ status: "completed", end_date: new Date().toISOString().slice(0, 10) })
        .eq("id", tripId);
      if (error) throw error;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["trip", tripId] });
      toast.success("Trip closed — export your claim PDF");
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (loading || trip.isLoading) {
    return <AppShell><div className="pt-20 text-center text-sm text-ink/50">Loading…</div></AppShell>;
  }
  if (!user) {
    return (
      <AppShell>
        <div className="pt-20 text-center text-sm text-ink/60">
          <Link to="/auth" className="font-bold text-brand">Sign in</Link> to open this trip ledger.
        </div>
      </AppShell>
    );
  }
  if (!trip.data) {
    return <AppShell><div className="pt-20 text-center text-sm text-ink/60">Trip not found.</div></AppShell>;
  }

  const t = trip.data;
  const feedByDay = (() => {
    const days = new Map<string, Expense[]>();
    for (const expense of rows) {
      const feedDate = saneBillDate(expense.expense_date);
      const dayRows = days.get(feedDate) ?? [];
      dayRows.push(expense);
      days.set(feedDate, dayRows);
    }
    return [...days.entries()].sort(([dateA], [dateB]) => dateB.localeCompare(dateA));
  })();
  const summaryRows =
    tab === "day"
      ? byDay
      : tab === "vendor"
        ? byVendor
        : tab === "category"
          ? byCategory
          : tab === "currency"
            ? byCurrency
            : tab === "city"
              ? byCity
              : byCountry;
  const max = Math.max(1, ...summaryRows.map(([, v]) => v.total));

  return (
    <AppShell>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[11px] font-semibold tracking-[0.2em] text-brand uppercase">
            {t.status === "active" ? "Active trip" : "Closed trip"} · {prettyDate(t.start_date)}
            {t.end_date ? ` – ${prettyDate(t.end_date)}` : ""}
          </div>
          <h1 className="mt-1 font-display text-3xl font-extrabold">{t.name}</h1>
          <div className="mt-1 text-sm text-ink/55">
            {t.destination ? `${t.destination} · ` : ""}Auto-capturing from receipts &amp; screenshots — no
            manual entry
          </div>
        </div>
        <div className="flex gap-2">
          {t.status === "active" && (
            <button
              onClick={() => closeTrip.mutate()}
              className="rounded-full bg-card/70 px-4 py-3 text-sm font-bold text-ink/60"
            >
              End trip
            </button>
          )}
          <button
            onClick={() => uploadRef.current?.click()}
            className="rounded-full bg-card/70 px-4 py-3 text-sm font-bold text-ink/60"
          >
            Upload bill
          </button>
          <button
            onClick={() => fileRef.current?.click()}
            className="btn-shine rounded-full px-5 py-3 text-sm font-bold text-primary-foreground shadow-xl shadow-accent/30 ring-2 ring-card/60"
          >
            + New Expense Scan
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            capture="environment"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void onFile(f, "camera");
            }}
          />
          <input
            ref={uploadRef}
            type="file"
            accept="image/*,application/pdf"
            hidden
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void onFile(f, "upload");
            }}
          />
        </div>
      </div>

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat
          label="Total claimed"
          value={
            totalsByCurrency.length
              ? totalsByCurrency.map(([c, v]) => money(v.total, c)).join("  ·  ")
              : money(0, currency)
          }
          sub={
            totalsByCurrency.length > 1
              ? `${rows.length} bills · ${totalsByCurrency.length} currencies (kept separate)`
              : `${rows.length} bills`
          }
        />
        <Stat
          label="Days with spend"
          value={String(byDay.length)}
          sub={byDay[0] ? `latest ${shortDate(byDay[0][0])}` : "no bills yet"}
        />
        <Stat
          label="Vendors"
          value={String(byVendor.length)}
          sub={byVendor[0] ? `top ${byVendor[0][0]}` : "—"}
          tone="peach"
        />
        <Stat
          label="Top category"
          value={byCategory[0]?.[0] ?? "—"}
          sub={byCategory[0] ? money(byCategory[0][1].total, currency) : "—"}
          tone="accent"
        />
      </div>

      {(!online || pending > 0) && (
        <div className="mb-6 flex flex-wrap items-center gap-3 rounded-2xl border border-peach/40 bg-peach/10 px-4 py-3">
          <span className={`size-2.5 rounded-full ${online ? "bg-mint" : "bg-peach"} animate-pulse`} />
          <span className="text-sm font-bold">
            {online ? "Back online" : "Offline mode"}
          </span>
          <span className="text-sm text-ink/60">
            {online
              ? `${pending} bill${pending === 1 ? "" : "s"} waiting to be filed`
              : "New bills are saved on this device and filed automatically when you reconnect."}
          </span>
          {online && pending > 0 && (
            <button
              onClick={() => void runSync()}
              disabled={syncing}
              className="ml-auto rounded-full border-2 border-success bg-card px-4 py-1.5 text-[11px] font-extrabold text-success transition-colors hover:bg-success/10 disabled:opacity-60"
            >
              {syncing ? "Syncing…" : "Sync now"}
            </button>
          )}
        </div>
      )}

      {(scanning || draft) && (
        <Panel className="mb-6">
          {scanning ? (
            <div className="flex items-center gap-3">
              <span className="size-2.5 animate-pulse rounded-full bg-peach" />
              <span className="text-sm font-bold">Reading the bill…</span>
              <span className="text-sm text-ink/50">capturing vendor, date, amount and bill number</span>
            </div>
          ) : draft ? (
            <div className="grid gap-5 md:grid-cols-[7rem_1fr]">
              <img
                src={draft.previewUrl}
                alt="Captured receipt preview"
                className="h-40 w-28 rounded-xl border border-border object-cover"
              />
              <div>
                <div className="mb-3 flex items-center justify-between">
                  <div className="font-display text-lg font-bold">Extracted — check &amp; file</div>
                  <button onClick={() => setDraft(null)} className="text-xs font-semibold text-ink/45">
                    Discard
                  </button>
                </div>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  <Field label="Vendor" value={draft.vendor} onChange={(v) => setDraft({ ...draft, vendor: v })} />
                  <Field
                    label="Date"
                    type="date"
                    value={draft.expense_date}
                    onChange={(v) => setDraft({ ...draft, expense_date: v })}
                  />
                  <Field
                    label="Amount"
                    type="number"
                    value={draft.amount}
                    onChange={(v) => setDraft({ ...draft, amount: v })}
                  />
                  <Field
                    label="Currency"
                    value={draft.currency}
                    onChange={(v) => setDraft({ ...draft, currency: v.toUpperCase().slice(0, 3) })}
                  />
                  <label className="block">
                    <span className="text-[11px] font-semibold text-ink/50">Category</span>
                    <select
                      value={draft.category}
                      onChange={(e) => setDraft({ ...draft, category: e.target.value })}
                      className="mt-1 w-full rounded-xl border border-input bg-card px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-ring"
                    >
                      {[...new Set([draft.category, ...CATEGORIES])].map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </label>
                  <Field
                    label="Bill number"
                    value={draft.bill_number}
                    onChange={(v) => setDraft({ ...draft, bill_number: v })}
                  />
                  <Field
                    label="Paid by"
                    value={draft.payment_method}
                    onChange={(v) => setDraft({ ...draft, payment_method: v })}
                  />
                  <Field label="City" value={draft.city} onChange={(v) => setDraft({ ...draft, city: v })} />
                  <Field
                    label="Country"
                    value={draft.country}
                    onChange={(v) => setDraft({ ...draft, country: v })}
                  />
                  <Field
                    label="Address"
                    value={draft.address}
                    onChange={(v) => setDraft({ ...draft, address: v })}
                  />
                </div>
                <div className="mt-3 text-[11px] text-ink/45">
                  {draft.captured_via === "camera" ? "Camera capture" : "Uploaded image"}
                  {draft.latitude != null && draft.longitude != null
                    ? ` · GPS ${draft.latitude.toFixed(5)}, ${draft.longitude.toFixed(5)}`
                    : draft.captured_via === "camera"
                      ? " · GPS not available"
                      : ""}
                </div>
                <button
                  onClick={() => save.mutate()}
                  disabled={save.isPending}
                  className="action-green-label mt-4 rounded-full border-2 border-success bg-card px-5 py-3 text-sm font-extrabold shadow-lg transition-colors hover:bg-success/10 disabled:bg-card disabled:opacity-100"
                >
                  {save.isPending ? "Filing…" : "Add to ledger"}
                </button>
              </div>
            </div>
          ) : null}
        </Panel>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <Panel className="overflow-hidden lg:col-span-2">
          <div className="chk gloss-top mb-4 h-1.5 w-full rounded-full" />
          <div className="mb-4 flex items-center justify-between">
            <div className="font-display text-lg font-bold">Daily capture feed</div>
            <div className="text-[11px] font-semibold text-ink/45">updates live till trip end</div>
          </div>

          {rows.length === 0 ? (
            <p className="py-10 text-center text-sm text-ink/50">
              No bills yet — hit “New Expense Scan” and drop a receipt screenshot in.
            </p>
          ) : (
            <>
              <ScrollFeed>
              {feedByDay.map(([day, dayRows]) => (
                <div key={day}>
                  <div className="mb-2 flex items-center justify-between px-1">
                    <span className="text-[11px] font-bold tracking-[0.14em] text-ink/45 uppercase">
                      {dayName(day)} · {shortDate(day)}
                    </span>
                    <span className="font-display flex flex-wrap justify-end gap-x-2 text-sm font-bold">
                      {currencyTotals(
                        dayRows,
                        currency,
                      ).map(([c, v]) => (
                        <span key={c}>{money(v.total, c)}</span>
                      ))}
                    </span>
                  </div>
                  <div className="space-y-3">
                    {dayRows.map((e) => (
                        <div
                          key={e.id}
                          className="flex items-center gap-3 rounded-xl border border-brand/10 bg-card p-3"
                        >
                          <div className="chk grid size-10 place-items-center rounded-lg text-xs font-bold text-primary-foreground">
                            {e.category.slice(0, 1)}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <span className="truncate text-sm font-bold">{e.vendor}</span>
                              <span className="rounded-full bg-mint/20 px-2 py-0.5 text-[10px] font-bold text-mint">
                                {e.category}
                              </span>
                            </div>
                            <div className="text-[11px] text-ink/50">
                              {shortDate(saneBillDate(e.expense_date))} · bill {e.bill_number ?? "—"}
                              {e.payment_method ? ` · ${e.payment_method}` : ""}
                              {e.city || e.country
                                ? ` · ${[e.city, e.country].filter(Boolean).join(", ")}`
                                : ""}
                              {e.latitude != null && e.longitude != null ? " · 📍" : ""}
                            </div>
                          </div>
                          {e.receipt_path && (
                            <button
                              onClick={() => setPreview(e)}
                              className="shrink-0 rounded-full border-2 border-success bg-card px-3 py-1.5 text-[11px] font-extrabold text-success transition-colors hover:bg-success/10"
                            >
                              Preview
                            </button>
                          )}
                          <div className="text-right">
                            <div className="font-display font-bold">
                              {money(Number(e.amount), e.currency || currency)}
                            </div>
                            <button
                              onClick={() => remove.mutate(e.id)}
                              className="text-[10px] text-ink/40"
                            >
                              remove
                            </button>
                          </div>
                        </div>
                      ))}
                  </div>
                </div>
              ))}
              </ScrollFeed>
              {rows.length > 3 && (
                <div className="mt-3 flex items-center justify-center gap-1.5 text-[11px] font-extrabold tracking-wide text-success">
                  <span aria-hidden>↓</span>
                  scroll for {rows.length - 3} more {rows.length - 3 === 1 ? "bill" : "bills"}
                </div>
              )}
            </>
          )}
        </Panel>

        <Panel>
          <div className="font-display text-lg font-bold">Trip summary</div>
          <div className="mb-4 text-[11px] text-ink/45">
            day · vendor · category · currency · city · country breakdown
          </div>

          <div className="mb-4 flex flex-wrap gap-1 text-[11px] font-bold">
            {(["day", "vendor", "category", "currency", "city", "country"] as const).map((k) => (
              <button
                key={k}
                onClick={() => setTab(k)}
                className={`rounded-full px-3 py-1.5 ${
                  tab === k ? "chk text-primary-foreground" : "bg-card/70 text-ink/60"
                }`}
              >
                {SUMMARY_TAB_LABELS[k]}
              </button>
            ))}
          </div>

          {summaryRows.length === 0 ? (
            <p className="text-sm text-ink/50">Nothing captured yet.</p>
          ) : summaryRows.length > 4 ? (
            <>
              <ScrollFeed maxHeight={150} contentClass="space-y-2.5">
                <DaySummaryList rows={summaryRows} max={max} currency={currency} tab={tab} />
              </ScrollFeed>
              <div className="mt-2 text-[11px] text-ink/45">
                <span aria-hidden>↓</span>
                scroll for {summaryRows.length - 4} more {SUMMARY_SCROLL_LABELS[tab]}
              </div>
            </>
          ) : (
            <div className="space-y-2.5 text-sm">
              <DaySummaryList rows={summaryRows} max={max} currency={currency} tab={tab} />
            </div>
          )}

          <div className="mt-5 rounded-2xl border border-border bg-card/70 p-4">
            <div className="text-[11px] font-bold tracking-[0.14em] text-ink/50 uppercase">
              Export claim
            </div>
            <div className="mt-1 text-[11px] text-ink/45">
              pick a range within the trip · {prettyDate(t.start_date)} –{" "}
              {t.end_date ? prettyDate(t.end_date) : "ongoing"}
            </div>
            <div className="mt-3 grid grid-cols-2 gap-2">
              <Field
                label="From"
                type="date"
                value={rangeFrom}
                min={t.start_date}
                max={rangeMax}
                onChange={setFrom}
              />
              <Field
                label="To"
                type="date"
                value={rangeTo}
                min={t.start_date}
                max={rangeMax}
                onChange={setTo}
              />
            </div>
            <div className="mt-2 text-[11px] text-ink/45">
              {rangeRows.length} bills ·{" "}
              {rangeTotals.length
                ? rangeTotals.map(([c, v]) => money(v.total, c)).join(" · ")
                : money(0, currency)}{" "}
              in range
            </div>

            <button
              onClick={() => buildClaimPdf(t, rangeRows, { from: rangeFrom, to: rangeTo })}
              disabled={rangeRows.length === 0}
              className="mt-3 w-full rounded-full border border-brand/25 bg-card px-5 py-3 text-sm font-bold text-brand shadow-lg disabled:opacity-50"
            >
              Download PDF report
            </button>
            <button
              onClick={() => void exportWithInvoices()}
              disabled={rangeRows.length === 0 || bundling}
              className="mt-2 w-full rounded-full border border-brand/25 bg-card px-5 py-3 text-sm font-bold text-brand disabled:opacity-50"
            >
              {bundling ? "Attaching invoices…" : "Download PDF + invoice images"}
            </button>
            <button
              onClick={() => buildClaimWorkbook(t, rangeRows, { from: rangeFrom, to: rangeTo })}
              disabled={rangeRows.length === 0}
              className="mt-2 w-full rounded-full border border-mint/40 bg-card px-5 py-3 text-sm font-bold text-mint disabled:opacity-50"
            >
              Download Excel (all details)
            </button>
          </div>

        </Panel>
      </div>

      {preview && <ReceiptPreview expense={preview} onClose={() => setPreview(null)} />}
    </AppShell>
  );
}

const SUMMARY_TAB_LABELS = {
  day: "Day-wise",
  vendor: "Vendor-wise",
  category: "Category-wise",
  currency: "Currency-wise",
  city: "City-wise",
  country: "Country-wise",
} as const;

const SUMMARY_SCROLL_LABELS = {
  day: "dates",
  vendor: "vendors",
  category: "categories",
  currency: "currencies",
  city: "cities",
  country: "countries",
} as const;

function DaySummaryList({
  rows,
  max,
  currency,
  tab,
}: {
  rows: [string, { total: number; count: number; rows: Expense[] }][];
  max: number;
  currency: string;
  tab: "day" | "vendor" | "category" | "currency" | "city" | "country";
}) {
  return (
    <>
      {rows.map(([key, v]) => (
        <div key={key}>
          <div className="flex items-center justify-between">
            <span className="truncate font-medium text-ink/60">
              {tab === "day" ? prettyDate(key) : key}
            </span>
            <span className="flex flex-wrap justify-end gap-x-2 font-bold">
              {currencyTotals(v.rows, currency).map(([c, cv]) => (
                <span key={c}>{money(cv.total, c)}</span>
              ))}
            </span>
          </div>
          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-ink/10">
            <div className="chk h-full rounded-full" style={{ width: `${(v.total / max) * 100}%` }} />
          </div>
        </div>
      ))}
    </>
  );
}

function summarise(rows: Expense[], key: (e: Expense) => string) {
  const map = new Map<string, { total: number; count: number; rows: Expense[] }>();
  for (const e of rows) {
    const k = key(e);
    const prev = map.get(k) ?? { total: 0, count: 0, rows: [] as Expense[] };
    map.set(k, { total: prev.total + Number(e.amount), count: prev.count + 1, rows: [...prev.rows, e] });
  }
  return [...map.entries()].sort((a, b) => b[1].total - a[1].total);
}



/** Renders the first page of a PDF bill to a JPEG image so it scans, previews and exports like a photo. */
async function pdfToImageFile(pdf: File): Promise<File> {
  const pdfjs = await import("pdfjs-dist");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL(
    "pdfjs-dist/build/pdf.worker.min.mjs",
    import.meta.url,
  ).toString();
  const task = pdfjs.getDocument({ data: await pdf.arrayBuffer() });
  const doc = await task.promise;
  try {
    const page = await doc.getPage(1);
    const viewport = page.getViewport({ scale: 2 });
    const canvas = document.createElement("canvas");
    canvas.width = viewport.width;
    canvas.height = viewport.height;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("no canvas");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    await page.render({ canvas, canvasContext: ctx, viewport }).promise;
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.92),
    );
    if (!blob) throw new Error("render failed");
    const name = pdf.name.replace(/\.pdf$/i, "") || "bill";
    return new File([blob], `${name}.jpg`, { type: "image/jpeg" });
  } finally {
    void task.destroy();
  }
}

async function toBase64(file: File) {
  const buf = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let i = 0; i < buf.length; i += 8192) {
    binary += String.fromCharCode(...buf.subarray(i, i + 8192));
  }
  return btoa(binary);
}

function Field({
  label,
  value,
  onChange,
  type = "text",
  min,
  max,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  min?: string;
  max?: string;
}) {
  return (
    <label className="block">
      <span className="text-[11px] font-semibold text-ink/50">{label}</span>
      <input
        type={type}
        value={value}
        min={min}
        max={max}
        maxLength={120}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1 w-full rounded-xl border border-input bg-card px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-ring"
      />
    </label>
  );
}


function ReceiptPreview({ expense, onClose }: { expense: Expense; onClose: () => void }) {
  const url = useQuery({
    queryKey: ["receipt-url", expense.id],
    queryFn: async () => {
      const { data, error } = await supabase.storage
        .from("receipts")
        .createSignedUrl(expense.receipt_path!, 600);
      if (error) throw error;
      return data.signedUrl;
    },
  });

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 grid place-items-center bg-black/70 p-4 backdrop-blur-sm"
    >
      <div
        onClick={(ev) => ev.stopPropagation()}
        className="max-h-[90vh] w-full max-w-2xl overflow-auto rounded-2xl border border-border bg-card p-4 shadow-2xl"
      >
        <div className="mb-3 flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="font-display truncate text-lg font-bold">{expense.vendor}</div>
            <div className="text-[11px] text-ink/50">
              {shortDate(expense.expense_date)} · bill {expense.bill_number ?? "—"} ·{" "}
              {money(Number(expense.amount), expense.currency)}
            </div>
          </div>
          <div className="flex shrink-0 gap-2">
            {url.data && (
              <a
                href={url.data}
                target="_blank"
                rel="noreferrer"
                className="rounded-full border-2 border-success bg-card px-3 py-1.5 text-[11px] font-extrabold text-success"
              >
                Open
              </a>
            )}
            <button
              onClick={onClose}
              className="rounded-full border border-border bg-card px-3 py-1.5 text-[11px] font-bold text-ink/60"
            >
              Close
            </button>
          </div>
        </div>
        {url.isLoading && <div className="py-10 text-center text-sm text-ink/50">Loading invoice…</div>}
        {url.error && (
          <div className="py-10 text-center text-sm text-destructive">Could not load this invoice.</div>
        )}
        {url.data && (
          <img
            src={url.data}
            alt={`Invoice from ${expense.vendor}`}
            className="mx-auto max-h-[70vh] w-auto rounded-xl border border-border object-contain"
          />
        )}
      </div>
    </div>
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
  const toneClass =
    tone === "mint" ? "text-mint" : tone === "peach" ? "text-peach" : tone === "accent" ? "text-accent" : "";
  return (
    <div className="rounded-2xl border border-border bg-card/70 p-4 shadow-sm">
      <div className="text-[11px] font-semibold text-ink/50">{label}</div>
      <div className={`mt-1 truncate font-display text-2xl font-extrabold ${toneClass}`}>{value}</div>
      <div className="mt-1 truncate text-[11px] text-ink/45">{sub}</div>
    </div>
  );
}

/** Bills can't be from the future: a misread year (e.g. 2028 for 2026) is pulled back to this year, else today. */
function saneBillDate(raw: string | null | undefined): string {
  const today = new Date().toISOString().slice(0, 10);
  if (!raw || !/^\d{4}-\d{2}-\d{2}$/.test(raw)) return today;
  if (raw <= today) return raw;
  const fixed = `${today.slice(0, 4)}${raw.slice(4)}`;
  return fixed <= today ? fixed : today;
}
