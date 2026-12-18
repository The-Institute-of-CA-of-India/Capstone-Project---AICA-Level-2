"use client";
import { supabase } from "./supabase";
import { cacheGet, cacheSet } from "./offline";
import type { Plan } from "./types";

/** Today's plan for the signed-in salesman. Cached so it works with no signal. */
export async function loadMyPlan(userId: string, date: string): Promise<Plan[]> {
  const key = `plan:${userId}:${date}`;
  const { data, error } = await supabase.from("visit_plans").select("*")
    .eq("salesman_id", userId).eq("plan_date", date).order("seq");
  if (error) return (await cacheGet<Plan[]>(key)) ?? [];
  await cacheSet(key, data);
  return data as Plan[];
}
