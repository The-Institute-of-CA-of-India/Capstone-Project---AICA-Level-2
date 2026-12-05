/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { parseTallyXml, readTallyExportFile, TallyXmlError } from "../src/index.js";

const tempDirs: string[] = [];

afterEach(() => {
  for (const dir of tempDirs.splice(0)) rmSync(dir, { recursive: true, force: true });
});

function tempFile(name: string, payload: string | Buffer): string {
  const dir = mkdtempSync(join(tmpdir(), "opentally-tally-"));
  tempDirs.push(dir);
  const path = join(dir, name);
  writeFileSync(path, payload);
  return path;
}

function errorCode(run: () => unknown): string {
  try {
    run();
  } catch (error) {
    if (error instanceof TallyXmlError) return error.code;
    throw error;
  }
  throw new Error("expected a TallyXmlError");
}

describe("parseTallyXml", () => {
  it("builds a tree with attributes, children and text", () => {
    const document = parseTallyXml(`<ENVELOPE mode="read"><BODY><VOUCHER no='7'/></BODY></ENVELOPE>`);

    expect(document.root.name).toBe("ENVELOPE");
    expect(document.root.attributes.mode).toBe("read");
    expect(document.root.children[0]?.name).toBe("BODY");
    expect(document.root.children[0]?.children[0]?.attributes.no).toBe("7");
    expect(document.elements).toBe(3);
    expect(document.maxDepth).toBe(3);
    expect(document.bytes).toBeGreaterThan(0);
  });

  it("decodes named and numeric entities, including Tally's &#4;", () => {
    const document = parseTallyXml(`<A>a &amp; b &lt;c&gt; &#4; &#x41; &quot;q&quot;</A>`);
    expect(document.root.text).toBe(`a & b <c> \u0004 A "q"`);
  });

  it("keeps CDATA literal and skips comments and processing instructions", () => {
    const document = parseTallyXml(`<?xml version="1.0"?><!-- note --><A><![CDATA[x & y]]></A>`);
    expect(document.root.text).toBe("x & y");
    expect(document.elements).toBe(1);
  });

  it("rejects DOCTYPE declarations instead of expanding entities", () => {
    const xml = `<!DOCTYPE foo [<!ENTITY x "boom">]><A>&x;</A>`;
    expect(errorCode(() => parseTallyXml(xml))).toBe("xml.doctype");
  });

  it("rejects unknown entities", () => {
    expect(errorCode(() => parseTallyXml(`<A>&nbsp;</A>`))).toBe("xml.entity");
  });

  it("rejects mismatched, unclosed and multiple roots", () => {
    expect(errorCode(() => parseTallyXml(`<A></B>`))).toBe("xml.mismatch");
    expect(errorCode(() => parseTallyXml(`<A><B></B>`))).toBe("xml.unclosed");
    expect(errorCode(() => parseTallyXml(`<A/><B/>`))).toBe("xml.root");
  });

  it("rejects duplicate attributes", () => {
    expect(errorCode(() => parseTallyXml(`<A x="1" x="2"/>`))).toBe("xml.attribute-duplicate");
  });

  it("enforces the byte, depth, element, attribute and text limits", () => {
    expect(errorCode(() => parseTallyXml(`<A/>`, { maxBytes: 2 }))).toBe("xml.too-large");
    expect(errorCode(() => parseTallyXml(`<A><B><C/></B></A>`, { maxDepth: 2 }))).toBe("xml.too-deep");
    expect(errorCode(() => parseTallyXml(`<A><B/><C/></A>`, { maxElements: 2 }))).toBe("xml.too-many-elements");
    expect(errorCode(() => parseTallyXml(`<A x="1" y="2"/>`, { maxAttributes: 1 }))).toBe(
      "xml.too-many-attributes",
    );
    expect(errorCode(() => parseTallyXml(`<A>abcdef</A>`, { maxTextLength: 4 }))).toBe("xml.text-too-long");
  });
});

describe("readTallyExportFile", () => {
  it("reads a UTF-16LE export with a BOM", () => {
    const xml = `<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER></ENVELOPE>`;
    const payload = Buffer.concat([Buffer.from([0xff, 0xfe]), Buffer.from(xml, "utf16le")]);
    const file = readTallyExportFile(tempFile("export.xml", payload));

    expect(file.document.root.name).toBe("ENVELOPE");
    expect(file.bytes).toBe(payload.length);
  });

  it("reads a UTF-8 export with a BOM", () => {
    const xml = `<ENVELOPE/>`;
    const payload = Buffer.concat([Buffer.from([0xef, 0xbb, 0xbf]), Buffer.from(xml, "utf8")]);
    expect(readTallyExportFile(tempFile("export.xml", payload)).document.root.name).toBe("ENVELOPE");
  });

  it("refuses invalid UTF-8 instead of silently mangling it", () => {
    expect(errorCode(() => readTallyExportFile(tempFile("export.xml", Buffer.from([0xc3, 0x28]))))).toBe(
      "xml.encoding",
    );
  });

  it("checks the file size before reading it", () => {
    const path = tempFile("export.xml", `<ENVELOPE/>`);
    expect(errorCode(() => readTallyExportFile(path, { maxBytes: 4 }))).toBe("xml.too-large");
  });
});
