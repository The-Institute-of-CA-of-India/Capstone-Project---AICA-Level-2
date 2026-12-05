import "server-only";

import { createClient, type SupabaseClient } from "@supabase/supabase-js";

import { serverEnv } from "@/lib/server-env";

/**
 * Supabase client for server components, route handlers and server actions.
 *
 * Uses the service role key, which bypasses row level security, so it must
 * never reach the browser. The "server-only" import makes the build fail if a
 * client component imports this file.
 *
 * Reads SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY from the environment, or
 * from the repo-root .env (see lib/server-env.ts).
 */

let client: SupabaseClient | null = null;

export function isSupabaseConfigured(): boolean {
  return Boolean(serverEnv("SUPABASE_URL") && serverEnv("SUPABASE_SERVICE_ROLE_KEY"));
}

export function getSupabaseServerClient(): SupabaseClient {
  if (client) return client;

  const url = serverEnv("SUPABASE_URL");
  const key = serverEnv("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !key) {
    throw new Error(
      "Supabase is not configured: set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env",
    );
  }

  client = createClient(url, key, {
    auth: { persistSession: false, autoRefreshToken: false },
    // Next.js keeps fetch() responses in its Data Cache, which served stale
    // query results after the database changed. Always read live data.
    global: { fetch: (input, init) => fetch(input, { ...init, cache: "no-store" }) },
  });
  return client;
}
