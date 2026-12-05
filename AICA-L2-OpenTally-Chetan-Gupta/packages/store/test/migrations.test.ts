/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { describe, expect, it } from "vitest";
import { StoreError } from "../src/errors.js";
import { migrationsDirFrom } from "../src/migrations.js";

describe("default migrations folder", () => {
  it("reports a typed StoreError when the bundle has no import.meta.url", () => {
    let caught: unknown;
    try {
      migrationsDirFrom(undefined);
    } catch (error) {
      caught = error;
    }

    expect(caught).toBeInstanceOf(StoreError);
    expect((caught as StoreError).code).toBe("schema.migrations");
    // Message UI tak jata hai, isliye fix (migrationsDir dena) bhi batana chahiye.
    expect((caught as StoreError).message).toContain("import.meta.url is unavailable");
  });

  it("resolves the folder next to the module that asked for it", () => {
    const dir = migrationsDirFrom("file:///C:/app/dist/store.js").replaceAll("\\", "/");

    expect(dir).toMatch(/^C:\/app\/migrations\/?$/);
  });
});
