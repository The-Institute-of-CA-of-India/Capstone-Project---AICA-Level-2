import "server-only";
import { notFound } from "next/navigation";
import type { Client } from "@/lib/data";
import { id } from "@/lib/schemas";
import { createClient } from "@/lib/supabase/server";

export async function loadClient(clientId: string): Promise<Client> {
  if (!id.safeParse(clientId).success) notFound();
  const db = await createClient();
  const { data, error } = await db.from("clients").select("*").eq("id", clientId).maybeSingle();
  if (error) throw new Error(error.message);
  if (!data) notFound();
  return data as Client;
}
