/**
 * @fileoverview Security aur integrity checks built dist/chrome aur dist/firefox par.
 */
import { readFile, access } from "node:fs/promises";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(__dirname, "..");

const REQUIRED_FILES = [
  "manifest.json",
  "background.js",
  "whatsapp.js",
  "deadline-watcher.js",
  "popup.js",
  "popup.html",
  "popup.css",
  "assets/ca-india.png",
  "assets/whatsapp.png",
  "icons/icon16.png",
  "icons/icon48.png",
  "icons/icon128.png",
];

async function checkTarget(target) {
  const dir = resolve(ROOT, "dist", target);
  for (const file of REQUIRED_FILES) {
    await access(resolve(dir, file));
  }

  const manifest = JSON.parse(await readFile(resolve(dir, "manifest.json"), "utf8"));
  if (manifest.manifest_version !== 3) {
    throw new Error(`${target}: manifest_version must be 3`);
  }

  const hosts = manifest.host_permissions || [];
  if (hosts.includes("<all_urls>") || hosts.includes("*://*/*")) {
    throw new Error(`${target}: broad host_permissions forbidden`);
  }
  if (!hosts.includes("https://web.whatsapp.com/*")) {
    throw new Error(`${target}: missing https://web.whatsapp.com/* in host_permissions`);
  }

  const csp = manifest.content_security_policy?.extension_pages || "";
  if (!csp.includes("connect-src https://www.gst.gov.in https://www.incometax.gov.in https://www.rbi.org.in https://www.sebi.gov.in https://api.kado.so https://api.openai.com https://api.anthropic.com;") || !csp.includes("object-src 'none'")) {
    throw new Error(`${target}: strict CSP (connect-src limited to the two government portals, object-src 'none') required`);
  }

  for (const jsFile of ["background.js", "whatsapp.js", "deadline-watcher.js", "popup.js"]) {
    const code = await readFile(resolve(dir, jsFile), "utf8");
    if (/\beval\s*\(/.test(code) || /\bnew\s+Function\b/.test(code)) {
      throw new Error(`${target}/${jsFile}: dynamic code evaluation detected`);
    }
    if (/\.innerHTML\s*=/.test(code) || /\.outerHTML\s*=/.test(code)) {
      throw new Error(`${target}/${jsFile}: innerHTML/outerHTML assignment detected`);
    }
  }

  console.log(`validate:build OK (${target})`);
}

async function main() {
  await checkTarget("chrome");
  await checkTarget("firefox");
}

main().catch((err) => {
  console.error(err.message || err);
  process.exit(1);
});
