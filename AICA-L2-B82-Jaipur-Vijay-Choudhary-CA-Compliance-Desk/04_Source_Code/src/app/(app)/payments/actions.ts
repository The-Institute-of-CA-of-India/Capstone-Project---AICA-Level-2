"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { requireOwner } from "@/lib/auth";
import { loadClients } from "@/lib/data";
import { startOfMonth, todayInIndia } from "@/lib/dates";
import { periodLabel } from "@/lib/due-dates";
import { fetchAll } from "@/lib/fetch-all";
import { queuePaymentReminders } from "@/lib/messaging/queue-payments";
import { billingSchema, billSchema, id, openingSchema, receiptSchema } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";
import { firstError, type FormState } from "@/lib/validation";

function refresh() {
  for (const path of ["/payments", "/today", "/remind"]) revalidatePath(path);
  revalidatePath("/clients", "layout");
}

export async function addReceipt(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = receiptSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const db = await createClient();
  const { error } = await db.from("receipts").insert(parsed.data);
  if (error) return { error: error.message };
  refresh();
  return { message: "Receipt added" };
}

export async function addBill(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = billSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const db = await createClient();
  const { error } = await db.from("bills").insert({ ...parsed.data, kind: "other" });
  if (error) return { error: error.message };
  refresh();
  return { message: "Bill added" };
}

/** One opening balance per client; zero removes it. */
export async function saveOpening(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = openingSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const { client_id, amount, bill_date } = parsed.data;
  const db = await createClient();
  const existing = await db.from("bills").select("id").eq("client_id", client_id).eq("kind", "opening").maybeSingle();
  if (existing.error) return { error: existing.error.message };

  const { error } = !existing.data
    ? amount
      ? await db.from("bills").insert({ client_id, kind: "opening", amount, bill_date })
      : { error: null }
    : amount
      ? await db.from("bills").update({ amount, bill_date }).eq("id", existing.data.id)
      : await db.from("bills").delete().eq("id", existing.data.id);
  if (error) return { error: error.message };
  refresh();
  return { message: "Opening balance saved" };
}

export async function saveBilling(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = billingSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const db = await createClient();
  const { error } = await db.from("client_billing").upsert(parsed.data);
  if (error) return { error: error.message };
  refresh();
  return { message: "Fee saved" };
}

export async function deleteEntry(data: FormData) {
  await requireOwner();
  const parsed = z.object({ id, type: z.enum(["bill", "receipt"]) }).parse(Object.fromEntries(data));
  const db = await createClient();
  const { error } = await db.from(parsed.type === "bill" ? "bills" : "receipts").delete().eq("id", parsed.id);
  if (error) throw new Error(error.message);
  refresh();
}

/** Clients with a monthly fee that has not been billed for this month. */
export async function unbilledFees() {
  await requireOwner();
  const db = await createClient();
  const period = startOfMonth(todayInIndia());
  const [clients, billing, billed] = await Promise.all([
    loadClients(),
    fetchAll<{ client_id: string; monthly_fee: number }>((from, to) =>
      db.from("client_billing").select("client_id, monthly_fee").gt("monthly_fee", 0).order("client_id").range(from, to),
    ),
    fetchAll<{ client_id: string }>((from, to) =>
      db.from("bills").select("client_id").eq("kind", "fee").eq("period_start", period).order("client_id").range(from, to),
    ),
  ]);
  const active = new Set(clients.filter((c) => c.active).map((c) => c.id));
  const done = new Set(billed.map((b) => b.client_id));
  return billing.filter((b) => active.has(b.client_id) && !done.has(b.client_id));
}

export async function raiseMonthlyBills(): Promise<FormState> {
  const due = await unbilledFees();
  if (!due.length) return { message: "This month is already billed." };
  const today = todayInIndia();
  const period_start = startOfMonth(today);
  const db = await createClient();
  // One insert, so either every bill is raised or none. A unique index stops
  // the same month being billed twice.
  const { error } = await db.from("bills").insert(
    due.map((d) => ({
      client_id: d.client_id,
      kind: "fee",
      bill_date: today,
      period_start,
      amount: d.monthly_fee,
      description: `Fee for ${periodLabel(period_start, "monthly")}`,
    })),
  );
  if (error) return { error: error.message };
  refresh();
  return { message: `${due.length} bill(s) raised.` };
}

export async function queueAllPayments(): Promise<FormState> {
  await requireOwner();
  try {
    const result = await queuePaymentReminders(await createClient(), todayInIndia(), { automatic: false });
    refresh();
    const skipped = result.withoutMobile ? ` ${result.withoutMobile} skipped (no mobile number).` : "";
    return { message: `${result.added} added to the queue.${skipped}` };
  } catch (error) {
    return { error: error instanceof Error ? error.message : "Could not add reminders" };
  }
}

export async function remindPayment(data: FormData) {
  await requireOwner();
  const clientId = id.parse(data.get("client_id"));
  const db = await createClient();
  await queuePaymentReminders(db, todayInIndia(), { automatic: false, clientId });
  const { data: queued, error } = await db
    .from("reminders")
    .select("id")
    .eq("client_id", clientId)
    .eq("kind", "payment")
    .eq("status", "queued")
    .maybeSingle();
  if (error) throw new Error(error.message);
  refresh();
  redirect(queued ? `/remind?id=${queued.id}` : "/remind");
}
