"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth";
import { loadRules } from "@/lib/data";
import { periodStartOf } from "@/lib/due-dates";
import { complianceSchema, exceptionSchema, holidaySchema, id, overrideSchema } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";
import { syncAfterSave, syncFilings } from "@/lib/sync-filings";
import { firstError, type FormState } from "@/lib/validation";

async function finish(message: string): Promise<FormState> {
  const warning = await syncAfterSave();
  revalidatePath("/", "layout");
  return warning ? { error: warning } : { message };
}

export async function saveCompliance(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = complianceSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const { id: existing, ...values } = parsed.data;
  const db = await createClient();
  const { error } = existing
    ? await db.from("compliance_types").update(values).eq("id", existing)
    : await db
        .from("compliance_types")
        .insert({ ...values, code: `CUSTOM_${crypto.randomUUID().slice(0, 8)}`, sort_order: 100 });
  if (error) return { error: error.message };
  return finish("Rule saved. Pending due dates updated.");
}

export async function addException(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = exceptionSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const db = await createClient();
  const { error } = await db.from("compliance_due_exceptions").upsert(parsed.data);
  if (error) return { error: error.message };
  return finish("Month rule saved.");
}

export async function removeException(data: FormData) {
  await requireOwner();
  const parsed = z
    .object({ compliance_id: id, period_month: z.coerce.number().int() })
    .parse(Object.fromEntries(data));
  const db = await createClient();
  const { error } = await db.from("compliance_due_exceptions").delete().match(parsed);
  if (error) throw new Error(error.message);
  await syncFilings();
  revalidatePath("/", "layout");
}

export async function saveType(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = z
    .object({
      id: id.optional(),
      name: z.string().trim().min(1, "Enter the type name").max(40),
      compliance_ids: z.array(id),
    })
    .safeParse({
      id: data.get("id") ?? undefined,
      name: data.get("name"),
      compliance_ids: data.getAll("compliance_id"),
    });
  if (!parsed.success) return firstError(parsed.error);
  const { id: existing, name, compliance_ids } = parsed.data;

  const db = await createClient();
  const { data: type, error } = await (existing
    ? db.from("client_types").update({ name }).eq("id", existing)
    : db.from("client_types").insert({ name })
  )
    .select("id")
    .single();
  if (error) return { error: error.code === "23505" ? "That type already exists" : error.message };

  // Add before removing, so a failure part-way never leaves the type empty.
  if (compliance_ids.length) {
    const { error: addError } = await db
      .from("type_compliances")
      .upsert(compliance_ids.map((compliance_id) => ({ type_id: type.id, compliance_id })));
    if (addError) return { error: addError.message };
  }
  let removal = db.from("type_compliances").delete().eq("type_id", type.id);
  if (compliance_ids.length) removal = removal.not("compliance_id", "in", `(${compliance_ids.join(",")})`);
  const { error: removeError } = await removal;
  if (removeError) return { error: removeError.message };

  return finish("Type saved. Due dates updated.");
}

export async function deleteType(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const db = await createClient();
  const { error } = await db.from("client_types").delete().eq("id", id.parse(data.get("id")));
  if (error) {
    return { error: error.code === "23503" ? "Clients still use this type" : error.message };
  }
  revalidatePath("/", "layout");
  return { message: "Type deleted" };
}

export async function refreshDueDates(): Promise<FormState> {
  await requireOwner();
  try {
    const { added, moved, removed } = await syncFilings();
    revalidatePath("/", "layout");
    return { message: `Done: ${added} added, ${moved} re-dated, ${removed} removed.` };
  } catch (error) {
    return { error: error instanceof Error ? error.message : "Could not update due dates" };
  }
}

export async function saveExtension(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = overrideSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const { compliance_id, period, due_date, reason } = parsed.data;
  const { compliances } = await loadRules();
  const compliance = compliances.find((c) => c.id === compliance_id);
  if (!compliance) return { error: "Choose a compliance" };

  const db = await createClient();
  const { error } = await db.from("due_overrides").upsert({
    compliance_id,
    period_start: periodStartOf(`${period}-01`, compliance.frequency),
    due_date,
    reason,
  });
  if (error) return { error: error.message };
  return finish("Extension applied to all clients.");
}

export async function removeExtension(data: FormData) {
  await requireOwner();
  const parsed = z
    .object({ compliance_id: id, period_start: z.iso.date() })
    .parse(Object.fromEntries(data));
  const db = await createClient();
  const { error } = await db.from("due_overrides").delete().match(parsed);
  if (error) throw new Error(error.message);
  await syncFilings();
  revalidatePath("/", "layout");
}

export async function addHoliday(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = holidaySchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const db = await createClient();
  const { error } = await db.from("holidays").upsert(parsed.data);
  if (error) return { error: error.message };
  revalidatePath("/", "layout");
  return { message: "Holiday saved" };
}

export async function removeHoliday(data: FormData) {
  await requireOwner();
  const db = await createClient();
  const { error } = await db
    .from("holidays")
    .delete()
    .eq("holiday_date", z.iso.date().parse(data.get("holiday_date")));
  if (error) throw new Error(error.message);
  revalidatePath("/", "layout");
}
