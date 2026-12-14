/**
 * Separate, deliberate step: moves portal logins from the CSVs into the
 * encrypted vault. Run after `npm run import -- --apply`.
 *
 *   npm run import:vault              shows what would be stored (no values)
 *   npm run import:vault -- --apply   encrypts and stores
 *
 * Never print a username or password from this file.
 */
import { randomUUID } from "node:crypto";
import { fetchAll } from "../src/lib/fetch-all";
import { firmKey } from "../src/lib/import/plan";
import { readCredentials } from "../src/lib/import/secrets";
import { parseKey, seal } from "../src/lib/vault/crypto";
import { check, database, FOLDER, readFolder } from "./lib/sheets";

const apply = process.argv.includes("--apply");
const { sheets, mapping } = readFolder();

const found = sheets.flatMap((sheet) => readCredentials(sheet, mapping).map((c) => ({ ...c, tab: sheet.tab })));
const seen = new Set<string>();
const logins = found.filter((c) => {
  const id = JSON.stringify([firmKey(c.firm, mapping), c.label.toLowerCase(), c.secret]);
  return seen.has(id) ? false : (seen.add(id), true);
});

const byLabel = new Map<string, number>();
for (const l of logins) byLabel.set(`${l.tab} / ${l.label}`, (byLabel.get(`${l.tab} / ${l.label}`) ?? 0) + 1);
console.log(`Logins found: ${logins.length}`);
for (const [label, n] of byLabel) console.log(`  ${label}: ${n}`);

if (!apply) {
  console.log("\nNothing was changed. To encrypt and store them: npm run import:vault -- --apply");
} else {
  const key = parseKey(process.env.VAULT_KEY);
  const db = database();
  const clients = await fetchAll<{ id: string; firm_name: string }>((from, to) =>
    db.from("clients").select("id, firm_name").order("id").range(from, to),
  );
  const ids = new Map(clients.map((c) => [firmKey(c.firm_name, mapping), c.id]));
  const stored = await fetchAll<{ client_id: string; label: string }>((from, to) =>
    db.from("vault_entries").select("client_id, label").order("id").range(from, to),
  );
  // Entries already in the app before this run are left alone.
  const already = new Set(stored.map((s) => `${s.client_id}|${s.label.toLowerCase()}`));

  let saved = 0;
  for (const login of logins) {
    const where = `${login.tab} row ${login.line} (${login.firm}, ${login.label})`;
    const client_id = ids.get(firmKey(login.firm, mapping));
    if (!client_id) {
      console.log(`  skipped, client not in the app: ${where}`);
    } else if (already.has(`${client_id}|${login.label.toLowerCase()}`)) {
      console.log(`  skipped, a login with this name is already stored: ${where}`);
    } else {
      const id = randomUUID();
      check(
        await db
          .from("vault_entries")
          .insert({ id, client_id, label: login.label, ...seal(login.secret, { id, client_id }, key) }),
      );
      saved++;
    }
  }
  console.log(`\nStored, encrypted: ${saved}`);
  console.log(`
NOW DELETE THE CSV FILES. They still hold every password in plain text:
  - everything in the "${FOLDER}" folder
  - the copies in your Downloads folder, and then empty the Recycle Bin
The passwords are also still in the Google Sheet. Remove those columns after the
side-by-side month, and consider changing the portal passwords.`);
}
