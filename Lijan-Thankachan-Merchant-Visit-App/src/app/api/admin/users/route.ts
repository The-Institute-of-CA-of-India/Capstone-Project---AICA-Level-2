import { NextResponse } from "next/server";
import { createClient } from "@supabase/supabase-js";

export const dynamic = "force-dynamic";

function admin() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL, key = process.env.SUPABASE_SERVICE_ROLE_KEY;
  if (!url || !key) throw new Error("Server is missing SUPABASE_SERVICE_ROLE_KEY");
  return createClient(url, key, { auth: { persistSession: false, autoRefreshToken: false } });
}

/** Only an active director may manage logins. */
async function requireDirector(req: Request) {
  const token = req.headers.get("authorization")?.replace(/^Bearer\s+/i, "");
  if (!token) return null;
  const sb = admin();
  const { data: { user } } = await sb.auth.getUser(token);
  if (!user) return null;
  const { data: p } = await sb.from("profiles").select("role, active").eq("id", user.id).single();
  return p?.role === "director" && p.active ? sb : null;
}

export async function POST(req: Request) {
  try {
    const sb = await requireDirector(req);
    if (!sb) return NextResponse.json({ error: "Not allowed" }, { status: 403 });
    const { full_name, email, phone, password, role: wanted } = await req.json();
    const role = wanted === "viewer" ? "viewer" : "salesman";
    if (!full_name || !email || !password || String(password).length < 8)
      return NextResponse.json({ error: "Name, email and an 8+ character password are required" }, { status: 400 });
    const { data, error } = await sb.auth.admin.createUser({
      email: String(email).trim().toLowerCase(), password, email_confirm: true,
      user_metadata: { full_name },
    });
    if (error) return NextResponse.json({ error: error.message }, { status: 400 });
    await sb.from("profiles").update({ full_name, phone: phone || null, role }).eq("id", data.user.id);
    return NextResponse.json({ id: data.user.id });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}

export async function PATCH(req: Request) {
  try {
    const sb = await requireDirector(req);
    if (!sb) return NextResponse.json({ error: "Not allowed" }, { status: 403 });
    const { id, password } = await req.json();
    if (!id || !password || String(password).length < 8) return NextResponse.json({ error: "8+ character password required" }, { status: 400 });
    const { error } = await sb.auth.admin.updateUserById(id, { password });
    if (error) return NextResponse.json({ error: error.message }, { status: 400 });
    return NextResponse.json({ ok: true });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}
