// Live demo with made-up data only. Run: npx tsx tests/e2e/demo.mts
// Starts the stand-in database, the app on http://localhost:3100 and fills it.
// Sign in as owner@example.test or staff@example.test, password invented-test-pass.
import { execSync, spawn } from "node:child_process";
import { randomBytes, randomUUID } from "node:crypto";
import { addDays, startOfMonth, todayInIndia } from "../../src/lib/dates";
import { parseKey, seal } from "../../src/lib/vault/crypto";

const VAULT_KEY = randomBytes(32).toString("base64");
const env = {
  ...process.env,
  NEXT_PUBLIC_SUPABASE_URL: "http://127.0.0.1:54399",
  NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: "local-test-publishable",
  SUPABASE_SECRET_KEY: "local-test-secret",
  CRON_SECRET: "local-test-cron-secret-0123456789abcdef",
  VAULT_KEY,
  RESEND_API_KEY: "",
};

await import("./standin.mts");
execSync("npm run build", { env, stdio: "ignore" });
spawn("npm run start", { env, shell: true, stdio: "inherit" });

for (let i = 0; i < 100; i++) {
  if (await fetch("http://localhost:3100/login").then((r) => r.ok, () => false)) break;
  await new Promise((r) => setTimeout(r, 500));
}

async function api(path: string, body?: unknown) {
  const response = await fetch(`http://127.0.0.1:54399/rest/v1/${path}`, {
    method: body ? "POST" : "GET",
    headers: { Authorization: "Bearer local-test-secret", Prefer: "return=representation" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(`${path}: ${await response.text()}`);
  return response.json();
}

const today = todayInIndia();
const code = new Map<string, string>(
  (await api("compliance_types?select=id,code")).map((c: { id: string; code: string }) => [c.code, c.id]),
);

const [type] = await api("client_types", { name: "Business" });

const demo = [
  { firm_name: "Demo Traders", proprietor_name: "Amit Demo", codes: ["GSTR1", "GSTR3B", "ACCOUNTING"], fee: 1500 },
  { firm_name: "Sample Textiles", proprietor_name: "Neha Sample", codes: ["GSTR1", "PF", "ESI"], fee: 2500 },
  { firm_name: "Example Foods", proprietor_name: "Ravi Example", codes: ["TDS_PAYMENT", "GSTR3B"], fee: 2000 },
  { firm_name: "Test Handicrafts Pvt Ltd", proprietor_name: "Sunita Test", codes: ["ROC", "PF"], fee: 3000 },
];

for (const [i, { codes, fee, ...client }] of demo.entries()) {
  const [{ id }] = await api("clients", { ...client, type_id: type.id, mobile: `91900000000${i}` });
  await api(
    "client_compliances",
    codes.map((c) => {
      // One ROC date two days ahead, to show the yellow colour.
      const date = c === "ROC" ? addDays(today, 2) : null;
      return {
        client_id: id,
        compliance_id: code.get(c),
        applies: true,
        due_day: date ? Number(date.slice(8)) : null,
        due_month: date ? Number(date.slice(5, 7)) : null,
      };
    }),
  );
  await api("client_billing", { client_id: id, monthly_fee: fee });
  await api("bills", { client_id: id, kind: "opening", bill_date: startOfMonth(today), amount: fee });
  if (i === 0) {
    const entry = randomUUID();
    await api("vault_entries", {
      id: entry,
      client_id: id,
      label: "GST portal",
      ...seal({ username: "demo-user", password: "demo-portal-pass" }, { id: entry, client_id: id }, parseKey(VAULT_KEY)),
    });
  }
}

await fetch("http://localhost:3100/api/cron/daily", {
  method: "POST",
  headers: { Authorization: `Bearer ${env.CRON_SECRET}` },
});
console.log("DEMO READY");
