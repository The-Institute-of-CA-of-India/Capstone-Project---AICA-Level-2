import { supabase } from "./supabase";
import type { Plan, StockLine, VisitRow } from "./types";

export interface DashVisit extends VisitRow {
  profiles: { full_name: string } | null;
  stock_checks: StockLine[];
  visit_photos: { id: string; storage_path: string; kind: string; taken_at: string; lat: number | null; lng: number | null }[];
}
export interface DashAlert {
  id: string; visit_id: string; branch_id: string; product_id: string; created_at: string; resolved_at: string | null;
}

export async function loadVisits(from: string, to: string) {
  const { data, error } = await supabase
    .from("visits")
    .select("*, profiles(full_name), stock_checks(product_id,status,facings,note,shelf_packs,store_packs,order_packs,nearest_expiry,shelf_price), visit_photos(id,storage_path,kind,taken_at,lat,lng)")
    .gte("visit_date", from).lte("visit_date", to)
    .order("checkin_at", { ascending: false })
    .limit(3000);
  if (error) throw error;
  return data as unknown as DashVisit[];
}

export async function loadOpenAlerts() {
  const { data } = await supabase.from("alerts").select("*").is("resolved_at", null).order("created_at", { ascending: false }).limit(200);
  return (data ?? []) as DashAlert[];
}

export async function loadPlans(from: string, to: string) {
  const { data } = await supabase.from("visit_plans").select("*").gte("plan_date", from).lte("plan_date", to).order("seq").limit(5000);
  return (data ?? []) as Plan[];
}

export async function loadSalesmen() {
  const { data } = await supabase.from("profiles").select("id, full_name, active, role").eq("role", "salesman").order("full_name");
  return (data ?? []) as { id: string; full_name: string; active: boolean; role: string }[];
}

/** Planned vs. done for a set of plans and visits. */
export function planStats(plans: Plan[], visits: { salesman_id: string; branch_id: string; visit_date: string; plan_id: string | null }[]) {
  const done = new Set(visits.map((v) => `${v.visit_date}|${v.salesman_id}|${v.branch_id}`));
  const planKeys = new Set(plans.map((p) => `${p.plan_date}|${p.salesman_id}|${p.branch_id}`));
  const completed = plans.filter((p) => done.has(`${p.plan_date}|${p.salesman_id}|${p.branch_id}`)).length;
  const unplanned = visits.filter((v) => !planKeys.has(`${v.visit_date}|${v.salesman_id}|${v.branch_id}`)).length;
  return { planned: plans.length, completed, missed: plans.length - completed, unplanned, pct: plans.length ? Math.round((completed / plans.length) * 100) : null };
}
