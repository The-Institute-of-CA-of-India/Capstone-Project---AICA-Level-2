import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { createDemoClient } from "./demo";

/**
 * Connection settings, in this order:
 *  1. Keys saved in the app's Settings screen (desktop app / any browser)
 *  2. Build-time environment variables (Vercel)
 *  3. Neither → DEMO mode with sample data
 */
export const CONFIG_KEY = "merch-config";
type Cfg = { url: string; anonKey: string };

function readConfig(): Cfg | null {
  if (typeof window !== "undefined") {
    try {
      const c = JSON.parse(localStorage.getItem(CONFIG_KEY) || "null") as Cfg | null;
      if (c?.url && c?.anonKey) return c;
    } catch {}
  }
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL || "";
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "";
  const placeholder = !url || /placeholder|YOUR-PROJECT/i.test(url) || !anonKey || /your-anon|placeholder/i.test(anonKey);
  return placeholder ? null : { url, anonKey };
}

const cfg = readConfig();
export const DEMO = cfg === null;
export const LIVE_URL = cfg?.url ?? null;

export const supabase: SupabaseClient = DEMO
  ? (createDemoClient() as unknown as SupabaseClient)
  : createClient(cfg!.url, cfg!.anonKey, { auth: { persistSession: true, autoRefreshToken: true, storageKey: "merch-auth" } });

export const PHOTO_BUCKET = "visit-photos";

export function saveConfig(c: Cfg | null) {
  if (c) localStorage.setItem(CONFIG_KEY, JSON.stringify({ url: c.url.trim().replace(/\/$/, ""), anonKey: c.anonKey.trim() }));
  else localStorage.removeItem(CONFIG_KEY);
}
