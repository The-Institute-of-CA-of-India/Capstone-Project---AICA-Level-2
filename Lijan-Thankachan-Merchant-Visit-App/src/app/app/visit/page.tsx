"use client";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import clsx from "clsx";
import { get, set, del } from "idb-keyval";
import {
  ArrowLeft, Camera, CheckCircle2, Clock, Crosshair, ImagePlus, Loader2, MapPin, MessageSquare, PartyPopper, Star, Trash2, TriangleAlert,
} from "lucide-react";
import { loadMyPlan } from "@/lib/plans";
import { useAuth } from "@/lib/auth";
import { useI18n, pickName, type DictKey } from "@/lib/i18n";
import { useMasterData } from "@/lib/data";
import { distanceM, getPosition, type Fix } from "@/lib/geo";
import { processPhoto } from "@/lib/image";
import { enqueue, uploadVisit } from "@/lib/offline";
import { DEMO } from "@/lib/supabase";
import { fmtTime, kuwaitDate, minutesBetween, TZ } from "@/lib/dates";
import type { PendingPhoto, PendingVisit, PhotoKind, Plan, StockStatus } from "@/lib/types";
import { Button, Card, FullScreenLoader } from "@/components/ui";

type CheckIn = { at: string; fix: Fix; distance: number | null; status: "verified" | "first_pin" };
type StockEntry = {
  status?: StockStatus; facings?: number | null; shelf_packs?: number | null; store_packs?: number | null;
  order_packs?: number | null; nearest_expiry?: string | null; shelf_price?: number | null;
};
type Review = { rating: number | null; promo: boolean | null; competitor: string; manager: string };
type Draft = {
  visitId: string; date: string; checkIn: CheckIn | null; stock: Record<string, StockEntry>;
  photos: PendingPhoto[]; notes: string; review: Review;
};
const emptyReview: Review = { rating: null, promo: null, competitor: "", manager: "" };

const MIN_PHOTOS = 2;
const uid = () => crypto.randomUUID();

export default function VisitPage() {
  return <Suspense fallback={<FullScreenLoader />}><Visit /></Suspense>;
}

function Visit() {
  const branchId = useSearchParams().get("b") ?? "";
  const router = useRouter();
  const { session, profile } = useAuth();
  const { t, lang } = useI18n();
  const { data } = useMasterData();
  const branch = data?.branches.find((b) => b.id === branchId);
  const chain = data?.chains.find((c) => c.id === branch?.chain_id);
  const products = data?.products ?? [];
  const draftKey = `draft:${branchId}`;

  const [draft, setDraft] = useState<Draft | null>(null);
  const [geoState, setGeoState] = useState<"idle" | "locating" | "denied" | "far">("idle");
  const [farInfo, setFarInfo] = useState<{ d: number; r: number } | null>(null);
  const [photoKind, setPhotoKind] = useState<PhotoKind>("shelf");
  const [busyPhoto, setBusyPhoto] = useState(false);
  const [photoErr, setPhotoErr] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState<null | "online" | "offline">(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [plan, setPlan] = useState<Plan | null>(null);
  useEffect(() => {
    if (session && branchId) loadMyPlan(session.user.id, kuwaitDate()).then((ps) => setPlan(ps.find((p) => p.branch_id === branchId) ?? null));
  }, [session, branchId]);

  // Restore an unfinished visit (e.g. phone locked or app closed mid-visit)
  useEffect(() => {
    if (!branchId) return;
    get(draftKey).then((d: Draft | undefined) => {
      setDraft(d && d.date === kuwaitDate() ? { ...d, review: d.review ?? emptyReview } : { visitId: uid(), date: kuwaitDate(), checkIn: null, stock: {}, photos: [], notes: "", review: emptyReview });
    });
  }, [branchId, draftKey]);

  const update = (fn: (d: Draft) => Draft) =>
    setDraft((prev) => { if (!prev) return prev; const next = fn(prev); set(draftKey, next); return next; });

  const previews = useMemo(() => new Map(draft?.photos.map((p) => [p.id, URL.createObjectURL(p.blob)]) ?? []), [draft?.photos]);
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews]);

  if (!data || !draft) return <FullScreenLoader label={t("loading")} />;
  if (!branch) return <FullScreenLoader label="Branch not found" />;

  // ---------- 1. GPS check-in ----------
  const checkIn = async () => {
    setGeoState("locating");
    try {
      // Demo: pretend the salesman is standing in the store
      const fix = DEMO && branch.lat != null && branch.lng != null
        ? { lat: branch.lat + 0.0003, lng: branch.lng + 0.0002, accuracy: 9 }
        : await getPosition();
      let distance: number | null = null;
      let status: CheckIn["status"] = "first_pin";
      if (branch.lat != null && branch.lng != null) {
        distance = distanceM(fix.lat, fix.lng, branch.lat, branch.lng);
        const tolerance = Math.min(fix.accuracy, 50); // forgive weak indoor GPS a little
        if (distance > branch.radius_m + tolerance) {
          setFarInfo({ d: distance, r: branch.radius_m });
          setGeoState("far");
          return;
        }
        status = "verified";
      }
      update((d) => ({ ...d, checkIn: { at: new Date().toISOString(), fix, distance, status } }));
      setGeoState("idle");
    } catch {
      setGeoState("denied");
    }
  };

  // ---------- 3. Photos ----------
  const onPhoto = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !draft.checkIn) return;
    // Anti-cheat: only fresh camera shots (gallery photos keep their old timestamp)
    if (!DEMO && Date.now() - file.lastModified > 5 * 60 * 1000) { setPhotoErr(true); return; }
    setPhotoErr(false);
    setBusyPhoto(true);
    try {
      const fix = DEMO ? draft.checkIn.fix : await getPosition(8000).catch(() => draft.checkIn!.fix);
      const now = new Date();
      const stamp = [
        `${chain?.name ?? ""} – ${branch.name}`,
        `${now.toLocaleString("en-GB", { timeZone: TZ })} · ${profile?.full_name ?? ""}`,
        `GPS ${fix.lat.toFixed(6)}, ${fix.lng.toFixed(6)} (±${Math.round(fix.accuracy)} m)`,
      ];
      const blob = await processPhoto(file, stamp);
      const photo: PendingPhoto = { id: uid(), kind: photoKind, blob, taken_at: now.toISOString(), lat: fix.lat, lng: fix.lng, accuracy_m: fix.accuracy };
      update((d) => ({ ...d, photos: [...d.photos, photo] }));
      if (photoKind === "shelf") setPhotoKind("display");
    } finally {
      setBusyPhoto(false);
    }
  };

  // ---------- 4. Submit ----------
  const stockDone = products.every((p) => draft.stock[p.id]?.status);
  const photosDone = draft.photos.length >= MIN_PHOTOS;
  const reviewDone = !!draft.review.rating;
  const canSubmit = !!draft.checkIn && stockDone && photosDone && reviewDone;

  const submit = async () => {
    if (!canSubmit || !session) return;
    setSubmitting(true);
    const ci = draft.checkIn!;
    const payload: PendingVisit = {
      visit: {
        id: draft.visitId, salesman_id: session.user.id, branch_id: branch.id, visit_date: draft.date,
        checkin_at: ci.at, checkout_at: new Date().toISOString(),
        checkin_lat: ci.fix.lat, checkin_lng: ci.fix.lng, checkin_accuracy_m: ci.fix.accuracy,
        distance_m: ci.distance, location_status: ci.status, notes: draft.notes.trim() || null, synced_offline: false,
        plan_id: plan?.id ?? null, shelf_rating: draft.review.rating, promo_display: draft.review.promo,
        competitor_notes: draft.review.competitor.trim() || null, manager_feedback: draft.review.manager.trim() || null,
      },
      stock: products.map((p) => {
        const e = draft.stock[p.id];
        return {
          product_id: p.id, status: e.status!, facings: e.facings ?? null, note: null,
          shelf_packs: e.shelf_packs ?? null, store_packs: e.store_packs ?? null, order_packs: e.order_packs ?? null,
          nearest_expiry: e.nearest_expiry || null, shelf_price: e.shelf_price ?? null,
        };
      }),
      photos: draft.photos,
      pinBranch: ci.status === "first_pin",
      queuedAt: new Date().toISOString(),
    };
    let mode: "online" | "offline" = "online";
    try {
      if (!navigator.onLine) throw new Error("offline");
      await uploadVisit(payload);
    } catch {
      await enqueue(payload);
      mode = "offline";
    }
    await del(draftKey);
    setSubmitting(false);
    setDone(mode);
    if (navigator.vibrate) navigator.vibrate(60);
  };

  if (done) {
    return (
      <div className="grid min-h-dvh place-items-center px-8 text-center">
        <div>
          <div className={clsx("mx-auto mb-5 grid h-20 w-20 place-items-center rounded-full", done === "online" ? "bg-emerald-100 text-emerald-600" : "bg-amber-100 text-amber-600")}>
            {done === "online" ? <PartyPopper className="h-10 w-10" /> : <Clock className="h-10 w-10" />}
          </div>
          <h1 className="text-2xl font-bold">{t("submitted")}</h1>
          <p className="mt-1 text-slate-500">{pickName(lang, branch)}</p>
          {done === "offline" && <p className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">{t("savedOffline")}</p>}
          <Button size="lg" className="mt-8" onClick={() => router.replace("/app")}>{t("back")}</Button>
        </div>
      </div>
    );
  }

  const ci = draft.checkIn;

  return (
    <div className="pb-52">
      {/* header */}
      <header className="safe-top sticky top-0 z-20 bg-white/95 backdrop-blur ring-1 ring-slate-900/5">
        <div className="flex items-center gap-3 px-3 py-3">
          <button onClick={() => router.back()} className="grid h-10 w-10 place-items-center rounded-full hover:bg-slate-100" aria-label={t("back")}>
            <ArrowLeft className="h-5 w-5 rtl:rotate-180" />
          </button>
          <div className="min-w-0 flex-1">
            <p className="truncate font-bold">{pickName(lang, branch)}</p>
            <p className="flex items-center gap-1.5 text-xs text-slate-500">
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: chain?.color }} />{chain && pickName(lang, chain)}
            </p>
          </div>
          {ci && <span className="tabular rounded-full bg-brand-50 px-2.5 py-1 text-xs font-bold text-brand-700">{fmtTime(ci.at, lang)}</span>}
        </div>
        <Steps ci={!!ci} stock={stockDone} photos={photosDone} review={reviewDone} />
      </header>

      <div className="space-y-4 p-4">
        {plan?.note && (
          <div className="flex gap-2 rounded-2xl bg-amber-50 p-4 text-sm text-amber-900 ring-1 ring-amber-200">
            <MessageSquare className="h-5 w-5 shrink-0" /><div><b>{t("fromDirector")}:</b> {plan.note}</div>
          </div>
        )}
        {/* 1. Check-in */}
        <Card className="p-5">
          <SectionTitle n={1} title={t("checkIn")} done={!!ci} />
          {!ci ? (
            <>
              {branch.lat == null && <p className="mb-3 rounded-xl bg-sky-50 p-3 text-sm text-sky-800">{t("firstPin")}</p>}
              {geoState === "denied" && <Alert>{t("locationDenied")}</Alert>}
              {geoState === "far" && farInfo && (
                <Alert>{t("tooFar")}<br /><b className="tabular">{t("distance")}: {Math.round(farInfo.d)} {t("m")} · {t("allowed")}: {farInfo.r} {t("m")}</b></Alert>
              )}
              <Button size="lg" onClick={checkIn} loading={geoState === "locating"}>
                {geoState === "locating" ? t("checkingLocation") : <><Crosshair className="h-5 w-5" />{geoState === "idle" ? t("checkIn") : t("retry")}</>}
              </Button>
            </>
          ) : (
            <div className="flex items-center gap-3 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">
              <MapPin className="h-5 w-5 shrink-0" />
              <span>
                {t("checkedIn")} {fmtTime(ci.at, lang)}
                {ci.distance != null && <> · <span className="tabular">{Math.round(ci.distance)} {t("m")}</span></>}
                {ci.status === "first_pin" && <> · {t("pinSaved")}</>}
              </span>
            </div>
          )}
        </Card>

        {/* 2. Stock check */}
        <Card className={clsx("p-5 transition", !ci && "pointer-events-none opacity-40")}>
          <SectionTitle n={2} title={t("stockCheck")} done={stockDone} />
          <div className="space-y-4">
            {products.map((p) => {
              const s = draft.stock[p.id] ?? {};
              const set = (patch: StockEntry) => update((d) => ({ ...d, stock: { ...d.stock, [p.id]: { ...d.stock[p.id], ...patch } } }));
              return (
                <div key={p.id}>
                  <div className="mb-2">
                    <p className="text-lg font-bold">{pickName(lang, p)}</p>
                    <p className="text-xs text-slate-500">{t("pack20").replace("20", String(p.pack_size))}</p>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {(["available", "low", "out_of_stock"] as const).map((st) => (
                      <button key={st} onClick={() => set({ status: st })}
                        className={clsx("h-12 rounded-xl text-sm font-bold ring-1 transition",
                          s.status === st
                            ? st === "available" ? "bg-emerald-600 text-white ring-emerald-600" : st === "low" ? "bg-amber-500 text-white ring-amber-500" : "bg-red-600 text-white ring-red-600"
                            : "bg-white text-slate-600 ring-slate-200")}>
                        {t(st === "available" ? "available" : st === "low" ? "low" : "outOfStock")}
                      </button>
                    ))}
                  </div>
                  {s.status && (
                    <div className="mt-3 grid grid-cols-2 gap-2 rounded-xl bg-slate-50 p-3">
                      <NumField label={t("shelfPacks")} value={s.shelf_packs} onChange={(v) => set({ shelf_packs: v })} />
                      <NumField label={t("storePacks")} value={s.store_packs} onChange={(v) => set({ store_packs: v })} />
                      <NumField label={t("orderPacks")} value={s.order_packs} onChange={(v) => set({ order_packs: v })} />
                      <NumField label={t("facings")} value={s.facings} onChange={(v) => set({ facings: v })} />
                      <NumField label={t("shelfPrice")} value={s.shelf_price} decimal onChange={(v) => set({ shelf_price: v })} />
                      <label className="block text-[11px] font-semibold text-slate-500">{t("expiry")}
                        <input type="date" value={s.nearest_expiry ?? ""} onChange={(e) => set({ nearest_expiry: e.target.value || null })}
                          className="mt-1 h-10 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm" />
                      </label>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </Card>

        {/* 3. Photos */}
        <Card className={clsx("p-5 transition", !ci && "pointer-events-none opacity-40")}>
          <SectionTitle n={3} title={`${t("photos")} (${draft.photos.length})`} done={photosDone} />
          <p className="-mt-2 mb-3 text-sm text-slate-500">{t("photoHint")}</p>
          {photoErr && <Alert>{t("photoOld")}</Alert>}
          <div className="no-scrollbar mb-3 flex gap-2 overflow-x-auto">
            {(["shelf", "display", "price", "other"] as PhotoKind[]).map((k) => (
              <button key={k} onClick={() => setPhotoKind(k)}
                className={clsx("h-8 shrink-0 rounded-full px-3 text-xs font-bold", photoKind === k ? "bg-ink text-white" : "bg-slate-100 text-slate-600")}>
                {t(k as DictKey)}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-3 gap-2">
            {draft.photos.map((p) => (
              <div key={p.id} className="relative aspect-square overflow-hidden rounded-xl bg-slate-100">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={previews.get(p.id)} alt="" className="h-full w-full object-cover" />
                <span className="absolute start-1 top-1 rounded-md bg-black/60 px-1.5 py-0.5 text-[10px] font-bold text-white">{t(p.kind as DictKey)}</span>
                <button onClick={() => update((d) => ({ ...d, photos: d.photos.filter((x) => x.id !== p.id) }))}
                  className="absolute bottom-1 end-1 grid h-7 w-7 place-items-center rounded-full bg-white/90 text-red-600" aria-label="Delete">
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
            <button onClick={() => fileRef.current?.click()} disabled={busyPhoto}
              className="grid aspect-square place-items-center rounded-xl border-2 border-dashed border-brand-500/40 bg-brand-50 text-brand-700">
              {busyPhoto ? <Loader2 className="h-6 w-6 animate-spin" /> : <span className="flex flex-col items-center gap-1 text-xs font-bold">{draft.photos.length ? <ImagePlus className="h-6 w-6" /> : <Camera className="h-6 w-6" />}{t("addPhoto")}</span>}
            </button>
          </div>
          <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={onPhoto} />
        </Card>

        {/* 4. Store review */}
        <Card className={clsx("space-y-4 p-5 transition", !ci && "pointer-events-none opacity-40")}>
          <SectionTitle n={4} title={t("storeReview")} done={reviewDone} />
          <div>
            <p className="mb-2 text-sm font-semibold text-slate-600">{t("shelfRating")}</p>
            <div className="flex gap-2">
              {[1, 2, 3, 4, 5].map((n) => (
                <button key={n} onClick={() => update((d) => ({ ...d, review: { ...d.review, rating: n } }))} aria-label={`${n}`}
                  className="grid h-12 flex-1 place-items-center rounded-xl bg-slate-50 ring-1 ring-slate-200">
                  <Star className={clsx("h-6 w-6", (draft.review.rating ?? 0) >= n ? "fill-amber-400 text-amber-400" : "text-slate-300")} />
                </button>
              ))}
            </div>
          </div>
          <div>
            <p className="mb-2 text-sm font-semibold text-slate-600">{t("promoDisplay")}</p>
            <div className="grid grid-cols-2 gap-2">
              {[true, false].map((v) => (
                <button key={String(v)} onClick={() => update((d) => ({ ...d, review: { ...d.review, promo: v } }))}
                  className={clsx("h-11 rounded-xl text-sm font-bold ring-1", draft.review.promo === v ? "bg-ink text-white ring-ink" : "bg-white text-slate-600 ring-slate-200")}>
                  {t(v ? "yes" : "no")}
                </button>
              ))}
            </div>
          </div>
          <label className="block text-sm font-semibold text-slate-600">{t("competitor")}
            <textarea rows={2} value={draft.review.competitor} placeholder={t("competitorPh")}
              onChange={(e) => update((d) => ({ ...d, review: { ...d.review, competitor: e.target.value } }))}
              className="mt-1 w-full rounded-xl border border-slate-200 p-3 text-sm font-normal outline-none focus:border-brand-500" />
          </label>
          <label className="block text-sm font-semibold text-slate-600">{t("managerFeedback")}
            <textarea rows={2} value={draft.review.manager}
              onChange={(e) => update((d) => ({ ...d, review: { ...d.review, manager: e.target.value } }))}
              className="mt-1 w-full rounded-xl border border-slate-200 p-3 text-sm font-normal outline-none focus:border-brand-500" />
          </label>
        </Card>

        {/* 5. Notes */}
        <Card className={clsx("p-5 transition", !ci && "pointer-events-none opacity-40")}>
          <SectionTitle n={5} title={t("notes")} done={false} />
          <textarea value={draft.notes} onChange={(e) => update((d) => ({ ...d, notes: e.target.value }))} placeholder={t("notesPh")} rows={3}
            className="w-full rounded-xl border border-slate-200 p-3 text-sm outline-none focus:border-brand-500" />
        </Card>
      </div>

      {/* sticky submit */}
      <div className="safe-bottom fixed inset-x-0 bottom-0 z-20 mx-auto max-w-md bg-gradient-to-t from-[#f4f6f8] via-[#f4f6f8] to-transparent px-4 pt-6">
        {ci && !canSubmit && (
          <p className="mb-2 text-center text-xs font-medium text-slate-500">
            {!stockDone ? t("needStock") : !photosDone ? t("needPhotos") : t("needRating")}
          </p>
        )}
        {ci && <p className="mb-2 text-center text-xs text-slate-400 tabular">{t("duration")}: {minutesBetween(ci.at, new Date().toISOString())} {t("min")}</p>}
        <Button size="lg" disabled={!canSubmit} loading={submitting} onClick={submit}>
          <CheckCircle2 className="h-5 w-5" />{t("submit")}
        </Button>
      </div>
    </div>
  );
}

function Steps({ ci, stock, photos, review }: { ci: boolean; stock: boolean; photos: boolean; review: boolean }) {
  const s = [ci, stock, photos, review];
  return (
    <div className="flex gap-1.5 px-4 pb-3">
      {s.map((ok, i) => <div key={i} className={clsx("h-1.5 flex-1 rounded-full transition-colors", ok ? "bg-brand-500" : "bg-slate-200")} />)}
    </div>
  );
}

function SectionTitle({ n, title, done }: { n: number; title: string; done: boolean }) {
  return (
    <div className="mb-4 flex items-center gap-3">
      <span className={clsx("grid h-7 w-7 place-items-center rounded-full text-xs font-bold", done ? "bg-brand-600 text-white" : "bg-slate-100 text-slate-500")}>
        {done ? <CheckCircle2 className="h-4 w-4" /> : n}
      </span>
      <h2 className="text-base font-bold">{title}</h2>
    </div>
  );
}

const Alert = ({ children }: { children: React.ReactNode }) => (
  <div className="mb-3 flex gap-2 rounded-xl bg-red-50 p-3 text-sm text-red-800"><TriangleAlert className="h-5 w-5 shrink-0" /><div>{children}</div></div>
);

function NumField({ label, value, onChange, decimal }: { label: string; value?: number | null; onChange: (v: number | null) => void; decimal?: boolean }) {
  return (
    <label className="block text-[11px] font-semibold text-slate-500">{label}
      <input type="number" inputMode={decimal ? "decimal" : "numeric"} min={0} step={decimal ? "0.001" : "1"} value={value ?? ""}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
        className="tabular mt-1 h-10 w-full rounded-lg border border-slate-200 bg-white px-2 text-sm" />
    </label>
  );
}
