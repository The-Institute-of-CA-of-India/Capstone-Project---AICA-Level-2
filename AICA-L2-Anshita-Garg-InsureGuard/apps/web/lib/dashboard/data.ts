import "server-only";

import { serverEnv } from "@/lib/server-env";
import { getSupabaseServerClient } from "@/lib/supabase/server";

import type { ClaimRow, DashboardRows, LayerRow, PolicyRow, PremiumRow } from "./compute";

type Named = { name: string } | { name: string }[] | null;

/** PostgREST returns a many-to-one embed as an object (typed loosely as object or array). */
function nameOf(embed: Named): string | null {
  if (!embed) return null;
  return Array.isArray(embed) ? (embed[0]?.name ?? null) : embed.name;
}

function fail(table: string, message: string): never {
  throw new Error(`Could not load ${table} from Supabase: ${message}`);
}

/**
 * Loads the rows the dashboard needs, in parallel, using the server-only
 * service-role client. The data set is small (tens of policies, hundreds of
 * claims); move aggregation into SQL views if it grows past ~1,000 rows a table.
 */
export async function fetchDashboardRows(): Promise<DashboardRows> {
  const db = getSupabaseServerClient();

  const [policies, premiums, layers, claims] = await Promise.all([
    db
      .from("policies")
      .select(
        "id, policy_no, insured_entity, period_start, period_end, status, policy_classes(name), brokers(name)",
      ),
    db.from("premium_history").select("policy_id, financial_year, premium, sum_insured"),
    db.from("policy_layers").select("policy_id, role, share_pct, insurers(name)"),
    db.from("claims").select("id, status, date_of_loss, reserve, paid").neq("status", "draft"),
  ]);

  if (policies.error) fail("policies", policies.error.message);
  if (premiums.error) fail("premium_history", premiums.error.message);
  if (layers.error) fail("policy_layers", layers.error.message);
  if (claims.error) fail("claims", claims.error.message);

  return {
    policies: policies.data.map(
      (p): PolicyRow => ({
        id: p.id,
        policy_no: p.policy_no,
        insured_entity: p.insured_entity,
        period_start: p.period_start,
        period_end: p.period_end,
        status: p.status,
        class_name: nameOf(p.policy_classes as Named),
        broker_name: nameOf(p.brokers as Named),
      }),
    ),
    premiums: premiums.data.map(
      (r): PremiumRow => ({
        policy_id: r.policy_id,
        financial_year: r.financial_year,
        premium: Number(r.premium),
        sum_insured: r.sum_insured === null ? null : Number(r.sum_insured),
      }),
    ),
    layers: layers.data.map(
      (l): LayerRow => ({
        policy_id: l.policy_id,
        role: l.role,
        share_pct: Number(l.share_pct),
        insurer_name: nameOf(l.insurers as Named),
      }),
    ),
    claims: claims.data.map(
      (c): ClaimRow => ({
        id: c.id,
        status: c.status,
        date_of_loss: c.date_of_loss,
        reserve: Number(c.reserve),
        paid: Number(c.paid),
      }),
    ),
  };
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

function isValidIso(s: string | undefined): s is string {
  if (!s || !ISO_DATE.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().startsWith(s);
}

/** Today's date in India, as YYYY-MM-DD. */
function todayInIndia(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());
}

/**
 * The date the dashboard is calculated "as at":
 * ?asOf=YYYY-MM-DD in the URL, else INSUREGUARD_AS_OF from the environment,
 * else today (India time).
 */
export function resolveAsOf(param: string | string[] | undefined): {
  asOf: string;
  source: "url" | "env" | "today";
} {
  const fromUrl = Array.isArray(param) ? param[0] : param;
  if (isValidIso(fromUrl)) return { asOf: fromUrl, source: "url" };
  const fromEnv = serverEnv("INSUREGUARD_AS_OF");
  if (isValidIso(fromEnv)) return { asOf: fromEnv, source: "env" };
  return { asOf: todayInIndia(), source: "today" };
}
