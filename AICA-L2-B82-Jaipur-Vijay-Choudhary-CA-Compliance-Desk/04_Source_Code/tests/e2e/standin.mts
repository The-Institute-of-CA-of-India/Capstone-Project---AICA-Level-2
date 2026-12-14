// Local Supabase stand-in for the browser tests: real migrations and row-level security in PGlite,
// with just enough of the REST syntax the app uses. Invented data only.
import { createServer } from "node:http";
import { createDatabase } from "../db/harness";

const db = await createDatabase();
const OWNER = "00000000-0000-4000-8000-000000000001";
const STAFF = "00000000-0000-4000-8000-000000000002";
await db.exec(`
  insert into auth.users (id, email) values ('${OWNER}','owner@example.test'), ('${STAFF}','staff@example.test');
  update public.profiles set role='owner', active=true, full_name='Test Owner' where id='${OWNER}';
  update public.profiles set active=true, full_name='Test Staff' where id='${STAFF}';
`);

const b64 = (o: unknown) => Buffer.from(JSON.stringify(o)).toString("base64url");
const token = (sub: string, email?: string) => `${b64({ alg: "HS256", typ: "JWT" })}.${b64({ sub, email, role: "authenticated", exp: Math.floor(Date.now() / 1000) + 3600 })}.c2ln`;
const user = (id: string, email: string) => ({ id, email, aud: "authenticated", role: "authenticated", app_metadata: {}, user_metadata: {}, created_at: "2026-01-01T00:00:00Z" });
const subOf = (auth = "") => { try { return JSON.parse(Buffer.from(auth.split(".")[1], "base64url").toString()).sub as string; } catch { return null; } };

const FK: Record<string, string> = { clients: "client_id", compliance_types: "compliance_id" };
const ident = (s: string) => { if (!/^[a-z_]+$/.test(s)) throw new Error("bad identifier " + s); return `"${s}"`; };
const lit = (s: string) => `'${s.replace(/'/g, "''")}'`;

function condition(column: string, expr: string) {
  const neg = expr.startsWith("not.");
  const [op, ...rest] = (neg ? expr.slice(4) : expr).split(".");
  const value = rest.join(".");
  const sql = op === "in"
    ? `${column} in (${value.slice(1, -1).split(",").map((v) => lit(v.replace(/^"|"$/g, ""))).join(",")})`
    : `${column} ${({ eq: "=", neq: "<>", lt: "<", lte: "<=", gte: ">=", gt: ">" } as any)[op]} ${lit(value)}`;
  return neg ? `not (${sql})` : sql;
}

const splitTop = (s: string) => s.split(/,(?![^()]*\))/).map((x) => x.trim()).filter(Boolean);

async function rest(method: string, table: string, params: URLSearchParams, headers: any, body: string) {
  const t = `public.${ident(table)}`;
  const prefer = String(headers.prefer ?? "");
  const where: string[] = [];
  const embedWhere: Record<string, string[]> = {};
  for (const [k, v] of params) {
    if (["select", "order", "limit", "offset", "on_conflict", "columns"].includes(k)) continue;
    if (k.includes(".")) { const [rel, col] = k.split("."); (embedWhere[rel] ??= []).push(condition(`e.${ident(col)}`, v)); }
    else where.push(condition(`t.${ident(k)}`, v));
  }
  const columns: string[] = [];
  for (const part of splitTop(params.get("select") ?? "*")) {
    const m = part.match(/^(\w+)(!inner)?\((.*)\)$/);
    if (!m) { columns.push(part === "*" ? "t.*" : `t.${ident(part)}`); continue; }
    const [, rel, inner, cols] = m;
    const join = [`e.id = t.${ident(FK[rel])}`, ...(embedWhere[rel] ?? [])].join(" and ");
    columns.push(`(select row_to_json(x) from (select ${splitTop(cols).map((c) => "e." + ident(c)).join(",")} from public.${ident(rel)} e where ${join}) x) as ${ident(rel)}`);
    if (inner) where.push(`exists (select 1 from public.${ident(rel)} e where ${join})`);
  }
  const filter = where.length ? ` where ${where.join(" and ")}` : "";
  const returning = prefer.includes("return=representation");

  if (method === "GET" || method === "HEAD") {
    const order = (params.get("order") ?? "").split(",").filter(Boolean).map((o) => { const [c, d] = o.split("."); return `t.${ident(c)} ${d === "desc" ? "desc" : "asc"}`; });
    const limit = Math.min(Number(params.get("limit") ?? 1000), 1000);
    const total = (await db.query<{ n: number }>(`select count(*)::int as n from ${t} t${filter}`)).rows[0].n;
    const rows = (await db.query<{ j: unknown }>(`select row_to_json(r) as j from (select ${columns.join(",")} from ${t} t${filter}${order.length ? " order by " + order.join(",") : ""} limit ${limit} offset ${Number(params.get("offset") ?? 0)}) r`)).rows.map((r) => r.j);
    return { rows, total };
  }

  const input = body ? JSON.parse(body) : null;
  let statement: string;
  let args: unknown[] = [];
  if (method === "POST") {
    const list = Array.isArray(input) ? input : [input];
    const keys = [...new Set(list.flatMap((r: object) => Object.keys(r)))];
    const cols = keys.map(ident).join(",");
    let conflict = "";
    if (prefer.includes("resolution=")) {
      const pk = params.get("on_conflict")?.split(",") ?? (await db.query<{ a: string }>(`select a.attname as a from pg_index i join pg_attribute a on a.attrelid=i.indrelid and a.attnum=any(i.indkey) where i.indrelid='${t}'::regclass and i.indisprimary`)).rows.map((r) => r.a);
      const rest = keys.filter((k) => !pk.includes(k));
      conflict = ` on conflict (${pk.map(ident).join(",")}) ` + (prefer.includes("ignore-duplicates") || !rest.length ? "do nothing" : `do update set ${rest.map((k) => `${ident(k)}=excluded.${ident(k)}`).join(",")}`);
    }
    statement = `insert into ${t} as t (${cols}) select ${cols} from json_populate_recordset(null::${t}, $1::json)${conflict}`;
    args = [JSON.stringify(list)];
  } else if (method === "PATCH") {
    const cols = Object.keys(input).map(ident).join(",");
    statement = `update ${t} t set (${cols}) = (select ${cols} from json_populate_record(null::${t}, $1::json))${filter}`;
    args = [JSON.stringify(input)];
  } else statement = `delete from ${t} t${filter}`;

  if (!returning) { await db.query(statement, args); return { rows: [], total: 0 }; }
  const rows = (await db.query<{ j: unknown }>(`with w as (${statement} returning t.*) select row_to_json(w) as j from w`, args)).rows.map((r) => r.j);
  return { rows, total: rows.length };
}

let queue: Promise<unknown> = Promise.resolve();

createServer((req, res) => {
  let body = "";
  req.on("data", (c) => (body += c));
  req.on("end", () => {
    queue = queue.then(async () => {
      const url = new URL(req.url!, "http://x");
      const send = (status: number, data: unknown, extra: object = {}) => { res.writeHead(status, { "content-type": "application/json", ...extra }); res.end(req.method === "HEAD" || status === 204 ? undefined : JSON.stringify(data)); };
      try {
        if (url.pathname === "/auth/v1/token") {
          const creds = JSON.parse(body); const found = creds.password === "invented-test-pass" && (await db.query<any>("select id, email from auth.users where email=$1", [creds.email])).rows[0];
          if (!found) return send(400, { code: "invalid_credentials", error_code: "invalid_credentials", msg: "Invalid" });
          return send(200, { access_token: token(found.id, found.email), token_type: "bearer", expires_in: 3600, expires_at: Math.floor(Date.now() / 1000) + 3600, refresh_token: "r", user: user(found.id, found.email) });
        }
        if (url.pathname === "/auth/v1/user") { const s = subOf(req.headers.authorization); return s ? send(200, user(s, "x@example.test")) : send(401, {}); }
        if (url.pathname === "/auth/v1/logout") return send(204, null);
        const table = url.pathname.replace("/rest/v1/", "");
        const service = req.headers.authorization === "Bearer local-test-secret" || req.headers.apikey === "local-test-secret";
        await db.query("select set_config('request.jwt.claim.sub', $1, false)", [service ? "" : (subOf(req.headers.authorization) ?? "")]);
        await db.exec(`set role ${service ? "service_role" : subOf(req.headers.authorization) ? "authenticated" : "anon"}`);
        try {
          if (table.startsWith("rpc/")) {
            const fn = ident(table.slice(4));
            const args = body ? JSON.parse(body) : {};
            const call = `public.${fn}(${Object.keys(args).map((k, i) => `${ident(k)} => $${i + 1}`).join(",")})`;
            const meta = (await db.query<any>("select proretset, prorettype::regtype::text as t from pg_proc where proname = $1", [table.slice(4)])).rows[0];
            if (meta.proretset) return send(200, (await db.query<any>(`select row_to_json(r) as j from ${call} r`, Object.values(args))).rows.map((r) => r.j));
            const value = (await db.query<any>(`select ${call} as v`, Object.values(args))).rows[0].v;
            return meta.t === "void" ? send(204, null) : send(200, value);
          }
          const { rows, total } = await rest(req.method!, table, url.searchParams, req.headers, body);
          if (String(req.headers.accept).includes("vnd.pgrst.object")) return rows.length === 1 ? send(200, rows[0]) : send(406, { code: "PGRST116", message: "not one row", details: `Results contain ${rows.length} rows` });
          return send(req.method === "POST" ? 201 : 200, rows, { "content-range": `${rows.length ? `0-${rows.length - 1}` : "*"}/${total}` });
        } finally { await db.exec("reset role"); }
      } catch (e: any) {
        console.log("ERR", req.method, req.url, e.message);
        send(400, { code: e.code, message: e.message });
      }
    });
  });
}).listen(54399, "127.0.0.1", () => console.log("stand-in ready"));
