/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Fuzz/property test: random mutations aur truncation par parser ko sirf do hi results dene chahiye —
 * valid document ya typed TallyXmlError. Koi uncaught exception, hang ya limit bypass nahi.
 * Deterministic PRNG use hota hai taki failure reproducible ho.
 */
import { describe, expect, it } from "vitest";
import {
  DEFAULT_XML_LIMITS,
  parseTallyXml,
  previewTallyExport,
  TallyXmlError,
  type XmlLimits,
} from "../src/index.js";

const BASE = `<?xml version="1.0" encoding="UTF-8"?>
<ENVELOPE>
  <HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>
  <BODY><IMPORTDATA>
    <REQUESTDESC><STATICVARIABLES><SVCURRENTCOMPANY>Fuzz Co</SVCURRENTCOMPANY></STATICVARIABLES></REQUESTDESC>
    <REQUESTDATA>
      <TALLYMESSAGE><LEDGER NAME="Cash"/></TALLYMESSAGE>
      <TALLYMESSAGE><LEDGER NAME="Rent"/></TALLYMESSAGE>
      <TALLYMESSAGE><VOUCHER><DATE>20260401</DATE><VOUCHERTYPENAME>Payment</VOUCHERTYPENAME>
        <VOUCHERNUMBER>7</VOUCHERNUMBER>
        <ALLLEDGERENTRIES.LIST><LEDGERNAME>Rent</LEDGERNAME><ISDEEMEDPOSITIVE>Yes</ISDEEMEDPOSITIVE><AMOUNT>-44.00</AMOUNT></ALLLEDGERENTRIES.LIST>
        <ALLLEDGERENTRIES.LIST><LEDGERNAME>Cash</LEDGERNAME><ISDEEMEDPOSITIVE>No</ISDEEMEDPOSITIVE><AMOUNT>44.00</AMOUNT></ALLLEDGERENTRIES.LIST>
      </VOUCHER></TALLYMESSAGE>
    </REQUESTDATA>
  </IMPORTDATA></BODY>
</ENVELOPE>`;

const TOKENS = [
  "<",
  ">",
  "/",
  '"',
  "'",
  "&",
  ";",
  "&amp;",
  "&unknown;",
  "<![CDATA[",
  "]]>",
  "<!--",
  "-->",
  "<?",
  "?>",
  "<!DOCTYPE x>",
  "<A>",
  "</A>",
  "\u0000",
  "\n",
  "&#1114112;",
];

const HARD_LIMITS: Partial<XmlLimits> = {
  maxDepth: 8,
  maxElements: 60,
  maxAttributes: 3,
  maxTextLength: 128,
  maxBytes: 4096,
};

/** Mulberry32: chhota deterministic PRNG, koi dependency nahi. */
function random(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 0x1_0000_0000;
  };
}

function mutate(text: string, next: () => number): string {
  const at = Math.floor(next() * (text.length + 1));
  const token = TOKENS[Math.floor(next() * TOKENS.length)]!;
  switch (Math.floor(next() * 6)) {
    case 0: {
      // Byte/token ko replace karo.
      const width = 1 + Math.floor(next() * 8);
      return text.slice(0, at) + token + text.slice(at + width);
    }
    case 1: {
      // Slice delete.
      const width = 1 + Math.floor(next() * 64);
      return text.slice(0, at) + text.slice(at + width);
    }
    case 2:
      // Token insert.
      return text.slice(0, at) + token + text.slice(at);
    case 3:
      // Truncate (unclosed tags/attributes/text).
      return text.slice(0, at);
    case 4: {
      // Slice duplicate: nesting/duplicate roots aur duplicate attributes generate karta hai.
      const width = 1 + Math.floor(next() * 48);
      return text.slice(0, at) + text.slice(at, at + width) + text.slice(at);
    }
    default:
      return text.slice(0, at) + `<${token}>` + text.slice(at);
  }
}

function expectTypedOrValid(run: () => unknown): void {
  try {
    run();
  } catch (error) {
    if (!(error instanceof TallyXmlError)) {
      throw error;
    }
    expect(error.code).toMatch(/^xml\./);
  }
}

describe("bounded parser fuzz", () => {
  it("never throws a non-TallyXmlError for 400 mutated envelopes", { timeout: 20_000 }, () => {
    const next = random(0x5eed_1234);
    let mutations = BASE;
    let parsed = 0;
    let rejected = 0;

    for (let iteration = 0; iteration < 400; iteration += 1) {
      mutations = mutate(iteration % 10 === 0 ? BASE : mutations, next);
      const started = Date.now();

      try {
        const document = parseTallyXml(mutations, HARD_LIMITS);
        // Success par bhi limits toote nahi chahiye.
        expect(document.elements).toBeLessThanOrEqual(HARD_LIMITS.maxElements!);
        expect(document.maxDepth).toBeLessThanOrEqual(HARD_LIMITS.maxDepth!);
        expect(document.root.name.length).toBeGreaterThan(0);
        previewTallyExport(mutations, HARD_LIMITS);
        parsed += 1;
      } catch (error) {
        if (!(error instanceof TallyXmlError)) throw error;
        expect(error.code).toMatch(/^(xml|tally)\./);
        rejected += 1;
      }

      // Koi bhi input 2s se zyada nahi le sakta (hang ka direct signal).
      expect(Date.now() - started).toBeLessThan(2_000);
    }

    // Property meaningful rahe: dono raste exercise hue.
    expect(parsed + rejected).toBe(400);
    expect(rejected).toBeGreaterThan(100);
  });

  it("parses or rejects every truncation of the envelope", { timeout: 10_000 }, () => {
    for (let cut = 0; cut <= BASE.length; cut += 17) {
      const input = BASE.slice(0, cut);
      expectTypedOrValid(() => previewTallyExport(input, DEFAULT_XML_LIMITS));
    }
  });

  it("stays inside every hard limit or throws before exceeding it", { timeout: 10_000 }, () => {
    const next = random(0xc0ffee);
    for (let iteration = 0; iteration < 200; iteration += 1) {
      const input = mutate(BASE, next);
      try {
        const document = parseTallyXml(input, HARD_LIMITS);
        expect(document.elements).toBeLessThanOrEqual(HARD_LIMITS.maxElements!);
        expect(document.maxDepth).toBeLessThanOrEqual(HARD_LIMITS.maxDepth!);
        expect(document.bytes).toBeLessThanOrEqual(HARD_LIMITS.maxBytes!);
        const count = (element: { children: { name: string }[] }): number => 1 + element.children.length;
        expect(count(document.root)).toBeGreaterThan(0);
      } catch (error) {
        if (!(error instanceof TallyXmlError)) throw error;
        expect(error.position === null || error.position >= 0).toBe(true);
      }
    }
  });

  it("rejects explicit limit crossings with the documented code", () => {
    const deep = "<A>".repeat(20) + "</A>".repeat(20);
    const wide = `<R>${"<V/>".repeat(100)}</R>`;
    const longText = `<R>${"x".repeat(2_000)}</R>`;
    const manyAttributes = `<R ${Array.from({ length: 10 }, (_, index) => `a${index}="v"`).join(" ")}/>`;

    const expectCode = (xml: string, limits: Partial<XmlLimits>, code: string): void => {
      let caught: unknown;
      try {
        parseTallyXml(xml, limits);
      } catch (error) {
        caught = error;
      }
      expect(caught).toBeInstanceOf(TallyXmlError);
      expect((caught as TallyXmlError).code).toBe(code);
    };

    expectCode(deep, { maxDepth: 5 }, "xml.too-deep");
    expectCode(wide, { maxElements: 50 }, "xml.too-many-elements");
    expectCode(longText, { maxTextLength: 100 }, "xml.text-too-long");
    expectCode(manyAttributes, { maxAttributes: 5 }, "xml.too-many-attributes");
    expectCode("<R/>", { maxBytes: 2 }, "xml.too-large");
  });
});
