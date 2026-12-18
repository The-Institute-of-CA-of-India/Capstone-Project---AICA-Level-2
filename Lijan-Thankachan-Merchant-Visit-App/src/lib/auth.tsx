"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "./supabase";
import type { Profile } from "./types";

type Ctx = { session: Session | null; profile: Profile | null; loading: boolean; signOut: () => Promise<void> };
const AuthCtx = createContext<Ctx>({ session: null, profile: null, loading: true, signOut: async () => {} });

const PROFILE_KEY = "merch-profile";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    const loadProfile = async (s: Session | null) => {
      if (!s) { setProfile(null); return; }
      try {
        const cached = localStorage.getItem(PROFILE_KEY);
        if (cached) { const p = JSON.parse(cached) as Profile; if (p.id === s.user.id) setProfile(p); }
      } catch {}
      const { data } = await supabase.from("profiles").select("*").eq("id", s.user.id).single();
      if (data && alive) {
        setProfile(data as Profile);
        try { localStorage.setItem(PROFILE_KEY, JSON.stringify(data)); } catch {}
      }
    };
    supabase.auth.getSession().then(async ({ data }) => {
      if (!alive) return;
      setSession(data.session);
      await loadProfile(data.session);
      setLoading(false);
    });
    const { data: sub } = supabase.auth.onAuthStateChange((_e, s) => { setSession(s); loadProfile(s); });
    return () => { alive = false; sub.subscription.unsubscribe(); };
  }, []);

  const signOut = async () => {
    try { localStorage.removeItem(PROFILE_KEY); } catch {}
    await supabase.auth.signOut();
    window.location.href = "/login";
  };

  return <AuthCtx.Provider value={{ session, profile, loading, signOut }}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
