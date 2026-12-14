import "server-only";
import { redirect } from "next/navigation";
import { cache } from "react";
import { createClient } from "./supabase/server";

export type Role = "owner" | "staff";
export type Profile = { id: string; full_name: string; email: string; role: Role; active: boolean };

export const getProfile = cache(async (): Promise<Profile | null> => {
  const supabase = await createClient();
  const { data: claims } = await supabase.auth.getClaims();
  const userId = claims?.claims.sub;
  if (!userId) return null;
  const { data } = await supabase
    .from("profiles")
    .select("id, full_name, email, role, active")
    .eq("id", userId)
    .maybeSingle();
  return data as Profile | null;
});

export async function requireMember(): Promise<Profile> {
  const profile = await getProfile();
  if (!profile?.active) redirect("/no-access");
  return profile;
}

export async function requireOwner(): Promise<Profile> {
  const profile = await requireMember();
  if (profile.role !== "owner") redirect("/today");
  return profile;
}
