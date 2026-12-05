/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Dev machine ke `.env` (ya process env) se AI defaults. Key kabhi renderer, log ya disk par nahi
 * jati: ye sirf main process ki memory me rehti hai aur sirf apne hi base URL par bheji jati hai.
 */
import { readFileSync, statSync } from "node:fs";

export interface EnvDefaults {
  baseUrl: string;
  apiKey: string;
}

const MAX_ENV_BYTES = 64 * 1024;
const BASE_KEY = "AI_BaseURL";
const API_KEY = "AI_APIKey";

/** KEY=value lines; quotes hat jate hain, baaki sab ignore. Interpolation jaan-boojhkar nahi. */
export function parseEnvText(text: string): Record<string, string> {
  const values: Record<string, string> = {};
  for (const line of text.split(/\r?\n/)) {
    const trimmed = line.trim();
    const split = trimmed.indexOf("=");
    if (trimmed.startsWith("#") || split <= 0) continue;
    const key = trimmed.slice(0, split).trim();
    let value = trimmed.slice(split + 1).trim();
    const quote = value[0];
    if (value.length >= 2 && (quote === '"' || quote === "'") && value.endsWith(quote)) value = value.slice(1, -1);
    values[key] = value;
  }
  return values;
}

/** Process env file se upar hai. Dono values aur ek valid http(s) URL ho tabhi defaults milte hain. */
export function loadEnvDefaults(
  env: Record<string, string | undefined>,
  filePath?: string | undefined,
): EnvDefaults | undefined {
  const file = filePath === undefined ? {} : readEnvFile(filePath);
  // Base aur key ek hi source se: ek jagah ki key doosri jagah ke URL par nahi jani chahiye.
  for (const source of [env, file]) {
    const baseUrl = source[BASE_KEY]?.trim() ?? "";
    const apiKey = source[API_KEY]?.trim() ?? "";
    if (apiKey === "" || !/^https?:\/\//i.test(baseUrl) || !URL.canParse(baseUrl)) continue;
    return { baseUrl: new URL(baseUrl).toString(), apiKey };
  }
  return undefined;
}

/** `.env` optional hai: na ho, bada ho ya padha na ja sake to defaults bas nahi milte. */
function readEnvFile(path: string): Record<string, string> {
  try {
    if (statSync(path).size > MAX_ENV_BYTES) return {};
    return parseEnvText(readFileSync(path, "utf8"));
  } catch {
    return {};
  }
}

/** Do base URL ek hi endpoint hain? Trailing slash ka farak ignore hota hai. */
export function sameBaseUrl(left: string, right: string): boolean {
  const normal = (value: string): string => value.trim().replace(/\/+$/, "");
  if (!URL.canParse(left) || !URL.canParse(right)) return false;
  return normal(new URL(left).toString()) === normal(new URL(right).toString());
}
