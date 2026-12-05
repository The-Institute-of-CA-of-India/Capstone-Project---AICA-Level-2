/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Production Electron entry. Journey harness yahan import nahi hota — woh alag entry
 * (`journey-main.ts`, `npm run desktop:journey`) hai, taki packaged shell me test seeding na jaye.
 */
import { createShell, type Mode } from "./shell.js";

const argv = process.argv;

if (argv.includes("--journey")) {
  console.error("journey mode is a separate harness: run `npm run desktop:journey`");
  process.exit(1);
}

const mode: Mode = argv.includes("--screenshot") ? "screenshot" : argv.includes("--smoke") ? "smoke" : "app";
createShell(mode);
