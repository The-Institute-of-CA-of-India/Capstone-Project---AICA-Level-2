// Supabase Edge Function: emails the sales director when a product is out of stock.
// Optional — the dashboard already shows alerts live. Enable this to get an email too.
//
// Deploy:   supabase functions deploy oos-alert --no-verify-jwt
// Secrets:  supabase secrets set RESEND_API_KEY=re_xxx ALERT_EMAIL_TO=director@company.com ALERT_EMAIL_FROM="Merch App <alerts@yourdomain.com>"
// Trigger:  Supabase → Database → Webhooks → New: table "alerts", event INSERT,
//           type "Supabase Edge Function" → oos-alert
import { createClient } from "jsr:@supabase/supabase-js@2";

Deno.serve(async (req) => {
  const payload = await req.json();
  const alert = payload.record;
  if (!alert) return new Response("no record", { status: 400 });

  const supabase = createClient(
    Deno.env.get("SUPABASE_URL")!,
    Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!,
  );

  const { data } = await supabase
    .from("alerts")
    .select(
      "created_at, products(name,size_ml), branches(name, chains(name)), visits(profiles(full_name))",
    )
    .eq("id", alert.id)
    .single();

  // deno-lint-ignore no-explicit-any
  const d = data as any;
  const subject = `OUT OF STOCK: ${d?.products?.name} at ${d?.branches?.chains?.name} – ${d?.branches?.name}`;
  const html = `
    <h2 style="color:#dc2626">Out of stock alert</h2>
    <p><b>Product:</b> ${d?.products?.name}</p>
    <p><b>Branch:</b> ${d?.branches?.chains?.name} – ${d?.branches?.name}</p>
    <p><b>Reported by:</b> ${d?.visits?.profiles?.full_name ?? "-"}</p>
    <p><b>Time:</b> ${new Date(d?.created_at).toLocaleString("en-GB", { timeZone: "Asia/Kuwait" })}</p>`;

  const res = await fetch("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${Deno.env.get("RESEND_API_KEY")}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      from: Deno.env.get("ALERT_EMAIL_FROM"),
      to: Deno.env.get("ALERT_EMAIL_TO")!.split(","),
      subject,
      html,
    }),
  });

  return new Response(await res.text(), { status: res.status });
});
