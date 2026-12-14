"use server";

// Nothing here may log form data, decrypted values or error objects that could
// contain them.
import { createClient as createVerifier } from "@supabase/supabase-js";
import { revalidatePath } from "next/cache";
import { requireOwner } from "@/lib/auth";
import { id, loginEntrySchema } from "@/lib/schemas";
import { supabasePublishableKey, supabaseUrl } from "@/lib/supabase/env";
import { createClient } from "@/lib/supabase/server";
import { open, parseKey, type Sealed, seal, type Secret } from "@/lib/vault/crypto";
import { firstError, type FormState } from "@/lib/validation";

const MAX_FAILURES = 5;

function vaultKey(): Buffer | { error: string } {
  try {
    return parseKey(process.env.VAULT_KEY);
  } catch (error) {
    return { error: (error as Error).message };
  }
}

export async function addLogin(_: FormState, data: FormData): Promise<FormState> {
  await requireOwner();
  const parsed = loginEntrySchema.safeParse(Object.fromEntries(data));
  if (!parsed.success) return firstError(parsed.error);
  const key = vaultKey();
  if ("error" in key) return key;

  const { client_id, label, username, password } = parsed.data;
  const entryId = crypto.randomUUID();
  const sealed = seal({ username, password }, { id: entryId, client_id }, key);
  const db = await createClient();
  const { error } = await db.rpc("vault_save", {
    p_id: entryId,
    p_client_id: client_id,
    p_label: label,
    p_ciphertext: sealed.ciphertext,
    p_iv: sealed.iv,
    p_auth_tag: sealed.auth_tag,
    p_key_version: sealed.key_version,
  });
  if (error) return { error: error.message };
  revalidatePath(`/clients/${client_id}`);
  return { message: "Saved, encrypted" };
}

export type RevealState = { error?: string; secret?: Secret };

/** Asks for the owner's password again, and the database logs each opening. */
export async function revealLogin(_: RevealState, data: FormData): Promise<RevealState> {
  await requireOwner();
  const entryId = id.parse(data.get("id"));
  const password = data.get("password");
  if (typeof password !== "string" || !password) return { error: "Enter your password" };
  const key = vaultKey();
  if ("error" in key) return key;

  const db = await createClient();
  const failures = await db.rpc("vault_recent_failures");
  if (failures.error) return { error: failures.error.message };
  if (failures.data >= MAX_FAILURES) {
    return { error: "Too many wrong passwords. Try again in 15 minutes." };
  }

  const { data: claims } = await db.auth.getClaims();
  const email = claims?.claims.email;
  if (!email) return { error: "Sign in again" };

  // A separate, throwaway session, so the current one is not disturbed.
  const verifier = createVerifier(supabaseUrl(), supabasePublishableKey(), {
    auth: { persistSession: false, autoRefreshToken: false },
  });
  const check = await verifier.auth.signInWithPassword({ email, password });
  if (check.error) {
    if (check.error.code !== "invalid_credentials") return { error: "Could not check your password" };
    await db.rpc("vault_failed_attempt");
    return { error: "Wrong password" };
  }
  await verifier.auth.signOut({ scope: "local" });

  const { data: rows, error } = await db.rpc("vault_open", { p_id: entryId });
  if (error) return { error: error.message };
  const entry = (rows as (Sealed & { id: string; client_id: string })[])[0];
  if (!entry) return { error: "This entry no longer exists" };
  try {
    return { secret: open(entry, entry, key) };
  } catch {
    return { error: "Could not decrypt. Is VAULT_KEY the same as when this was saved?" };
  }
}

export async function deleteLogin(data: FormData) {
  await requireOwner();
  const db = await createClient();
  const { error } = await db.rpc("vault_delete", { p_id: id.parse(data.get("id")) });
  if (error) throw new Error(error.message);
  revalidatePath(`/clients/${id.parse(data.get("client_id"))}`);
}
