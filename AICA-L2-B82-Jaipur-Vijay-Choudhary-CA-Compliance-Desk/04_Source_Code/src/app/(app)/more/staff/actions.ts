"use server";

import { revalidatePath } from "next/cache";
import { z } from "zod";
import { requireOwner } from "@/lib/auth";
import { createAdminClient } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";
import { firstError, type FormState, inviteSchema } from "@/lib/validation";

export async function inviteStaff(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = inviteSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);

  const admin = createAdminClient();
  const { data: invited, error } = await admin.auth.admin.inviteUserByEmail(parsed.data.email);
  if (error) return { error: error.message };

  // Activate with the signed-in owner's own permissions, so the audit log names them.
  const supabase = await createClient();
  const { error: profileError } = await supabase
    .from("profiles")
    .update({ full_name: parsed.data.full_name, role: "staff", active: true })
    .eq("id", invited.user.id);
  if (profileError) return { error: profileError.message };

  revalidatePath("/more/staff");
  return { message: `Invitation sent to ${parsed.data.email}` };
}

export async function setStaffActive(data: FormData) {
  await requireOwner();
  const { id, active } = z
    .object({ id: z.uuid(), active: z.enum(["true", "false"]) })
    .parse(Object.fromEntries(data));
  const supabase = await createClient();
  const { error } = await supabase
    .from("profiles")
    .update({ active: active === "true" })
    .eq("id", id)
    .eq("role", "staff");
  if (error) throw new Error(error.message);
  revalidatePath("/more/staff");
}
