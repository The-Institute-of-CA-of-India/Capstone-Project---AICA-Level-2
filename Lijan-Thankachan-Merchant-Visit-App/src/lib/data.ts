"use client";
import { useEffect, useState } from "react";
import { supabase } from "./supabase";
import { cacheGet, cacheSet } from "./offline";
import type { Branch, Chain, Product } from "./types";

export interface MasterData { chains: Chain[]; branches: Branch[]; products: Product[] }

/** Chains, branches and products — from the server, cached on the phone for offline use. */
export function useMasterData(includeInactive = false) {
  const [data, setData] = useState<MasterData | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let alive = true;
    (async () => {
      const cached = await cacheGet<MasterData>("master");
      if (cached && alive && !includeInactive) setData(cached);
      const [c, b, p] = await Promise.all([
        supabase.from("chains").select("*").order("sort_order"),
        supabase.from("branches").select("*").order("name"),
        supabase.from("products").select("*").order("sort_order"),
      ]);
      if (c.error || b.error || p.error) return; // offline: keep cache
      const fresh: MasterData = {
        chains: c.data as Chain[],
        branches: (b.data as Branch[]).filter((x) => includeInactive || x.active),
        products: (p.data as Product[]).filter((x) => includeInactive || x.active),
      };
      if (!alive) return;
      setData(fresh);
      if (!includeInactive) cacheSet("master", fresh);
    })();
    return () => { alive = false; };
  }, [includeInactive, version]);

  return { data, reload: () => setVersion((v) => v + 1) };
}
