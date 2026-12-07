import { supabase } from "@/integrations/supabase/client";
import { listQueued, removeQueued, type QueuedExpense } from "@/lib/offline-queue";
import type { ExtractedReceipt } from "@/lib/receipt.functions";

type Extractor = (args: {
  data: { imageBase64: string; mimeType: string };
}) => Promise<ExtractedReceipt>;

function toBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(new Error("Could not read the saved bill image"));
    reader.readAsDataURL(blob);
  });
}

async function pushOne(entry: QueuedExpense, extract?: Extractor) {
  let fields = { ...entry };

  if (entry.needsScan && extract) {
    try {
      const result = await extract({
        data: { imageBase64: await toBase64(entry.blob), mimeType: entry.fileType },
      });
      fields = {
        ...fields,
        vendor: fields.vendor && fields.vendor !== "Unknown vendor" ? fields.vendor : result.vendor,
        amount: fields.amount || result.amount,
        currency: fields.currency || result.currency,
        category: fields.category && fields.category !== "Misc" ? fields.category : result.category,
        expense_date: fields.expense_date || result.expense_date || entry.expense_date,
        bill_number: fields.bill_number ?? result.bill_number ?? null,
        payment_method: fields.payment_method ?? result.payment_method ?? null,
        city: fields.city ?? result.city ?? null,
        country: fields.country ?? result.country ?? null,
        address: fields.address ?? result.address ?? null,
        raw_text: fields.raw_text || result.raw_text,
      };
    } catch {
      // Keep whatever the traveller entered offline; the bill still gets filed.
    }
  }

  const ext = entry.fileName.split(".").pop() || "jpg";
  const path = `${entry.userId}/${entry.tripId}/${entry.id}.${ext}`;
  const { error: upErr } = await supabase.storage
    .from("receipts")
    .upload(path, entry.blob, { contentType: entry.fileType, upsert: true });
  if (upErr) throw upErr;

  const { error } = await supabase.from("expenses").insert({
    user_id: entry.userId,
    trip_id: entry.tripId,
    vendor: fields.vendor.trim().slice(0, 120) || "Unknown vendor",
    expense_date: fields.expense_date,
    amount: Number(fields.amount) || 0,
    currency: fields.currency,
    category: fields.category,
    bill_number: fields.bill_number?.slice(0, 60) || null,
    payment_method: fields.payment_method?.slice(0, 60) || null,
    raw_text: (fields.raw_text ?? "").slice(0, 8000),
    city: fields.city?.slice(0, 80) || null,
    country: fields.country?.slice(0, 80) || null,
    address: fields.address?.slice(0, 300) || null,
    latitude: fields.latitude,
    longitude: fields.longitude,
    captured_via: fields.captured_via,
    receipt_path: path,
  });
  if (error) throw error;

  await removeQueued(entry.id);
}

let running = false;

/** Uploads every bill captured offline. Returns how many synced and how many failed. */
export async function syncQueuedExpenses(userId: string, extract?: Extractor) {
  if (running) return { synced: 0, failed: 0, skipped: true as const };
  running = true;
  let synced = 0;
  let failed = 0;
  try {
    const queued = (await listQueued()).filter((e) => e.userId === userId);
    for (const entry of queued) {
      try {
        await pushOne(entry, extract);
        synced += 1;
      } catch {
        failed += 1;
      }
    }
  } finally {
    running = false;
  }
  return { synced, failed, skipped: false as const };
}

/** True when a request failed because the device has no usable connection. */
export function isNetworkError(err: unknown): boolean {
  if (typeof navigator !== "undefined" && navigator.onLine === false) return true;
  const msg = (err instanceof Error ? err.message : String(err ?? "")).toLowerCase();
  return (
    msg.includes("failed to fetch") ||
    msg.includes("networkerror") ||
    msg.includes("network request failed") ||
    msg.includes("load failed") ||
    msg.includes("fetch failed") ||
    msg.includes("err_internet_disconnected") ||
    msg.includes("timeout")
  );
}
