/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Documentation harness entry (`npm run desktop:tour`): temp data root me demo books, `.env` wala
 * asli AI. Requests bahar jati hain aur sirf fictional data le jati hain. Package me ship nahi hota.
 */
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { loadEnvDefaults } from "./agent/env.js";
import { createShell } from "./shell.js";
import { runTour, seedTour } from "./tour.js";

const envDefaults = loadEnvDefaults(process.env, join(__dirname, "..", "..", "..", ".env"));
if (envDefaults === undefined) {
  console.error("desktop:tour needs AI_BaseURL and AI_APIKey in .env");
  process.exit(1);
}
mkdirSync("docs/screenshots/raw", { recursive: true });

createShell("journey", {
  assetsDir: join(__dirname, "..", "dist"),
  envDefaults,
  journey: {
    seed: seedTour,
    check: (window, shoot) => runTour(window, shoot, process.env.OPENTALLY_LIVE_MODEL ?? "kado"),
  },
});
