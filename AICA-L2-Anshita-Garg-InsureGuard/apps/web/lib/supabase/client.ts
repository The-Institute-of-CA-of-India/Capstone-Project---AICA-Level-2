import { createClient, type SupabaseClient } from "@supabase/supabase-js";

/**
 * Supabase client for client components (runs in the browser).
 *
 * Uses only the public anon key, so row level security applies: signed-in
 * users can read, nobody can write. Never use the service_role key here;
 * server code uses lib/supabase/server.ts instead.
 *
 * Reads NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY from
 * apps/web/.env.local. Next.js inlines only NEXT_PUBLIC_* variables into
 * browser code.
 */

let client: SupabaseClient | null = null;

export function getSupabaseBrowserClient(): SupabaseClient {
  if (client) return client;

  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!url || !anonKey) {
    throw new Error(
      "Supabase is not configured: set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY in apps/web/.env.local",
    );
  }

  client = createClient(url, anonKey);
  return client;
}
