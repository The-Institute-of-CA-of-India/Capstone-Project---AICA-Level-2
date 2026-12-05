/*! OpenTally © 2026 CA Chetan Gupta. All rights reserved. Proprietary: no copying or use without written permission. See LICENSE. */
/**
 * Limited XML parser: sirf wahi constructs allow karta hai jo Tally envelope me aate hain.
 * DOCTYPE/ENTITY reject (no XXE/expansion), aur bytes, depth, element, attribute aur text par
 * hard limits hain. Scan linear hai; har '<' par aage badhta hai, koi backtracking nahi.
 */
import { readFileSync, statSync } from "node:fs";
import { TextDecoder } from "node:util";
import { TallyXmlError } from "./errors.js";

export interface XmlLimits {
  maxBytes: number;
  maxDepth: number;
  maxElements: number;
  maxAttributes: number;
  maxTextLength: number;
}

export const DEFAULT_XML_LIMITS: XmlLimits = {
  maxBytes: 16 * 1024 * 1024,
  maxDepth: 64,
  maxElements: 200_000,
  maxAttributes: 64,
  maxTextLength: 1_000_000,
};

export interface XmlElement {
  name: string;
  attributes: Record<string, string>;
  children: XmlElement[];
  text: string;
}

export interface XmlDocument {
  root: XmlElement;
  elements: number;
  maxDepth: number;
  bytes: number;
}

export interface TallyFile {
  text: string;
  bytes: number;
  document: XmlDocument;
}

const CLOSE_ANGLE = 62; // >
const SLASH = 47;
const EQUALS = 61;
const DOUBLE_QUOTE = 34;
const SINGLE_QUOTE = 39;

function isNameStart(code: number): boolean {
  return (code >= 65 && code <= 90) || (code >= 97 && code <= 122) || code === 95 || code === 58;
}

function isNameChar(code: number): boolean {
  return isNameStart(code) || (code >= 48 && code <= 57) || code === 46 || code === 45;
}

function isSpace(code: number): boolean {
  return code === 32 || code === 9 || code === 10 || code === 13;
}

export function parseTallyXml(xml: string, overrides: Partial<XmlLimits> = {}): XmlDocument {
  const limits: XmlLimits = { ...DEFAULT_XML_LIMITS, ...overrides };
  const source = xml.charCodeAt(0) === 0xfeff ? xml.slice(1) : xml;
  const bytes = Buffer.byteLength(source, "utf8");

  if (bytes > limits.maxBytes) {
    throw new TallyXmlError("xml.too-large", `${bytes} bytes exceeds the ${limits.maxBytes} byte limit`, 0);
  }
  if (source.includes("\u0000")) {
    throw new TallyXmlError("xml.encoding", "document contains NUL characters; decode UTF-16 before parsing", 0);
  }

  const length = source.length;
  const stack: XmlElement[] = [];
  let root: XmlElement | null = null;
  let elements = 0;
  let maxDepth = 0;
  let i = 0;

  const fail = (code: string, message: string, position: number): never => {
    throw new TallyXmlError(code, message, position);
  };

  const appendText = (raw: string, at: number, decode: boolean): void => {
    if (raw.length === 0) return;
    const value = decode ? decodeEntities(raw, at) : raw;
    const top = stack[stack.length - 1];
    if (top === undefined) {
      if (value.trim() !== "") fail("xml.trailing", "text found outside the root element", at);
      return;
    }
    if (top.text.length + value.length > limits.maxTextLength) {
      fail("xml.text-too-long", `text node exceeds ${limits.maxTextLength} characters`, at);
    }
    top.text += value;
  };

  while (i < length) {
    const lt = source.indexOf("<", i);
    if (lt === -1) {
      appendText(source.slice(i), i, true);
      i = length;
      break;
    }
    if (lt > i) appendText(source.slice(i, lt), i, true);
    i = lt;

    if (source.startsWith("<!--", i)) {
      const end = source.indexOf("-->", i + 4);
      if (end === -1) fail("xml.comment-unclosed", "comment is not closed", i);
      i = end + 3;
      continue;
    }

    if (source.startsWith("<![CDATA[", i)) {
      const end = source.indexOf("]]>", i + 9);
      if (end === -1) fail("xml.cdata-unclosed", "CDATA section is not closed", i);
      appendText(source.slice(i + 9, end), i + 9, false);
      i = end + 3;
      continue;
    }

    if (source.startsWith("<?", i)) {
      const end = source.indexOf("?>", i + 2);
      if (end === -1) fail("xml.pi-unclosed", "processing instruction is not closed", i);
      i = end + 2;
      continue;
    }

    if (source.startsWith("</", i)) {
      i += 2;
      const nameStart = i;
      if (!isNameStart(source.charCodeAt(i))) fail("xml.bad-name", "invalid closing tag name", i);
      i += 1;
      while (i < length && isNameChar(source.charCodeAt(i))) i += 1;
      const name = source.slice(nameStart, i);
      while (i < length && isSpace(source.charCodeAt(i))) i += 1;
      if (source.charCodeAt(i) !== CLOSE_ANGLE) fail("xml.malformed", `closing tag </${name}> is malformed`, nameStart);
      i += 1;

      const open = stack.pop();
      if (open === undefined) {
        throw new TallyXmlError("xml.unexpected-close", `unexpected closing tag </${name}>`, nameStart);
      }
      if (open.name !== name) fail("xml.mismatch", `expected </${open.name}> but found </${name}>`, nameStart);
      continue;
    }

    if (source.startsWith("<!", i)) {
      if (/^<!DOCTYPE/i.test(source.slice(i, i + 9))) {
        fail("xml.doctype", "DOCTYPE declarations are not allowed", i);
      }
      fail("xml.malformed", "markup declarations are not allowed", i);
    }

    i += 1;

    const nameStart = i;
    if (!isNameStart(source.charCodeAt(i))) fail("xml.bad-name", "invalid element name", i);
    i += 1;
    while (i < length && isNameChar(source.charCodeAt(i))) i += 1;
    const name = source.slice(nameStart, i);

    const attributes: Record<string, string> = Object.create(null) as Record<string, string>;
    let attributeCount = 0;
    let selfClosing = false;

    for (;;) {
      while (i < length && isSpace(source.charCodeAt(i))) i += 1;
      if (i >= length) fail("xml.unclosed", `tag <${name}> is not closed`, nameStart);

      const code = source.charCodeAt(i);
      if (code === CLOSE_ANGLE) {
        i += 1;
        break;
      }
      if (code === SLASH) {
        if (source.charCodeAt(i + 1) === CLOSE_ANGLE) {
          i += 2;
          selfClosing = true;
          break;
        }
        fail("xml.malformed", "unexpected '/' in tag", i);
      }
      if (!isNameStart(code)) fail("xml.malformed", `malformed attribute in <${name}>`, i);

      const attrStart = i;
      i += 1;
      while (i < length && isNameChar(source.charCodeAt(i))) i += 1;
      const attrName = source.slice(attrStart, i);

      while (i < length && isSpace(source.charCodeAt(i))) i += 1;
      if (source.charCodeAt(i) !== EQUALS) fail("xml.malformed", `attribute ${attrName} has no '='`, attrStart);
      i += 1;
      while (i < length && isSpace(source.charCodeAt(i))) i += 1;

      const quote = source.charCodeAt(i);
      if (quote !== DOUBLE_QUOTE && quote !== SINGLE_QUOTE) {
        fail("xml.malformed", `attribute ${attrName} value must be quoted`, i);
      }
      i += 1;
      const valueEnd = source.indexOf(quote === DOUBLE_QUOTE ? "\"" : "'", i);
      if (valueEnd === -1) fail("xml.unclosed", `attribute ${attrName} value is not closed`, i);

      if (attrName in attributes) fail("xml.attribute-duplicate", `duplicate attribute ${attrName}`, attrStart);
      attributeCount += 1;
      if (attributeCount > limits.maxAttributes) {
        fail("xml.too-many-attributes", `element <${name}> exceeds ${limits.maxAttributes} attributes`, attrStart);
      }
      attributes[attrName] = decodeEntities(source.slice(i, valueEnd), i);
      i = valueEnd + 1;
    }

    elements += 1;
    if (elements > limits.maxElements) {
      fail("xml.too-many-elements", `document exceeds ${limits.maxElements} elements`, nameStart);
    }
    const depth = stack.length + 1;
    if (depth > limits.maxDepth) fail("xml.too-deep", `element <${name}> exceeds depth ${limits.maxDepth}`, nameStart);
    if (depth > maxDepth) maxDepth = depth;

    const element: XmlElement = { name, attributes, children: [], text: "" };
    if (stack.length === 0) {
      if (root !== null) fail("xml.root", "document has more than one root element", nameStart);
      root = element;
    } else {
      stack[stack.length - 1]!.children.push(element);
    }
    if (!selfClosing) stack.push(element);
  }

  if (stack.length > 0) {
    fail("xml.unclosed", `element <${stack[stack.length - 1]!.name}> is never closed`, length);
  }
  if (root === null) throw new TallyXmlError("xml.root", "document has no root element", 0);

  return { root, elements, maxDepth, bytes };
}

/** BOM dekhkar decode karta hai; UTF-16 file bina BOM ke silently mojibake nahi hoti. */
export function readTallyExportFile(path: string, overrides: Partial<XmlLimits> = {}): TallyFile {
  const limits: XmlLimits = { ...DEFAULT_XML_LIMITS, ...overrides };
  let size: number;
  try {
    const stat = statSync(path);
    if (!stat.isFile()) throw new TallyXmlError("file.not-file", `${path} is not a file`);
    size = stat.size;
  } catch (error) {
    if (error instanceof TallyXmlError) throw error;
    throw new TallyXmlError("file.unreadable", `cannot read ${path}: ${messageOf(error)}`);
  }

  if (size > limits.maxBytes) {
    throw new TallyXmlError("xml.too-large", `${path} is ${size} bytes; limit is ${limits.maxBytes}`);
  }

  let buffer: Buffer;
  try {
    buffer = readFileSync(path);
  } catch (error) {
    throw new TallyXmlError("file.unreadable", `cannot read ${path}: ${messageOf(error)}`);
  }

  const text = decodeBuffer(buffer);
  return { text, bytes: size, document: parseTallyXml(text, limits) };
}

function decodeBuffer(buffer: Buffer): string {
  if (buffer.length >= 2 && buffer[0] === 0xff && buffer[1] === 0xfe) {
    return buffer.subarray(2).toString("utf16le");
  }
  if (buffer.length >= 2 && buffer[0] === 0xfe && buffer[1] === 0xff) {
    const body = buffer.subarray(2);
    if (body.length % 2 !== 0) throw new TallyXmlError("xml.encoding", "UTF-16BE file has an odd byte count");
    const copy = Buffer.from(body);
    copy.swap16();
    return copy.toString("utf16le");
  }

  const body =
    buffer.length >= 3 && buffer[0] === 0xef && buffer[1] === 0xbb && buffer[2] === 0xbf
      ? buffer.subarray(3)
      : buffer;
  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(body);
  } catch {
    throw new TallyXmlError("xml.encoding", "file is not valid UTF-8 and has no UTF-16 BOM");
  }
  if (text.includes("\u0000")) {
    throw new TallyXmlError("xml.encoding", "file contains NUL characters; expected UTF-8 or UTF-16 with BOM");
  }
  return text;
}

function decodeEntities(raw: string, base: number): string {
  if (!raw.includes("&")) return raw;
  let out = "";
  let from = 0;

  for (;;) {
    const amp = raw.indexOf("&", from);
    if (amp === -1) {
      out += raw.slice(from);
      return out;
    }
    out += raw.slice(from, amp);

    const semi = raw.indexOf(";", amp + 1);
    if (semi === -1 || semi - amp > 12) {
      throw new TallyXmlError("xml.entity", "unterminated entity reference", base + amp);
    }
    const body = raw.slice(amp + 1, semi);
    let decoded: string;

    if (body === "amp") decoded = "&";
    else if (body === "lt") decoded = "<";
    else if (body === "gt") decoded = ">";
    else if (body === "quot") decoded = "\"";
    else if (body === "apos") decoded = "'";
    else if (/^#\d+$/.test(body)) decoded = codePointString(Number(body.slice(1)), base + amp);
    else if (/^#x[0-9a-fA-F]+$/.test(body)) decoded = codePointString(Number.parseInt(body.slice(2), 16), base + amp);
    else throw new TallyXmlError("xml.entity", `unknown entity &${body};`, base + amp);

    out += decoded;
    from = semi + 1;
  }
}

function codePointString(codePoint: number, position: number): string {
  if (!Number.isInteger(codePoint) || codePoint < 0 || codePoint > 0x10ffff) {
    throw new TallyXmlError("xml.entity", `invalid character reference (${codePoint})`, position);
  }
  return String.fromCodePoint(codePoint);
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
