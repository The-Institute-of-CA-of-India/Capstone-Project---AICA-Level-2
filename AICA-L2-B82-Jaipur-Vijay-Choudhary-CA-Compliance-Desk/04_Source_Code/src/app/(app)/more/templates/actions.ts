"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth";
import { unknownPlaceholders } from "@/lib/messaging/templates";
import { id } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";
import { firstError, type FormState } from "@/lib/validation";

const body = z
  .string()
  .trim()
  .min(1, "The message cannot be empty")
  .max(1500, "Keep the message under 1500 characters")
  .transform((v) => v.replace(/\r\n/g, "\n"));

export async function saveTemplate(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = z.object({ id, body }).safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const db = await createClient();
  const { data: template, error } = await db
    .from("templates")
    .select("kind")
    .eq("id", parsed.data.id)
    .single();
  if (error) return { error: error.message };

  const unknown = unknownPlaceholders(parsed.data.body, template.kind);
  if (unknown.length) return { error: `Not a placeholder: ${unknown.map((u) => `{${u}}`).join(", ")}` };

  const { error: saveError } = await db
    .from("templates")
    .update({ body: parsed.data.body })
    .eq("id", parsed.data.id);
  if (saveError) return { error: saveError.message };
  revalidatePath("/more/templates");
  revalidatePath("/remind");
  return { message: "Template saved" };
}

/** Gives a compliance its own message, starting from the default one. */
export async function addTemplate(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const complianceId = id.parse(data.get("compliance_id"));
  const db = await createClient();
  const [compliance, fallback] = await Promise.all([
    db.from("compliance_types").select("code, name").eq("id", complianceId).single(),
    db.from("templates").select("body").eq("key", "default").single(),
  ]);
  if (compliance.error) return { error: compliance.error.message };
  if (fallback.error) return { error: fallback.error.message };
  const { error } = await db.from("templates").insert({
    key: compliance.data.code,
    kind: "compliance",
    name: compliance.data.name,
    body: fallback.data.body,
  });
  if (error) return { error: error.message };
  revalidatePath("/more/templates");
  return { message: "Added. Edit it above." };
}
