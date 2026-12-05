/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Test harness entry: production shell ko journey hooks ke saath chalata hai.
 * Ye bundle sirf `npm run desktop:journey` ke liye banta hai (apps/desktop/harness/), package me
 * `dist/` ke saath ship nahi hota.
 */
import { join } from "node:path";
import type { ActionRegistry } from "./actions/registry.js";
import { checkJourney, seedJourney } from "./journey.js";
import { dataOf } from "./result.js";
import { createShell } from "./shell.js";

let books: ActionRegistry;
const list = <T,>(action: string): T[] => dataOf<T[]>(books.invoke(action, {}), action);

createShell("journey", {
  // Harness folder se dist assets (migrations, preload, renderer) use hote hain.
  assetsDir: join(__dirname, "..", "dist"),
  journey: {
    seed: (registry) => {
      books = registry;
      seedJourney(registry);
    },
    check: (window, shoot) =>
      checkJourney(window, {
        shoot,
        voucherCount: () => list("vouchers.list").length,
        ledgers: () => list<{ id: string; name: string }>("masters.ledgers.list"),
      }),
  },
});
