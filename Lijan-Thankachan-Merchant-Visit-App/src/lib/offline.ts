"use client";
import { get, set, del } from "idb-keyval";
import { supabase, PHOTO_BUCKET } from "./supabase";
import type { PendingVisit } from "./types";

const QUEUE_KEY = "visit-queue";
const listeners = new Set<() => void>();
export const onQueueChange = (fn: () => void) => { listeners.add(fn); return () => { listeners.delete(fn); }; };
const notify = () => listeners.forEach((fn) => fn());

export async function getQueue(): Promise<PendingVisit[]> {
  return ((await get(QUEUE_KEY)) as PendingVisit[] | undefined) ?? [];
}

export async function enqueue(v: PendingVisit) {
  const q = await getQueue();
  await set(QUEUE_KEY, [...q.filter((x) => x.visit.id !== v.visit.id), v]);
  notify();
}

async function remove(id: string) {
  const q = await getQueue();
  await set(QUEUE_KEY, q.filter((x) => x.visit.id !== id));
  notify();
}

/** Upload one visit. Every step is idempotent (upserts), so a retry after a dropped connection is safe. */
export async function uploadVisit(p: PendingVisit) {
  const { visit } = p;
  const { error: vErr } = await supabase.from("visits").upsert({ ...visit, status: "completed" });
  if (vErr) throw vErr;

  if (p.pinBranch && visit.checkin_lat != null && visit.checkin_lng != null) {
    await supabase.rpc("pin_branch_if_empty", { p_branch: visit.branch_id, p_lat: visit.checkin_lat, p_lng: visit.checkin_lng });
  }

  for (const ph of p.photos) {
    const path = `${visit.salesman_id}/${visit.id}/${ph.id}.jpg`;
    const { error: upErr } = await supabase.storage.from(PHOTO_BUCKET).upload(path, ph.blob, { contentType: "image/jpeg", upsert: true });
    if (upErr) throw upErr;
    const { error: rowErr } = await supabase.from("visit_photos").upsert({
      id: ph.id, visit_id: visit.id, storage_path: path, kind: ph.kind,
      taken_at: ph.taken_at, lat: ph.lat, lng: ph.lng, accuracy_m: ph.accuracy_m,
    });
    if (rowErr) throw rowErr;
  }

  if (p.stock.length) {
    const { error: sErr } = await supabase
      .from("stock_checks")
      .upsert(p.stock.map((s) => ({ ...s, visit_id: visit.id })), { onConflict: "visit_id,product_id" });
    if (sErr) throw sErr;
  }
}

let syncing = false;
export async function syncQueue(): Promise<{ sent: number; left: number }> {
  if (syncing || (typeof navigator !== "undefined" && !navigator.onLine)) return { sent: 0, left: (await getQueue()).length };
  syncing = true;
  let sent = 0;
  try {
    for (const item of await getQueue()) {
      try {
        await uploadVisit({ ...item, visit: { ...item.visit, synced_offline: true } });
        await remove(item.visit.id);
        sent++;
      } catch (e) {
        console.warn("sync failed, will retry", e);
        break;
      }
    }
  } finally {
    syncing = false;
  }
  return { sent, left: (await getQueue()).length };
}

// ---- small offline cache for branches/products ----
export const cacheSet = (k: string, v: unknown) => set(`cache:${k}`, v);
export const cacheGet = async <T,>(k: string) => (await get(`cache:${k}`)) as T | undefined;
export const cacheDel = (k: string) => del(`cache:${k}`);
