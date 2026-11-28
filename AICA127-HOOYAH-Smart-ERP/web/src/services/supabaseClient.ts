import { createClient, SupabaseClient } from '@supabase/supabase-js';

// Local storage keys for Supabase config
const STORAGE_URL_KEY = 'hooyah_education_supabase_url';
const STORAGE_KEY_KEY = 'hooyah_education_supabase_anon_key';

const DEFAULT_SUPABASE_URL = '';

let cachedClient: SupabaseClient | null = null;
let currentUrl = localStorage.getItem(STORAGE_URL_KEY) || DEFAULT_SUPABASE_URL;
let currentKey = localStorage.getItem(STORAGE_KEY_KEY) || '';

export function getSupabaseConfig() {
  return {
    url: currentUrl,
    anonKey: currentKey,
    isConfigured: Boolean(currentUrl && currentKey.startsWith('sb_publishable_'))
  };
}

export function saveSupabaseConfig(url: string, anonKey: string) {
  const cleanUrl = url.trim() || DEFAULT_SUPABASE_URL;
  const cleanKey = anonKey.trim();
  if (!/^https:\/\/[a-z0-9-]+\.supabase\.co$/i.test(cleanUrl)) throw new Error('Enter your isolated Supabase project HTTPS URL, without trailing slash.');
  if (!cleanKey.startsWith('sb_publishable_')) throw new Error('Use only a modern Supabase publishable key; secret and legacy keys are rejected in this educational copy.');
  localStorage.setItem(STORAGE_URL_KEY, cleanUrl);
  localStorage.setItem(STORAGE_KEY_KEY, cleanKey);
  currentUrl = cleanUrl;
  currentKey = cleanKey;
  cachedClient = null; // reset cache
}

export function clearSupabaseConfig() {
  localStorage.removeItem(STORAGE_URL_KEY);
  localStorage.removeItem(STORAGE_KEY_KEY);
  currentUrl = DEFAULT_SUPABASE_URL;
  currentKey = '';
  cachedClient = null;
}

export function getSupabase(): SupabaseClient | null {
  if (!currentUrl || !currentKey.startsWith('sb_publishable_')) return null;
  if (!cachedClient) {
    try {
      cachedClient = createClient(currentUrl, currentKey, {
        auth: { persistSession: true, autoRefreshToken: true }
      });
    } catch (e) {
      console.error('Failed to initialize Supabase client:', e);
      return null;
    }
  }
  return cachedClient;
}
