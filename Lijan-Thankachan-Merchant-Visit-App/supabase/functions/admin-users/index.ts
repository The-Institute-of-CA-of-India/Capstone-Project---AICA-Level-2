// Supabase Edge Function: lets the sales director create team logins and reset passwords.
// The service-role key never leaves Supabase (it is built into Edge Functions).
// Deploy: supabase functions deploy admin-users
import { createClient } from "jsr:@supabase/supabase-js@2";

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { ...cors, "Content-Type": "application/json" } });

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  try {
    const admin = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!, {
      auth: { persistSession: false, autoRefreshToken: false },
    });

    // Only an active director may manage logins
    const token = (req.headers.get("Authorization") ?? "").replace(/^Bearer\s+/i, "");
    const { data: { user } } = await admin.auth.getUser(token);
    if (!user) return json({ error: "Not signed in" }, 401);
    const { data: me } = await admin.from("profiles").select("role, active").eq("id", user.id).single();
    if (!me || me.role !== "director" || !me.active) return json({ error: "Not allowed" }, 403);

    const body = await req.json();

    if (body.action === "create") {
      const { full_name, email, phone, password } = body;
      const role = body.role === "viewer" ? "viewer" : "salesman";
      if (!full_name || !email || !password || String(password).length < 8)
        return json({ error: "Name, email and an 8+ character password are required" }, 400);
      const { data, error } = await admin.auth.admin.createUser({
        email: String(email).trim().toLowerCase(), password, email_confirm: true, user_metadata: { full_name },
      });
      if (error) return json({ error: error.message }, 400);
      await admin.from("profiles").update({ full_name, phone: phone || null, role }).eq("id", data.user.id);
      return json({ id: data.user.id });
    }

    if (body.action === "reset") {
      if (!body.id || !body.password || String(body.password).length < 8) return json({ error: "8+ character password required" }, 400);
      const { error } = await admin.auth.admin.updateUserById(body.id, { password: body.password });
      if (error) return json({ error: error.message }, 400);
      return json({ ok: true });
    }

    return json({ error: "Unknown action" }, 400);
  } catch (e) {
    return json({ error: (e as Error).message }, 500);
  }
});
