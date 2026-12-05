import "server-only";

import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

/**
 * Server-side environment lookup with a fallback to the repo-root .env.
 *
 * Next.js only loads .env files from apps/web, and its render process resets
 * process.env whenever those files change. Secrets shared by every service
 * (SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, ANTHROPIC_API_KEY) live once in
 * the repo-root .env, so read them from there when they are not already set.
 *
 * Server only: values read here never reach the browser.
 */

let rootEnv: Record<string, string> | null = null;

function findRootEnvFile(): string | null {
  let dir = process.cwd();
  for (let i = 0; i < 5; i++) {
    const candidate = path.join(dir, ".env");
    const isRepoRoot = existsSync(path.join(dir, "apps")) && statSync(path.join(dir, "apps")).isDirectory();
    if (isRepoRoot && existsSync(candidate)) return candidate;
    const parent = path.dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  return null;
}

/** Minimal .env parser: KEY=value lines, optional quotes, # comments. */
function parse(text: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq <= 0) continue;
    const key = line.slice(0, eq).replace(/^export\s+/, "").trim();
    let value = line.slice(eq + 1).trim();
    if (/^(['"]).*\1$/.test(value)) value = value.slice(1, -1);
    out[key] = value;
  }
  return out;
}

function loadRootEnv(): Record<string, string> {
  if (rootEnv) return rootEnv;
  const file = findRootEnvFile();
  rootEnv = file ? parse(readFileSync(file, "utf8")) : {};
  return rootEnv;
}

export function serverEnv(name: string): string | undefined {
  const value = process.env[name];
  if (value) return value;
  return loadRootEnv()[name] || undefined;
}
