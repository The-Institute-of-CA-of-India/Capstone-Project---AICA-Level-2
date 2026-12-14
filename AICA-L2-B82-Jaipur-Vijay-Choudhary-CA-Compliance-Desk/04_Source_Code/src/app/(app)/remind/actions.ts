"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { requireMember } from "@/lib/auth";
import { todayInIndia } from "@/lib/dates";
import { activeChannel } from "@/lib/messaging/channel";
import { composeQueued, type QueuedRow } from "@/lib/messaging/compose-queued";
import { queueReminders } from "@/lib/messaging/queue";
import { id } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";
import type { FormState } from "@/lib/validation";

function refresh() {
  revalidatePath("/remind");
  revalidatePath("/today");
}

function describe(result: Awaited<ReturnType<typeof queueReminders>>): FormState {
  const parts = [`${result.added} added to the queue`];
  if (result.alreadyQueued) parts.push(`${result.alreadyQueued} skipped (already queued or recently reminded)`);
  if (result.withoutMobile) parts.push(`${result.withoutMobile} skipped (no mobile number)`);
  return { message: parts.join(". ") + "." };
}

export async function addAllDue(): Promise<FormState> {
  await requireMember();
  try {
    const result = await queueReminders(await createClient(), { today: todayInIndia() });
    refresh();
    return describe(result);
  } catch (error) {
    return { error: error instanceof Error ? error.message : "Could not add reminders" };
  }
}

export async function addSelected(_: FormState, data: FormData): Promise<FormState> {
  await requireMember();
  const ids = z.array(id).max(500).parse(data.getAll("filing_id"));
  if (!ids.length) return { error: "Tick at least one filing" };
  try {
    const result = await queueReminders(await createClient(), { ids });
    refresh();
    return describe(result);
  } catch (error) {
    return { error: error instanceof Error ? error.message : "Could not add reminders" };
  }
}

/** The "Remind" button on a filing: queue it if needed, then show it ready to send. */
export async function remindNow(data: FormData) {
  await requireMember();
  const filingId = id.parse(data.get("filing_id"));
  const db = await createClient();
  await queueReminders(db, { ids: [filingId] });
  const { data: queued, error } = await db
    .from("reminders")
    .select("id")
    .eq("filing_id", filingId)
    .eq("status", "queued")
    .maybeSingle();
  if (error) throw new Error(error.message);
  refresh();
  redirect(queued ? `/remind?id=${queued.id}` : "/remind");
}

/**
 * Records a reminder as sent. For the WhatsApp link, the text is what the link
 * held. A channel that sends by itself composes and sends here instead.
 */
export async function sendReminder(reminderId: string, text: string): Promise<FormState> {
  await requireMember();
  const parsed = z.object({ reminderId: id, text: z.string().max(4000) }).parse({ reminderId, text });
  const db = await createClient();

  let message = parsed.text;
  if (activeChannel.send) {
    const { data: reminder } = await db
      .from("reminders")
      .select("id, kind, client_id, filing_id")
      .eq("id", parsed.reminderId)
      .eq("status", "queued")
      .maybeSingle();
    if (!reminder) return { error: "This reminder is no longer in the queue." };
    const [item] = await composeQueued(db, [reminder as QueuedRow]);
    if (!item) return { error: "Could not prepare the message." };
    if ("problem" in item.message) return { error: item.message.problem };
    try {
      await activeChannel.send(item.message);
    } catch (error) {
      return { error: error instanceof Error ? error.message : "Sending failed" };
    }
    message = item.message.text;
  }

  const { data: updated, error } = await db
    .from("reminders")
    .update({ status: "sent", message })
    .eq("id", parsed.reminderId)
    .eq("status", "queued")
    .select("id");
  if (error) return { error: error.message };
  if (!updated.length) {
    return { error: "This reminder was already sent or cancelled by someone else." };
  }
  refresh();
  return { message: "Recorded as sent" };
}

export async function removeReminder(data: FormData) {
  await requireMember();
  const db = await createClient();
  const { error } = await db
    .from("reminders")
    .update({ status: "cancelled" })
    .eq("id", id.parse(data.get("id")))
    .eq("status", "queued");
  if (error) throw new Error(error.message);
  refresh();
}
