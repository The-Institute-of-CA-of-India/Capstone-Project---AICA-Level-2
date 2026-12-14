"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { requireMember, requireOwner } from "@/lib/auth";
import { clientRuleSchema, clientSchema, id, noteSchema } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";
import { syncAfterSave } from "@/lib/sync-filings";
import { firstError, type FormState } from "@/lib/validation";

function refresh() {
  revalidatePath("/today");
  revalidatePath("/clients", "layout");
}

export async function saveClient(_: FormState, data: FormData): Promise<FormState> {
  await requireMember();
  const parsed = clientSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);

  const db = await createClient();
  const existing = data.get("id");
  const query = existing
    ? db.from("clients").update(parsed.data).eq("id", id.parse(existing))
    : db.from("clients").insert(parsed.data);
  const { data: saved, error } = await query.select("id").single();
  if (error) return { error: error.message };

  if (!parsed.data.active) {
    // No messages should go to a client who has been made inactive.
    await db.from("reminders").update({ status: "cancelled" }).eq("client_id", saved.id).eq("status", "queued");
  }
  const warning = await syncAfterSave(saved.id);
  refresh();
  if (warning) return { error: warning };
  redirect(`/clients/${saved.id}`);
}

export async function deleteClient(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  if (data.get("confirm") !== "on") return { error: "Tick the box to confirm" };
  const db = await createClient();
  const { error } = await db.from("clients").delete().eq("id", id.parse(data.get("id")));
  if (error) {
    return {
      error:
        error.code === "23503"
          ? "This client has payment records. Untick Active instead of deleting."
          : error.message,
    };
  }
  refresh();
  redirect("/clients");
}

export async function saveClientRules(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const clientId = id.parse(data.get("client_id"));
  const complianceIds = z.array(id).parse(data.getAll("compliance_id"));

  const keep: object[] = [];
  const clear: string[] = [];
  for (const complianceId of complianceIds) {
    const parsed = clientRuleSchema.safeParse({
      mode: data.get(`mode_${complianceId}`),
      due_day: data.get(`day_${complianceId}`),
      due_month: data.get(`month_${complianceId}`),
    });
    if (!parsed.success) return firstError(parsed.error);
    const { mode, due_day, due_month } = parsed.data;
    if (mode === "inherit" && !due_day && !due_month) clear.push(complianceId);
    else {
      keep.push({
        client_id: clientId,
        compliance_id: complianceId,
        applies: mode === "inherit" ? null : mode === "add",
        due_day,
        due_month,
      });
    }
  }

  const db = await createClient();
  if (keep.length) {
    const { error } = await db.from("client_compliances").upsert(keep);
    if (error) return { error: error.message };
  }
  if (clear.length) {
    const { error } = await db
      .from("client_compliances")
      .delete()
      .eq("client_id", clientId)
      .in("compliance_id", clear);
    if (error) return { error: error.message };
  }
  const warning = await syncAfterSave(clientId);
  refresh();
  return warning ? { error: warning } : { message: "Saved. Due dates updated." };
}

export async function addNote(_: FormState, data: FormData): Promise<FormState> {
  await requireMember();
  const parsed = noteSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const db = await createClient();
  const { error } = await db.from("client_notes").insert(parsed.data);
  if (error) return { error: error.message };
  refresh();
  return { message: "Note added" };
}

export async function deleteNote(data: FormData) {
  await requireOwner();
  const db = await createClient();
  const { error } = await db.from("client_notes").delete().eq("id", id.parse(data.get("id")));
  if (error) throw new Error(error.message);
  refresh();
}
