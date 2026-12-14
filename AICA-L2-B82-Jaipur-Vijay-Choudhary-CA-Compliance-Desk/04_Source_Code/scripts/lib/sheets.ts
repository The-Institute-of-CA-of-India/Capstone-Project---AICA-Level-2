/** Reads the exported CSV files in /import. Shared by both import scripts. */
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { createClient } from "@supabase/supabase-js";
import { parseCsv } from "../../src/lib/import/csv";
import { type Mapping, readSheet, type Sheet, TABS, tabOfFile } from "../../src/lib/import/sheet";

export const FOLDER = "import";

export function readFolder() {
  if (!existsSync(FOLDER)) {
    throw new Error(`Create a folder called "${FOLDER}" and put the exported CSV files in it.`);
  }
  const mappingFile = join(FOLDER, "mapping.json");
  const mapping: Mapping = existsSync(mappingFile)
    ? JSON.parse(readFileSync(mappingFile, "utf8").replace(/^﻿/, ""))
    : {};

  const sheets: Sheet[] = [];
  const problems: string[] = [];
  const files = readdirSync(FOLDER).filter((f) => f.toLowerCase().endsWith(".csv"));
  for (const file of files) {
    const tab = tabOfFile(file);
    if (!tab) {
      problems.push(`${file}: not one of the known tabs; ignored`);
      continue;
    }
    if (mapping.ignoreTabs?.includes(tab)) continue;
    if (sheets.some((s) => s.tab === tab))throw new Error(`Two CSV files look like the "${tab}" tab. Keep one.`);
    const sheet = readSheet(tab, parseCsv(readFileSync(join(FOLDER, file), "utf8")), mapping);
    if (!sheet) {
      problems.push(`${file}: no heading row with a firm name found; ignored (see mapping.json in the README)`);
      continue;
    }
    sheets.push(sheet);
  }
  if (!sheets.length) throw new Error(["No usable CSV files.", ...problems].join("\n"));
  for (const tab of TABS) {
    if (!mapping.ignoreTabs?.includes(tab) && !sheets.some((s) => s.tab === tab)) problems.push(`No file for the "${tab}" tab`);
  }
  return { sheets, mapping, problems };
}

export function database() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.SUPABASE_SECRET_KEY;
  if (!url || !key) throw new Error("Set NEXT_PUBLIC_SUPABASE_URL and SUPABASE_SECRET_KEY in .env.local");
  return createClient(url, key, { auth: { persistSession: false, autoRefreshToken: false } });
}

export function check<T extends { error: { message: string } | null }>(result: T): T {
  if (result.error) throw new Error(result.error.message);
  return result;
}
