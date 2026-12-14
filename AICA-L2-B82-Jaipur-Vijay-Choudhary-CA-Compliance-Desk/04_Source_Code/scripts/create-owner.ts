/**
 * Creates (or promotes) the first owner. You choose the password afterwards
 * from the emailed link, so no password is ever typed into a terminal.
 *
 *   npm run create-owner -- you@example.com "Your Name"
 *
 * Add --link to print the link here instead of emailing it (no SMTP needed).
 */
import { createClient } from "@supabase/supabase-js";

// npm swallows a bare --link without "--", so the word "link" is accepted too.
const args = process.argv.slice(2);
const wantsLink = args.includes("--link") || args.includes("link");
const [email, fullName] = args.filter((a) => a !== "--link" && a !== "link");
const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.SUPABASE_SECRET_KEY;

if (!email || !fullName) throw new Error('Usage: npm run create-owner -- you@example.com "Your Name"');
if (!url || !key) throw new Error("Set NEXT_PUBLIC_SUPABASE_URL and SUPABASE_SECRET_KEY in .env.local");

const admin = createClient(url, key, { auth: { persistSession: false } });

const { data: existing, error: findError } = await admin
  .from("profiles")
  .select("id")
  .eq("email", email.toLowerCase())
  .maybeSingle();
if (findError) throw new Error(findError.message);

let id: string | undefined = existing?.id;
let link = "";
if (wantsLink) {
  // No email is sent. An existing account gets a password reset link instead.
  const type = existing ? "recovery" : "invite";
  const { data, error } = await admin.auth.admin.generateLink({ type, email });
  if (error) throw new Error(error.message);
  id = data.user.id;
  const app = process.env.APP_URL || "http://localhost:3100";
  link = `${app}/auth/confirm?token_hash=${data.properties.hashed_token}&type=${type}`;
} else if (!id) {
  const { data, error } = await admin.auth.admin.inviteUserByEmail(email);
  if (error) throw new Error(error.message);
  id = data.user.id;
}

const { error } = await admin
  .from("profiles")
  .update({ full_name: fullName, role: "owner", active: true })
  .eq("id", id);
if (error) throw new Error(error.message);

if (link) console.log(`Owner is ready. Open this link once, and keep it private:\n${link}`);
else console.log(existing ? "Existing account is now an active owner." : "Owner invited. Check your email.");
