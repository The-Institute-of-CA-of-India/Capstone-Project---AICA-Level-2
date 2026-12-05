/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Near-limit performance: linear-time claim ko measure karta hai. 200k elements (documented limit)
 * parse hone chahiye sane time me; limit cross karte hi typed error fast aana chahiye.
 * Thresholds machine-relative hain, isliye generous rakhe gaye hain — regression pakadne ke liye kaafi.
 */
import { describe, expect, it } from "vitest";
import { DEFAULT_XML_LIMITS, parseTallyXml, TallyXmlError } from "../src/index.js";

const PARSE_BUDGET_MS = 5_000;
const FAIL_FAST_BUDGET_MS = 2_000;

function elementDocument(elements: number): string {
  // Root bhi ek element hai; baaki self-closing leaves.
  return `<R>${"<V/>".repeat(elements - 1)}</R>`;
}

function timed(run: () => void): number {
  const started = performance.now();
  run();
  return performance.now() - started;
}

function codeOf(run: () => void): string {
  try {
    run();
  } catch (error) {
    if (!(error instanceof TallyXmlError)) throw error;
    return error.code;
  }
  return "no-error";
}

describe("parser near-limit performance", () => {
  it("parses exactly maxElements within the budget", { timeout: 30_000 }, () => {
    const xml = elementDocument(DEFAULT_XML_LIMITS.maxElements);
    expect(xml.length).toBeGreaterThan(700_000);

    let document: ReturnType<typeof parseTallyXml> | undefined;
    const elapsed = timed(() => {
      document = parseTallyXml(xml);
    });

    expect(document?.elements).toBe(DEFAULT_XML_LIMITS.maxElements);
    expect(document?.maxDepth).toBe(2);
    expect(elapsed).toBeLessThan(PARSE_BUDGET_MS);
    // Linear scan ka rough evidence: 200k elements par per-element cost bounded.
    expect(elapsed / DEFAULT_XML_LIMITS.maxElements).toBeLessThan(0.1);
  });

  it("fails fast one element past the limit", { timeout: 30_000 }, () => {
    const xml = elementDocument(DEFAULT_XML_LIMITS.maxElements + 1);
    let code = "no-error";
    const elapsed = timed(() => {
      code = codeOf(() => parseTallyXml(xml));
    });

    expect(code).toBe("xml.too-many-elements");
    expect(elapsed).toBeLessThan(FAIL_FAST_BUDGET_MS);
  });

  it("fails fast on an oversized file before parsing the body", { timeout: 30_000 }, () => {
    const limits = { maxBytes: 1024 };
    const xml = `<R>${"x".repeat(2_000)}</R>`;
    let code = "no-error";
    const elapsed = timed(() => {
      code = codeOf(() => parseTallyXml(xml, limits));
    });

    expect(code).toBe("xml.too-large");
    expect(elapsed).toBeLessThan(FAIL_FAST_BUDGET_MS);
  });

  it("fails fast at the default 16 MiB byte ceiling", { timeout: 30_000 }, () => {
    const xml = "x".repeat(DEFAULT_XML_LIMITS.maxBytes + 1);
    let code = "no-error";
    const elapsed = timed(() => {
      code = codeOf(() => parseTallyXml(xml));
    });

    expect(code).toBe("xml.too-large");
    expect(elapsed).toBeLessThan(FAIL_FAST_BUDGET_MS);
  });
});
