/**
 * One-time import of clients, statuses and balances. Never reads passwords.
 *
 *   npm run import              check only: writes the report, changes nothing
 *   npm run import -- --apply   create the records
 *   ... --apply --resume        finish an import that stopped part way
 */
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { addMonths, startOfMonth, todayInIndia } from "../src/lib/dates";
import { fetchAll } from "../src/lib/fetch-all";
import { firmKey, openingEntries, planImport } from "../src/lib/import/plan";
import { isSecretHeading } from "../src/lib/import/sheet";
import { syncFilings } from "../src/lib/sync-filings";
import { check, database, FOLDER, readFolder } from "./lib/sheets";

const apply = process.argv.includes("--apply");
const resume = process.argv.includes("--resume");
const { sheets, mapping, problems } = readFolder();
const today = todayInIndia();
const plan = planImport(sheets, mapping, today);

const report: string[] = [`Import report, ${today} (${apply ? "APPLIED" : "check only, nothing changed"})`, ""];
const count = (label: string, n: number) => report.push(`${label}: ${n}`);

report.push("Rows read per tab:");
for (const [tab, rows] of Object.entries(plan.rowsRead)) report.push(`  ${tab}: ${rows}`);
report.push("", "Columns with logins (skipped here, use import:vault):");
for (const sheet of sheets) {
  const secret = sheet.headings.filter(isSecretHeading);
  if (secret.length) report.push(`  ${sheet.tab}: ${secret.join(", ")}`);
}
report.push("");
count("Clients found", plan.clients.length);
count("Clients without a mobile number", plan.clients.filter((c) => !c.mobile).length);
count("Statuses that say done", plan.filed.length);
count("Balances found", plan.payments.length);
report.push("Compliances to switch on:");
for (const code of [...new Set(plan.applies.map((a) => a.code))]) {
  report.push(`  ${code}: ${plan.applies.filter((a) => a.code === code).length} client(s)`);
}

const skipped = [...problems, ...plan.notes.map((n) => `${n.tab}${n.line ? ` row ${n.line}` : ""}: ${n.problem}`)];

if (apply) {
  const db = database();
  // Stop before creating anything if the database is missing a compliance we need.
  const compliances = check(await db.from("compliance_types").select("id, code, frequency")).data ?? [];
  const complianceId = new Map<string, string>(compliances.map((c) => [c.code, c.id]));
  const missing = [...new Set(plan.applies.map((a) => a.code))].filter((code) => !complianceId.has(code));
  if (missing.length) {
    throw new Error(`The database has no ${missing.join(", ")}. Run the newest file in supabase/migrations first.`);
  }
  const existing = await fetchAll<{ id: string; firm_name: string }>((from, to) =>
    db.from("clients").select("id, firm_name").order("id").range(from, to),
  );
  const ids = new Map(existing.map((c) => [firmKey(c.firm_name, mapping), c.id]));
  const touched = new Set<string>();
  const created = { clients: 0, types: 0, filed: 0, bills: 0 };

  const types = check(await db.from("client_types").select("id, name")).data ?? [];
  const typeIds = new Map<string, string>(types.map((t) => [t.name.trim().toLowerCase(), t.id]));
  const typeId = async (name: string | null) => {
    if (!name) return null;
    const known = typeIds.get(name.trim().toLowerCase());
    if (known) return known;
    const { data } = check(await db.from("client_types").insert({ name: name.trim() }).select("id").single());
    typeIds.set(name.trim().toLowerCase(), data!.id);
    created.types++;
    return data!.id as string;
  };

  for (const { key, type, roc: _roc, ...client } of plan.clients) {
    if (ids.has(key)) {
      if (resume) touched.add(key);
      else skipped.push(`"${client.firm_name}" is already in the app; left unchanged`);
      continue;
    }
    const { data } = check(
      await db.from("clients").insert({ ...client, type_id: await typeId(type) }).select("id").single(),
    );
    ids.set(key, data!.id);
    touched.add(key);
    created.clients++;
  }

  const rocByKey = new Map(plan.clients.map((c) => [c.key, c.roc]));
  const rules = plan.applies
    .filter((a) => touched.has(a.key) && complianceId.has(a.code))
    .map((a) => {
      const roc = a.code === "ROC" ? rocByKey.get(a.key) : null;
      if (a.code === "ROC" && !roc) {
        const name = plan.clients.find((c) => c.key === a.key)!.firm_name;
        skipped.push(`"${name}": no ROC date; set it on the client's Compliances tab`);
      }
      return {
        client_id: ids.get(a.key)!,
        compliance_id: complianceId.get(a.code)!,
        applies: true,
        due_day: roc?.due_day ?? null,
        due_month: roc?.due_month ?? null,
      };
    });
  if (rules.length) {
    check(await db.from("client_compliances").upsert(rules, { onConflict: "client_id,compliance_id", ignoreDuplicates: true }));
  }

  await syncFilings();

  // "DONE" means the filing that falls due this month (ROC: the next one).
  const month = startOfMonth(today);
  for (const { key, code, upto } of plan.filed) {
    if (!touched.has(key)) continue;
    if (upto) {
      // A period ends on or before `upto` if it starts this much earlier.
      const quarterly = compliances.find((c) => c.code === code)?.frequency === "quarterly";
      const { data } = check(
        await db
          .from("filings")
          .update({ status: "filed" })
          .eq("client_id", ids.get(key)!)
          .eq("compliance_id", complianceId.get(code)!)
          .eq("status", "pending")
          .lte("period_start", quarterly ? addMonths(upto, -2) : upto)
          .select("id"),
      );
      created.filed += data?.length ?? 0;
      continue;
    }
    const { data } = check(
      await db
        .from("filings")
        .select("id, due_date, status")
        .eq("client_id", ids.get(key)!)
        .eq("compliance_id", complianceId.get(code)!)
        .gte("due_date", month)
        .order("due_date")
        .limit(1),
    );
    const filing = data?.[0];
    if (!filing || (code !== "ROC" && startOfMonth(filing.due_date) !== month)) {
      const name = plan.clients.find((c) => c.key === key)!.firm_name;
      skipped.push(`"${name}": ${code} says done but nothing is due this month; not marked`);
    } else if (filing.status === "pending") {
      check(await db.from("filings").update({ status: "filed" }).eq("id", filing.id));
      created.filed++;
    }
  }

  for (const payment of plan.payments) {
    if (!touched.has(payment.key)) continue;
    const client_id = ids.get(payment.key)!;
    if (payment.monthly_fee) {
      check(
        await db
          .from("client_billing")
          .upsert({ client_id, monthly_fee: payment.monthly_fee }, { onConflict: "client_id", ignoreDuplicates: true }),
      );
    }
    const have = check(await db.from("bills").select("id").eq("client_id", client_id).limit(1));
    const entries = openingEntries(payment, today);
    if (!have.data?.length && entries.length) {
      check(await db.from("bills").insert(entries.map((e) => ({ ...e, client_id }))));
      created.bills += entries.length;
    }
  }

  report.push(
    "",
    "Created:",
    `  clients: ${created.clients}`,
    `  client types: ${created.types}`,
    `  filings marked filed: ${created.filed}`,
    `  ledger entries: ${created.bills}`,
  );
  if (created.types) skipped.push("New client types were added. Compliances were set per client from the tabs.");
}

report.push("", `Skipped or to check (${skipped.length}):`, ...skipped.map((s) => `  - ${s}`));

const file = join(FOLDER, "import-report.txt");
writeFileSync(file, report.join("\n") + "\n", "utf8");
console.log(report.slice(0, report.findIndex((l) => l.startsWith("Skipped or to check")) + 1).join("\n"));
console.log(`\nFull report: ${file}`);
if (!apply) console.log("Nothing was changed. When the report looks right: npm run import -- --apply");
