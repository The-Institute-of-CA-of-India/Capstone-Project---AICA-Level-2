/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Ownership guard: licence, notices ya watermark hataya gaya to gate laal hoti hai. Ye hatane ko
 * namumkin nahi banata, par chup-chaap hatana band karta hai.
 */
import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";
import { OWNER } from "../src/index.js";

const ROOT = join(__dirname, "..", "..", "..");
const HEADER = "© 2026 CA Chetan Gupta. All rights reserved.";
const read = (path: string): string => readFileSync(join(ROOT, path), "utf8");

function sources(dir: string): string[] {
  return readdirSync(join(ROOT, dir), { withFileTypes: true }).flatMap((entry) => {
    if (["node_modules", "dist", "harness"].includes(entry.name)) return [];
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sources(path);
    return /\.(ts|tsx|mjs|css|html|sql)$/.test(entry.name) ? [path] : [];
  });
}

describe("ownership notices", () => {
  it("keeps the owner's details in LICENSE and NOTICE.md", () => {
    for (const file of ["LICENSE", "NOTICE.md"]) {
      const text = read(file);
      for (const value of [OWNER.name, OWNER.email, OWNER.linkedin, OWNER.website, "MRN"]) {
        expect(text, `${file} is missing ${value}`).toContain(value);
      }
    }
    expect(read("LICENSE")).toContain("All Rights Reserved");
  });

  it("keeps a copyright header on every source file", () => {
    const files = ["apps", "packages", "tools"].flatMap(sources);
    expect(files.length).toBeGreaterThan(50);
    const missing = files.filter((file) => !read(file).slice(0, 400).includes(HEADER));
    expect(missing.map((file) => relative(".", file))).toEqual([]);
  });

  it("keeps every manifest proprietary", () => {
    for (const dir of [".", "apps/desktop", "packages/core", "packages/store", "packages/tally-xml"]) {
      const manifest = JSON.parse(read(join(dir, "package.json"))) as { license?: string; private?: boolean; author?: string };
      expect(manifest, dir).toMatchObject({ license: "SEE LICENSE IN LICENSE", private: true });
      expect(manifest.author, dir).toContain(OWNER.name);
    }
  });

  it("keeps the on-screen watermark and the build banner", () => {
    expect(read("apps/desktop/renderer/index.tsx")).toContain('className="watermark"');
    expect(read("apps/desktop/scripts/build.mjs")).toContain(HEADER);
  });
});
