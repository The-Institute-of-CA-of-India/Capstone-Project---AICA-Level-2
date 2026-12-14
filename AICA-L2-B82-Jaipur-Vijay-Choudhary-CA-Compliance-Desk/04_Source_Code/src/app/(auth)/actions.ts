"use server";

import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";
import {
  confirmSchema,
  emailSchema,
  firstError,
  type FormState,
  loginSchema,
  newPasswordSchema,
} from "@/lib/validation";

export async function signIn(_: FormState, data: FormData): Promise<FormState> {
  const parsed = loginSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const supabase = await createClient();
  const { error } = await supabase.auth.signInWithPassword(parsed.data);
  if (error) return { error: "Email or password is incorrect" };
  redirect("/today");
}

export async function requestReset(_: FormState, data: FormData): Promise<FormState> {
  const parsed = emailSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const supabase = await createClient();
  await supabase.auth.resetPasswordForEmail(parsed.data.email);
  // Same answer either way, so this cannot be used to find who has an account.
  return { message: "If that email has an account, a reset link is on its way." };
}

/** Uses the emailed link only on a button press, so mail scanners cannot spend it. */
export async function confirmLink(_: FormState, data: FormData): Promise<FormState> {
  const parsed = confirmSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return { error: "This link is not valid." };
  const supabase = await createClient();
  const { error } = await supabase.auth.verifyOtp(parsed.data);
  if (error) return { error: "This link has expired or was already used. Ask for a new one." };
  redirect("/set-password");
}

export async function setPassword(_: FormState, data: FormData): Promise<FormState> {
  const parsed = newPasswordSchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const supabase = await createClient();
  const { error } = await supabase.auth.updateUser({ password: parsed.data.password });
  if (error) return { error: error.message };
  redirect("/today");
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut({ scope: "local" });
  redirect("/login");
}
