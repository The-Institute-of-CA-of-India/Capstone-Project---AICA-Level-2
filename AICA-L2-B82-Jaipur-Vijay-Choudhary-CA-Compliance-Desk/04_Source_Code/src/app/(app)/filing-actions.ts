"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { requireMember } from "@/lib/auth";
import { id, markFiledSchema } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";
import { firstError, type FormState } from "@/lib/validation";

export async function markFiled(_: FormState, data: FormData): Promise<FormState> {
  await requireMember();
  const parsed = markFiledSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const { id: filingId, return_to, filed_on, ack_no } = parsed.data;

  const db = await createClient();
  // The database records who filed it and cancels any queued reminder.
  const { data: updated, error } = await db
    .from("filings")
    .update({ status: "filed", filed_on, ack_no })
    .eq("id", filingId)
    .eq("status", "pending")
    .select("id");
  if (error) return { error: error.message };
  if (!updated.length) return { error: "Someone has already updated this filing. Refresh the page." };

  revalidatePath("/today");
  revalidatePath("/clients", "layout");
  redirect(`${return_to}?filed=${filingId}`);
}

export async function setFilingStatus(data: FormData) {
  await requireMember();
  const parsed = z
    .object({ id, status: z.enum(["pending", "not_applicable"]) })
    .parse(Object.fromEntries(data));
  const db = await createClient();
  const { error } = await db.from("filings").update({ status: parsed.status }).eq("id", parsed.id);
  if (error) throw new Error(error.message);
  revalidatePath("/today");
  revalidatePath("/clients", "layout");
}
