/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Electron build: main/preload CJS me bundle hote hain (electron external), renderer IIFE me.
 * `npm run desktop:build` dist/ banata hai; koi source file dist me copy nahi hoti.
 */
import { build } from "esbuild";
import { copyFile, cp, mkdir, readFile, rm } from "node:fs/promises";
import { writeIcon } from "./icon.mjs";

const outdir = "apps/desktop/dist";
const harnessDir = "apps/desktop/harness";
// Purane artifacts (jaise main.js) chhodna dangerous hai — Electron galat file load kar sakta hai.
await rm(outdir, { recursive: true, force: true });
await mkdir(outdir, { recursive: true });

const banner = { js: "/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. See LICENSE. */" };
const shared = { bundle: true, sourcemap: false, logLevel: "info", target: "node22", banner };

await build({
  ...shared,
  entryPoints: ["apps/desktop/src/main.ts"],
  // .cjs zaroori hai: package "type": "module" hai, warna Electron bundle ko ESM samajh kar fail karta hai.
  outfile: `${outdir}/main.cjs`,
  platform: "node",
  format: "cjs",
  external: ["electron"],
});

// Guard: production bundle me journey seed/assertions nahi hone chahiye. Harness alag bundle hai.
const production = await readFile(`${outdir}/main.cjs`, "utf8");
if (production.includes("Journey Co") || production.includes("seedJourney")) {
  throw new Error("production bundle contains journey harness code");
}

await build({
  ...shared,
  entryPoints: ["apps/desktop/src/preload.ts"],
  outfile: `${outdir}/preload.cjs`,
  platform: "node",
  format: "cjs",
  external: ["electron"],
});

await build({
  entryPoints: ["apps/desktop/renderer/index.tsx"],
  banner,
  outfile: `${outdir}/renderer.js`,
  bundle: true,
  platform: "browser",
  format: "iife",
  jsx: "automatic",
  target: "chrome120",
  logLevel: "info",
});

// Apna icon build par banta hai; Tally ka koi asset copy nahi hota.
writeIcon(`${outdir}/icon.png`);

// Journey harness: alag entry, alag folder — packaged dist/ me nahi jata.
await rm(harnessDir, { recursive: true, force: true });
await mkdir(harnessDir, { recursive: true });
await build({
  ...shared,
  entryPoints: ["apps/desktop/src/journey-main.ts"],
  outfile: `${harnessDir}/journey-main.cjs`,
  platform: "node",
  format: "cjs",
  external: ["electron"],
});

// Screenshot tour (documentation ke liye): journey ki tarah harness folder me, dist me nahi.
await build({
  ...shared,
  entryPoints: ["apps/desktop/src/tour-main.ts"],
  outfile: `${harnessDir}/tour-main.cjs`,
  platform: "node",
  format: "cjs",
  external: ["electron"],
});

await copyFile("apps/desktop/renderer/index.html", `${outdir}/index.html`);
await copyFile("apps/desktop/renderer/styles.css", `${outdir}/styles.css`);
// Store ki migration SQL files bundle ke saath chahiye, warna company create karte waqt nahi milengi.
await cp("packages/store/migrations", `${outdir}/migrations`, { recursive: true });
