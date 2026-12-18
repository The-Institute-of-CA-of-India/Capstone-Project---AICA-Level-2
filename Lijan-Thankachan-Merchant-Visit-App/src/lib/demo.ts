"use client";
/**
 * DEMO MODE: an in-browser stand-in for Supabase with realistic sample data.
 * Used automatically when no Supabase keys are configured, so the app can be
 * explored (desktop app, first run) without any accounts. Data is kept in this
 * browser/app only. "Reset demo data" in Settings starts fresh.
 */
import { get, set } from "idb-keyval";
import BRANCHES from "./demo-branches.json";

type Row = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
type DB = Record<string, Row[]>;

const DB_KEY = "merch-demo-db-v2";
const SESSION_KEY = "merch-demo-session";
const TZ = "Asia/Kuwait";

// ---------------------------------------------------------------- sample data
const AREA: Record<string, [number, number]> = {
  "Al Rai": [29.2985, 47.9325], Dajeej: [29.2605, 47.9655], Salmiya: [29.3335, 48.0745], Fahaheel: [29.0825, 48.1305],
  Qurain: [29.2005, 48.0705], Egaila: [29.1735, 48.1005], Jahra: [29.3445, 47.6675], Hawally: [29.3365, 48.0285],
  Khaitan: [29.2805, 47.9725], Farwaniya: [29.2775, 47.9585], "Kuwait City": [29.3725, 47.9785], "Jaber Al Ahmad": [29.3285, 47.7655],
  Jleeb: [29.2545, 47.9365], Mahboula: [29.1505, 48.1205], Mangaf: [29.1005, 48.1265], Riggae: [29.3125, 47.9355],
  "Sabah Al Salem": [29.2605, 48.0805], Sulaibiya: [29.2735, 47.8205], Shuwaikh: [29.3505, 47.9325], Mirqab: [29.3705, 47.9835],
  Shaab: [29.3505, 48.0205], Salwa: [29.2905, 48.0805], Ahmadi: [29.0805, 48.0855], "Hessah Al Mubarak": [29.3585, 47.9755], "Al Mutlaa": [29.4505, 47.6505],
};
const CHAINS = [
  { id: "ch-lulu", name: "Lulu Hypermarket", name_ar: "لولو هايبرماركت", color: "#16a34a", sort_order: 1 },
  { id: "ch-grand", name: "Grand Hyper", name_ar: "جراند هايبر", color: "#dc2626", sort_order: 2 },
  { id: "ch-city", name: "City Hypermarket", name_ar: "سيتي هايبرماركت", color: "#2563eb", sort_order: 3 },
  { id: "ch-nasser", name: "Al Nasser Hypermarket", name_ar: "النصر هايبر ماركت", color: "#9333ea", sort_order: 4 },
  { id: "ch-max", name: "HyperMax", name_ar: "هايبر ماكس", color: "#ea580c", sort_order: 5 },
];
export const DEMO_USERS = [
  { id: "u-director", email: "director@demo", full_name: "Sales Director", role: "director", phone: null },
  { id: "u-finance", email: "finance@demo", full_name: "Finance Director", role: "viewer", phone: null },
  { id: "u-ahmed", email: "ahmed@demo", full_name: "Ahmed Hassan", role: "salesman", phone: "+965 5000 1001" },
  { id: "u-rakesh", email: "rakesh@demo", full_name: "Rakesh Nair", role: "salesman", phone: "+965 5000 1002" },
  { id: "u-mohammed", email: "mohammed@demo", full_name: "Mohammed Ali", role: "salesman", phone: "+965 5000 1003" },
  { id: "u-joseph", email: "joseph@demo", full_name: "Joseph Thomas", role: "salesman", phone: "+965 5000 1004" },
];
const SALES = DEMO_USERS.filter((u) => u.role === "salesman").map((u) => u.id);

const uuid = () => crypto.randomUUID();
const kdate = (d: Date) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(d);
const addDays = (ymd: string, n: number) => { const d = new Date(ymd + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
/** Kuwait wall-clock time on a date → ISO (UTC). */
const at = (ymd: string, h: number, m: number) => new Date(`${ymd}T${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:00+03:00`).toISOString();
let seedN = 7;
const rnd = () => { seedN = (seedN * 16807) % 2147483647; return (seedN - 1) / 2147483646; };
const pick = <T,>(a: T[]) => a[Math.floor(rnd() * a.length)];

function buildSeed(): DB {
  seedN = 7;
  const chainByName = new Map(CHAINS.map((c) => [c.name, c.id]));
  const branches: Row[] = (BRANCHES as [string, string, string, string, boolean][]).map(([chain, name, area, name_ar, active], i) => {
    const [la, ln] = AREA[area] ?? [29.31, 47.98];
    return { id: `br-${i}`, chain_id: chainByName.get(chain), name, name_ar, area, lat: la + ((i % 5) - 2) * 0.0021, lng: ln + ((i % 3) - 1) * 0.0018, radius_m: 200, active, created_at: new Date().toISOString() };
  });
  const products = [
    { id: "pr-200", name: "200 ml × 20", name_ar: "٢٠٠ مل × ٢٠", size_ml: 200, pack_size: 20, sku_code: null, sort_order: 1, active: true },
    { id: "pr-330", name: "330 ml × 20", name_ar: "٣٣٠ مل × ٢٠", size_ml: 330, pack_size: 20, sku_code: null, sort_order: 2, active: true },
  ];
  const profiles = DEMO_USERS.map((u) => ({ id: u.id, full_name: u.full_name, phone: u.phone, role: u.role, active: true }));

  // Each salesman owns a territory; weekly routine = 6 branches per working day (Sun–Thu)
  const act = branches.filter((b) => b.active);
  const territories: Row[][] = [[], [], [], []];
  const zone = (b: Row) => (b.lng < 47.9 ? 3 : b.lat < 29.2 ? 2 : b.lng > 48.0 ? 1 : 0);
  act.forEach((b) => territories[zone(b)].push(b));
  const plan_templates: Row[] = [];
  SALES.forEach((sid, s) => {
    const list = territories[s];
    [0, 1, 2, 3, 4].forEach((wd) => {
      for (let k = 0; k < Math.min(6, list.length); k++) {
        const b = list[(wd * 3 + k) % list.length];
        if (!plan_templates.some((t) => t.salesman_id === sid && t.weekday === wd && t.branch_id === b.id))
          plan_templates.push({ id: uuid(), salesman_id: sid, weekday: wd, branch_id: b.id, seq: k + 1 });
      }
    });
  });

  const today = kdate(new Date());
  const visit_plans: Row[] = [], visits: Row[] = [], stock_checks: Row[] = [], visit_photos: Row[] = [], alerts: Row[] = [];
  const notes = ["Check the new chiller display", "Ask manager about end-cap for Ramadan", null, null, null, "Count back-store packs carefully", null];
  const comps = ["Competitor running 2+1 offer on 330 ml", "New competitor flavour on eye-level shelf", "Competitor price cut to 1.950 KD", null, null, null];
  const feedback = ["Asked for 10 more packs before the weekend", "Happy with the display, wants POS material", "Delivery came late last week", null, null];

  for (let back = 29; back >= -7; back--) {
    const day = addDays(today, -back);
    const wd = new Date(day + "T12:00:00Z").getUTCDay();
    if (wd === 5 || wd === 6) continue; // Fri/Sat off
    SALES.forEach((sid, s) => {
      const tpl = plan_templates.filter((t) => t.salesman_id === sid && t.weekday === wd).sort((a, b) => a.seq - b.seq);
      let h = 8, m = 5 + s * 6;
      tpl.forEach((t, k) => {
        const planId = uuid();
        visit_plans.push({ id: planId, plan_date: day, salesman_id: sid, branch_id: t.branch_id, seq: t.seq, note: k === 1 ? pick(notes) : null, created_by: "u-director", created_at: at(day, 7, 0) });
        // today: only visits that already happened; past: ~85% completion
        const inT = at(day, h, m);
        const dur = 12 + Math.floor(rnd() * 16);
        const outT = new Date(new Date(inT).getTime() + dur * 60000).toISOString();
        const happened = back < 0 ? false : back === 0 ? new Date(outT).getTime() < Date.now() : rnd() < 0.86;
        if (happened) addVisit(day, sid, t.branch_id, planId, inT, outT, back === 0);
        m += dur + 22 + Math.floor(rnd() * 18); while (m >= 60) { h++; m -= 60; }
      });
      if (back > 0 && rnd() < 0.15) { // occasional unplanned visit
        const b = pick(territories[s]);
        addVisit(day, sid, b.id, null, at(day, 16, 10), at(day, 16, 31), false);
      }
    });
  }

  function addVisit(day: string, sid: string, branchId: string, planId: string | null, inT: string, outT: string, isToday: boolean) {
    const b = branches.find((x) => x.id === branchId)!;
    const id = uuid();
    const oos = rnd() < 0.12, low = rnd() < 0.2;
    visits.push({
      id, salesman_id: sid, branch_id: branchId, visit_date: day, checkin_at: inT, checkout_at: outT,
      checkin_lat: b.lat + 0.0003, checkin_lng: b.lng + 0.0002, checkin_accuracy_m: 8 + Math.floor(rnd() * 20), distance_m: 20 + Math.floor(rnd() * 90),
      location_status: "verified", notes: rnd() < 0.15 ? "Shelf re-arranged, old stock moved to front" : null, status: "completed",
      submitted_at: outT, synced_offline: rnd() < 0.08, plan_id: planId, shelf_rating: 3 + Math.floor(rnd() * 3), promo_display: rnd() < 0.4,
      competitor_notes: rnd() < 0.3 ? pick(comps) : null, manager_feedback: rnd() < 0.3 ? pick(feedback) : null,
      director_comment: !isToday && rnd() < 0.2 ? "Good work, keep the chiller full" : null, reviewed_by: null, reviewed_at: null,
    });
    products.forEach((p, pi) => {
      const status = pi === 1 && oos ? "out_of_stock" : low && pi === 0 ? "low" : "available";
      const shelf = status === "out_of_stock" ? 0 : status === "low" ? 1 + Math.floor(rnd() * 3) : 5 + Math.floor(rnd() * 10);
      stock_checks.push({
        id: uuid(), visit_id: id, product_id: p.id, status, facings: status === "out_of_stock" ? 0 : 4 + Math.floor(rnd() * 6), note: null,
        shelf_packs: shelf, store_packs: Math.floor(rnd() * 15), order_packs: status !== "available" ? 10 + Math.floor(rnd() * 3) * 5 : rnd() < 0.2 ? 5 : 0,
        nearest_expiry: addDays(day, 20 + Math.floor(rnd() * 200)), shelf_price: p.size_ml === 200 ? 2.25 : 3.1,
      });
      if (status === "out_of_stock") alerts.push({ id: uuid(), visit_id: id, branch_id: branchId, product_id: p.id, kind: "out_of_stock", created_at: outT, resolved_at: day < addDays(today, -2) ? outT : null });
    });
    (["shelf", "display"] as const).forEach((kind, i) => visit_photos.push({
      id: uuid(), visit_id: id, storage_path: `demo/${id}/${i}.svg`, kind, taken_at: new Date(new Date(inT).getTime() + (4 + i * 5) * 60000).toISOString(),
      lat: b.lat + 0.0003, lng: b.lng + 0.0002, accuracy_m: 10,
    }));
  }

  return { chains: CHAINS.map((c) => ({ ...c })), branches, products, profiles, plan_templates, visit_plans, visits, stock_checks, visit_photos, alerts, _meta: [{ seeded: today }] };
}

// ---------------------------------------------------------------- storage
let cache: DB | null = null;
async function db(): Promise<DB> {
  if (cache) return cache;
  const saved = (await get(DB_KEY)) as DB | undefined;
  // re-seed each new day so "today" always has live-looking data
  cache = saved && saved._meta?.[0]?.seeded === kdate(new Date()) ? saved : buildSeed();
  if (cache !== saved) await set(DB_KEY, cache);
  return cache;
}
const persist = () => cache && set(DB_KEY, cache);
export async function resetDemo() { cache = buildSeed(); await set(DB_KEY, cache); }

// ---------------------------------------------------------------- query builder
type Filter = (r: Row) => boolean;
class Query implements PromiseLike<{ data: any; error: any; count?: number }> { // eslint-disable-line @typescript-eslint/no-explicit-any
  private filters: Filter[] = [];
  private op: "select" | "insert" | "upsert" | "update" | "delete" = "select";
  private payload: Row[] | Row | null = null;
  private opts: { onConflict?: string; ignoreDuplicates?: boolean } = {};
  private sel = "*";
  private ord: { col: string; asc: boolean }[] = [];
  private lim: number | null = null;
  private one = false;
  private returning = false;
  constructor(private table: string) {}

  select(s = "*") { if (this.op === "select") this.sel = s; else this.returning = true; return this; }
  insert(rows: Row | Row[]) { this.op = "insert"; this.payload = rows; return this; }
  upsert(rows: Row | Row[], o: { onConflict?: string; ignoreDuplicates?: boolean } = {}) { this.op = "upsert"; this.payload = rows; this.opts = o; return this; }
  update(patch: Row) { this.op = "update"; this.payload = patch; return this; }
  delete() { this.op = "delete"; return this; }
  eq(c: string, v: unknown) { this.filters.push((r) => r[c] === v); return this; }
  neq(c: string, v: unknown) { this.filters.push((r) => r[c] !== v); return this; }
  gte(c: string, v: string) { this.filters.push((r) => r[c] >= v); return this; }
  lte(c: string, v: string) { this.filters.push((r) => r[c] <= v); return this; }
  is(c: string, v: null) { this.filters.push((r) => (r[c] ?? null) === v); return this; }
  in(c: string, vs: unknown[]) { this.filters.push((r) => vs.includes(r[c])); return this; }
  order(col: string, o: { ascending?: boolean } = {}) { this.ord.push({ col, asc: o.ascending !== false }); return this; }
  limit(n: number) { this.lim = n; return this; }
  single() { this.one = true; return this; }
  maybeSingle() { this.one = true; return this; }

  then<A = any, B = never>(ok?: ((v: any) => A | PromiseLike<A>) | null, bad?: ((e: any) => B | PromiseLike<B>) | null): PromiseLike<A | B> { // eslint-disable-line @typescript-eslint/no-explicit-any
    return this.run().then(ok, bad);
  }

  private async run() {
    const d = await db();
    const t = (d[this.table] ??= []);
    const match = (r: Row) => this.filters.every((f) => f(r));
    try {
      if (this.op === "select") {
        let rows = t.filter(match).map((r) => this.expand(d, r));
        for (const o of [...this.ord].reverse()) rows.sort((a, b) => (a[o.col] > b[o.col] ? 1 : a[o.col] < b[o.col] ? -1 : 0) * (o.asc ? 1 : -1));
        if (this.lim != null) rows = rows.slice(0, this.lim);
        if (this.one) return rows[0] ? { data: rows[0], error: null } : { data: null, error: { message: "Row not found" } };
        return { data: rows, error: null };
      }
      if (this.op === "delete") { d[this.table] = t.filter((r) => !match(r)); persist(); return { data: null, error: null }; }
      if (this.op === "update") {
        t.filter(match).forEach((r) => Object.assign(r, this.payload)); persist();
        return { data: null, error: null };
      }
      const rows = (Array.isArray(this.payload) ? this.payload : [this.payload!]).map((r) => ({ ...defaults(this.table), ...r }));
      const keys = (this.opts.onConflict ?? (this.op === "insert" ? "" : "id")).split(",").filter(Boolean);
      const uniq = UNIQUE[this.table] ?? [];
      const out: Row[] = [];
      for (const r of rows) {
        const sameKey = (k: string[]) => (x: Row) => k.length > 0 && k.every((c) => x[c] === r[c]);
        const existing = t.find(sameKey(keys)) ?? (this.op === "upsert" ? t.find(sameKey(["id"])) : undefined);
        const clash = uniq.some((u) => t.some(sameKey(u)));
        if (this.op === "insert" && (clash || t.some(sameKey(["id"])))) return { data: null, error: { message: "duplicate key value violates unique constraint" } };
        if (existing) { if (!this.opts.ignoreDuplicates) Object.assign(existing, r); out.push(existing); }
        else if (!clash) { t.push(r); out.push(r); afterInsert(d, this.table, r); }
      }
      persist();
      return { data: this.returning ? out : null, error: null };
    } catch (e) {
      return { data: null, error: { message: (e as Error).message } };
    }
  }

  private expand(d: DB, r: Row): Row {
    if (this.table !== "visits" || !this.sel.includes("(")) return { ...r };
    const x: Row = { ...r };
    if (this.sel.includes("profiles(")) { const p = d.profiles.find((p) => p.id === r.salesman_id); x.profiles = p ? { full_name: p.full_name } : null; }
    if (this.sel.includes("stock_checks(")) x.stock_checks = d.stock_checks.filter((s) => s.visit_id === r.id).map((s) => ({ ...s }));
    if (this.sel.includes("visit_photos(")) x.visit_photos = d.visit_photos.filter((p) => p.visit_id === r.id).map((p) => ({ ...p }));
    return x;
  }
}

const UNIQUE: Record<string, string[][]> = {
  chains: [["name"]], branches: [["chain_id", "name"]], stock_checks: [["visit_id", "product_id"]],
  visit_plans: [["plan_date", "salesman_id", "branch_id"]], plan_templates: [["salesman_id", "weekday", "branch_id"]], alerts: [["visit_id", "product_id"]],
};
function defaults(table: string): Row {
  const now = new Date().toISOString();
  const base: Row = { id: uuid() };
  if (table === "branches") return { ...base, radius_m: 200, active: true, lat: null, lng: null, created_at: now };
  if (table === "products") return { ...base, active: true, pack_size: 20, sort_order: 0 };
  if (table === "visits") return { ...base, submitted_at: now, status: "completed", salesman_id: currentUserId() };
  if (table === "visit_plans") return { ...base, created_at: now, created_by: currentUserId(), note: null };
  if (table === "chains") return { ...base, color: "#0f766e", sort_order: 0 };
  return base;
}
function afterInsert(d: DB, table: string, r: Row) {
  if (table === "stock_checks" && r.status === "out_of_stock") {
    const v = d.visits.find((x) => x.id === r.visit_id);
    if (v && !d.alerts.some((a) => a.visit_id === r.visit_id && a.product_id === r.product_id))
      d.alerts.push({ id: uuid(), visit_id: r.visit_id, branch_id: v.branch_id, product_id: r.product_id, kind: "out_of_stock", created_at: new Date().toISOString(), resolved_at: null });
    bus.post("alerts");
  }
  if (table === "visits") bus.post("visits");
}

// ---------------------------------------------------------------- realtime (between windows of this app)
const bus = {
  ch: typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("merch-demo") : null,
  listeners: new Set<(t: string) => void>(),
  post(t: string) { this.ch?.postMessage(t); this.listeners.forEach((l) => l(t)); },
};
bus.ch?.addEventListener("message", (e) => { cache = null; bus.listeners.forEach((l) => l(e.data)); });

// ---------------------------------------------------------------- auth
function currentUserId(): string | null {
  try { return JSON.parse(localStorage.getItem(SESSION_KEY) || "null")?.user?.id ?? null; } catch { return null; }
}
function sessionFor(u: (typeof DEMO_USERS)[number]) {
  return { access_token: "demo", refresh_token: "demo", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
    user: { id: u.id, email: u.email, aud: "authenticated", role: "authenticated", app_metadata: {}, user_metadata: {}, created_at: "2026-01-01T00:00:00Z" } };
}
const authListeners = new Set<(e: string, s: unknown) => void>();

// ---------------------------------------------------------------- placeholder photos
function demoPhoto(path: string, d: DB): string {
  const vid = path.split("/")[1];
  const v = d.visits.find((x) => x.id === vid);
  const b = v && d.branches.find((x) => x.id === v.branch_id);
  const sm = v && d.profiles.find((x) => x.id === v.salesman_id);
  const kind = path.endsWith("1.svg") ? "display" : "shelf";
  const time = v ? new Date(v.checkin_at).toLocaleString("en-GB", { timeZone: TZ }) : "";
  const cols = ["#dc2626", "#16a34a", "#f59e0b", "#2563eb", "#0d9488"];
  let bottles = "";
  for (let row = 0; row < 3; row++) for (let i = 0; i < 14; i++) {
    const x = 30 + i * 52, y = 70 + row * 150;
    const c = cols[(i + row + (kind === "display" ? 2 : 0)) % cols.length];
    bottles += `<rect x="${x}" y="${y}" width="36" height="${row === 1 ? 104 : 90}" rx="10" fill="${c}"/><rect x="${x + 11}" y="${y - 14}" width="14" height="16" rx="3" fill="${c}"/><rect x="${x}" y="${y + 34}" width="36" height="22" fill="#fff" opacity=".85"/>`;
  }
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="800" height="600" viewBox="0 0 800 600"><rect width="800" height="600" fill="#e7e5e4"/>
${[0, 1, 2].map((r) => `<rect x="0" y="${178 + r * 150}" width="800" height="14" fill="#78716c"/>`).join("")}${bottles}
<rect y="520" width="800" height="80" fill="rgba(0,0,0,.6)"/><text x="18" y="548" fill="#fff" font-family="Segoe UI,Arial" font-size="20" font-weight="600">${b?.name ?? ""} · ${kind.toUpperCase()}</text>
<text x="18" y="580" fill="#fff" font-family="Segoe UI,Arial" font-size="17">${time} · ${sm?.full_name ?? ""} · GPS ${v ? `${v.checkin_lat.toFixed(5)}, ${v.checkin_lng.toFixed(5)}` : ""}</text></svg>`;
  return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
}
const blobToDataUrl = (b: Blob) => new Promise<string>((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result as string); r.onerror = rej; r.readAsDataURL(b); });

// ---------------------------------------------------------------- client
export function createDemoClient() {
  return {
    from: (table: string) => new Query(table),
    rpc: async (fn: string, args: Row) => {
      const d = await db();
      if (fn === "pin_branch_if_empty") {
        const b = d.branches.find((x) => x.id === args.p_branch);
        if (b && b.lat == null) { b.lat = args.p_lat; b.lng = args.p_lng; persist(); return { data: true, error: null }; }
        return { data: false, error: null };
      }
      if (fn === "generate_plans") {
        let n = 0;
        for (let day = args.p_from; day <= args.p_to; day = addDays(day, 1)) {
          const wd = new Date(day + "T12:00:00Z").getUTCDay();
          for (const t of d.plan_templates.filter((x) => x.weekday === wd)) {
            if (d.visit_plans.some((p) => p.plan_date === day && p.salesman_id === t.salesman_id && p.branch_id === t.branch_id)) continue;
            d.visit_plans.push({ id: uuid(), plan_date: day, salesman_id: t.salesman_id, branch_id: t.branch_id, seq: t.seq, note: null, created_by: currentUserId(), created_at: new Date().toISOString() });
            n++;
          }
        }
        persist();
        return { data: n, error: null };
      }
      return { data: null, error: { message: `rpc ${fn} not in demo` } };
    },
    auth: {
      getSession: async () => { try { return { data: { session: JSON.parse(localStorage.getItem(SESSION_KEY) || "null") }, error: null }; } catch { return { data: { session: null }, error: null }; } },
      getUser: async () => { const id = currentUserId(); const u = DEMO_USERS.find((x) => x.id === id); return { data: { user: u ? sessionFor(u).user : null }, error: null }; },
      signInWithPassword: async ({ email }: { email: string; password: string }) => {
        const d = await db();
        const prof = d.profiles.find((p) => (DEMO_USERS.find((u) => u.id === p.id)?.email ?? p.email) === email.trim().toLowerCase());
        if (!prof || !prof.active) return { data: { session: null }, error: { message: "Invalid login" } };
        const s = sessionFor({ id: prof.id, email, full_name: prof.full_name, role: prof.role, phone: prof.phone });
        localStorage.setItem(SESSION_KEY, JSON.stringify(s));
        authListeners.forEach((l) => l("SIGNED_IN", s));
        return { data: { session: s }, error: null };
      },
      signOut: async () => { localStorage.removeItem(SESSION_KEY); authListeners.forEach((l) => l("SIGNED_OUT", null)); return { error: null }; },
      onAuthStateChange: (cb: (e: string, s: unknown) => void) => { authListeners.add(cb); return { data: { subscription: { unsubscribe: () => authListeners.delete(cb) } } }; },
    },
    storage: {
      from: () => ({
        upload: async (path: string, blob: Blob) => { await set(`demo-photo:${path}`, await blobToDataUrl(blob)); return { data: { path }, error: null }; },
        createSignedUrls: async (paths: string[]) => {
          const d = await db();
          const data = await Promise.all(paths.map(async (path) => ({ path, signedUrl: ((await get(`demo-photo:${path}`)) as string | undefined) ?? demoPhoto(path, d), error: null })));
          return { data, error: null };
        },
      }),
    },
    channel: () => {
      let fn: ((t: string) => void) | null = null;
      const handlers: { table: string; cb: () => void }[] = [];
      const ch = {
        on: (_t: string, f: { table: string }, cb: () => void) => { handlers.push({ table: f.table, cb }); return ch; },
        subscribe: () => { fn = (t) => handlers.filter((h) => h.table === t).forEach((h) => h.cb()); bus.listeners.add(fn); return ch; },
        _off: () => { if (fn) bus.listeners.delete(fn); },
      };
      return ch;
    },
    removeChannel: (ch: { _off?: () => void }) => { ch._off?.(); },
  };
}
