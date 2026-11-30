import {
  AlignmentType,
  Document,
  Footer,
  Header,
  HeadingLevel,
  HeightRule,
  ImageRun,
  LevelFormat,
  PageNumber,
  Packer,
  Paragraph,
  Table,
  TableCell,
  TableRow,
  TextRun,
  WidthType,
} from "docx";
import type { LetterheadTemplate, TextBox, ImageBox, BoxElement, DecorationBox } from "./types";
import { PAGE_DIMENSIONS } from "./defaults";
import { buildDecorationSvg } from "./defaults.helpers";

const mm2twip = (mm: number) => Math.round((mm / 25.4) * 1440);
const pt2halfPt = (pt: number) => Math.max(2, Math.round(pt * 2));
const mm2px = (mm: number) => Math.round((mm / 25.4) * 96);

function stripHtmlToRuns(html: string, base: Partial<TextBox>): TextRun[] {
  // Very lightweight HTML → runs converter. Supports <br>, <b>/<strong>,
  // <i>/<em>, <u>. Strips all other tags.
  const runs: TextRun[] = [];
  const src = html.replace(/&nbsp;/g, "\u00A0").replace(/&amp;/g, "&");
  const tokens = src.split(/(<[^>]+>)/g);
  let bold = base.bold ?? false;
  let italic = base.italic ?? false;
  let underline = false;
  const size = pt2halfPt(base.fontSize ?? 11);
  const color = (base.color ?? "#0f172a").replace("#", "");
  const flush = (text: string) => {
    if (!text) return;
    const parts = text.split("\n");
    parts.forEach((p, i) => {
      if (i > 0) runs.push(new TextRun({ break: 1 }));
      if (p)
        runs.push(
          new TextRun({
            text: p,
            bold,
            italics: italic,
            underline: underline ? {} : undefined,
            size,
            color,
          }),
        );
    });
  };
  for (const tok of tokens) {
    if (!tok) continue;
    if (tok.startsWith("<")) {
      const m = tok.match(/<\/?\s*([a-zA-Z0-9]+)/);
      const tag = m?.[1]?.toLowerCase();
      const closing = tok.startsWith("</");
      if (tag === "br") runs.push(new TextRun({ break: 1 }));
      else if (tag === "b" || tag === "strong") bold = !closing ? true : (base.bold ?? false);
      else if (tag === "i" || tag === "em") italic = !closing ? true : (base.italic ?? false);
      else if (tag === "u") underline = !closing;
      continue;
    }
    // decode a few remaining entities
    const decoded = tok
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'");
    flush(decoded);
  }
  return runs;
}

async function loadImageBytes(src: string): Promise<{ data: Uint8Array; type: "png" | "jpg" | "gif" | "bmp" | "svg" }> {
  const res = await fetch(src);
  const blob = await res.blob();
  const buf = new Uint8Array(await blob.arrayBuffer());
  let type: "png" | "jpg" | "gif" | "bmp" | "svg" = "png";
  if (blob.type.includes("jpeg") || blob.type.includes("jpg")) type = "jpg";
  else if (blob.type.includes("gif")) type = "gif";
  else if (blob.type.includes("bmp")) type = "bmp";
  else if (blob.type.includes("svg")) type = "svg";
  return { data: buf, type };
}

async function boxToParagraph(box: BoxElement): Promise<Paragraph> {
  const pngFallback = new Uint8Array([
    137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 1, 0, 0, 0, 1, 8, 6, 0,
    0, 0, 31, 21, 196, 137, 0, 0, 0, 13, 73, 68, 65, 84, 120, 156, 99, 0, 1, 0, 0, 5, 0, 1, 13, 10,
    45, 180, 0, 0, 0, 0, 73, 69, 78, 68, 174, 66, 96, 130,
  ]);
  if (box.kind === "decoration") {
    const d = box as DecorationBox;
    const svg = buildDecorationSvg(d);
    const data = new TextEncoder().encode(svg);
    return new Paragraph({
      children: [
        new ImageRun({
          type: "svg",
          data,
          fallback: { type: "png", data: pngFallback },
          transformation: { width: mm2px(d.width), height: mm2px(d.height) },
        }),
      ],
    });
  }
  if (box.kind === "image") {
    const b = box as ImageBox;
    try {
      const { data, type } = await loadImageBytes(b.src);
      if (type === "svg") {
        return new Paragraph({
          children: [
            new ImageRun({
              type: "svg",
              data,
              fallback: { type: "png", data: pngFallback },
              transformation: { width: mm2px(b.width), height: mm2px(b.height) },
            }),
          ],
        });
      }
      return new Paragraph({
        children: [
          new ImageRun({
            type,
            data,
            transformation: { width: mm2px(b.width), height: mm2px(b.height) },
          }),
        ],
      });
    } catch {
      return new Paragraph({ children: [new TextRun({ text: "[image]", italics: true, color: "94a3b8" })] });
    }
  }
  const t = box as TextBox;
  const align =
    t.align === "center" ? AlignmentType.CENTER : t.align === "right" ? AlignmentType.RIGHT : AlignmentType.LEFT;
  return new Paragraph({
    alignment: align,
    children: stripHtmlToRuns(t.html, t),
  });
}

async function boxesToParagraphs(boxes: readonly BoxElement[]): Promise<Paragraph[]> {
  const visible = boxes.filter((b) => !b.hidden);
  const out: Paragraph[] = [];
  for (const b of visible) out.push(await boxToParagraph(b));
  return out.length ? out : [new Paragraph({ children: [new TextRun("")] })];
}

/**
 * Convert the editor's HTML body into a real Word document structure:
 * headings (h1-h6), paragraphs, bullet/numbered lists, alignment, bold,
 * italic, underline, and line breaks. Uses the browser's DOMParser so we
 * don't try to hand-parse HTML with regex.
 */
type RunStyle = { bold?: boolean; italic?: boolean; underline?: boolean };

function collectRuns(node: Node, style: RunStyle, out: TextRun[]): void {
  if (node.nodeType === 3) {
    const text = (node.nodeValue || "").replace(/\u00A0/g, " ");
    if (text.length === 0) return;
    // Preserve embedded line breaks as break runs.
    const parts = text.split("\n");
    parts.forEach((p, i) => {
      if (i > 0) out.push(new TextRun({ break: 1 }));
      if (p)
        out.push(
          new TextRun({
            text: p,
            bold: style.bold,
            italics: style.italic,
            underline: style.underline ? {} : undefined,
          }),
        );
    });
    return;
  }
  if (node.nodeType !== 1) return;
  const el = node as HTMLElement;
  const tag = el.tagName.toLowerCase();
  if (tag === "br") {
    out.push(new TextRun({ break: 1 }));
    return;
  }
  const next: RunStyle = { ...style };
  if (tag === "b" || tag === "strong") next.bold = true;
  if (tag === "i" || tag === "em") next.italic = true;
  if (tag === "u") next.underline = true;
  // Pick up inline style="font-weight:bold" and italic/underline.
  const s = el.getAttribute("style") || "";
  if (/font-weight\s*:\s*(bold|[6-9]\d\d)/i.test(s)) next.bold = true;
  if (/font-style\s*:\s*italic/i.test(s)) next.italic = true;
  if (/text-decoration[^;]*underline/i.test(s)) next.underline = true;
  el.childNodes.forEach((c) => collectRuns(c, next, out));
}

function alignmentFromEl(el: HTMLElement): (typeof AlignmentType)[keyof typeof AlignmentType] | undefined {
  const s = (el.getAttribute("style") || "").toLowerCase();
  const a = (el.getAttribute("align") || "").toLowerCase();
  const m = s.match(/text-align\s*:\s*(left|right|center|justify)/);
  const val = m?.[1] || a;
  if (val === "center") return AlignmentType.CENTER;
  if (val === "right") return AlignmentType.RIGHT;
  if (val === "justify") return AlignmentType.JUSTIFIED;
  if (val === "left") return AlignmentType.LEFT;
  return undefined;
}

const HEADING_MAP: Record<string, (typeof HeadingLevel)[keyof typeof HeadingLevel]> = {
  h1: HeadingLevel.HEADING_1,
  h2: HeadingLevel.HEADING_2,
  h3: HeadingLevel.HEADING_3,
  h4: HeadingLevel.HEADING_4,
  h5: HeadingLevel.HEADING_5,
  h6: HeadingLevel.HEADING_6,
};

function walkBlocks(node: Node, out: Paragraph[], listCtx?: { ref: string; level: number }): void {
  if (node.nodeType === 3) {
    const text = (node.nodeValue || "").trim();
    if (!text) return;
    out.push(new Paragraph({ children: [new TextRun({ text })] }));
    return;
  }
  if (node.nodeType !== 1) return;
  const el = node as HTMLElement;
  const tag = el.tagName.toLowerCase();

  if (tag in HEADING_MAP) {
    const runs: TextRun[] = [];
    collectRuns(el, { bold: true }, runs);
    out.push(
      new Paragraph({
        heading: HEADING_MAP[tag],
        alignment: alignmentFromEl(el),
        children: runs.length ? runs : [new TextRun("")],
      }),
    );
    return;
  }

  if (tag === "ul" || tag === "ol") {
    const ref = tag === "ol" ? "num" : "bul";
    const level = listCtx ? listCtx.level + 1 : 0;
    el.childNodes.forEach((li) => {
      if (li.nodeType === 1 && (li as HTMLElement).tagName.toLowerCase() === "li") {
        const runs: TextRun[] = [];
        (li as HTMLElement).childNodes.forEach((c) => {
          const cTag = c.nodeType === 1 ? (c as HTMLElement).tagName.toLowerCase() : "";
          if (cTag === "ul" || cTag === "ol") return; // handle nested below
          collectRuns(c, {}, runs);
        });
        out.push(
          new Paragraph({
            numbering: { reference: ref, level: Math.min(level, 3) },
            children: runs.length ? runs : [new TextRun("")],
          }),
        );
        (li as HTMLElement).childNodes.forEach((c) => {
          const cTag = c.nodeType === 1 ? (c as HTMLElement).tagName.toLowerCase() : "";
          if (cTag === "ul" || cTag === "ol") walkBlocks(c, out, { ref, level });
        });
      }
    });
    return;
  }

  if (tag === "blockquote") {
    const runs: TextRun[] = [];
    collectRuns(el, {}, runs);
    out.push(
      new Paragraph({
        indent: { left: 720 },
        children: runs.length ? runs : [new TextRun("")],
      }),
    );
    return;
  }

  if (tag === "p" || tag === "div") {
    const runs: TextRun[] = [];
    // If a block contains nested block-level children (list, heading), recurse
    // instead of flattening.
    const hasNestedBlock = Array.from(el.children).some((c) =>
      /^(p|div|h[1-6]|ul|ol|blockquote)$/i.test(c.tagName),
    );
    if (hasNestedBlock) {
      el.childNodes.forEach((c) => walkBlocks(c, out, listCtx));
      return;
    }
    collectRuns(el, {}, runs);
    out.push(
      new Paragraph({
        alignment: alignmentFromEl(el),
        children: runs.length ? runs : [new TextRun("")],
      }),
    );
    return;
  }

  // Fallback: recurse into unknown containers (e.g. <span>, <section>).
  el.childNodes.forEach((c) => walkBlocks(c, out, listCtx));
}

function htmlBodyToParagraphs(html: string): Paragraph[] {
  const wrapper = document.createElement("div");
  wrapper.innerHTML = html || "";
  const out: Paragraph[] = [];
  wrapper.childNodes.forEach((n) => walkBlocks(n, out));
  return out.length ? out : [new Paragraph({ children: [new TextRun("")] })];
}

export async function exportDocx(template: LetterheadTemplate, bodyHtml: string) {
  const dims = PAGE_DIMENSIONS[template.pageSetup.size];
  const portrait = template.pageSetup.orientation === "portrait";
  const pageW = portrait ? dims.w : dims.h;
  const pageH = portrait ? dims.h : dims.w;
  const m = template.pageSetup.margins;

  const headerParas = await boxesToParagraphs(template.header);
  const footerParas = await boxesToParagraphs(template.footer);

  const pn = template.pageNumber;
  if (pn.enabled) {
    const pnAlign =
      pn.position === "center" ? AlignmentType.CENTER : pn.position === "right" ? AlignmentType.RIGHT : AlignmentType.LEFT;
    const pnPara = new Paragraph({
      alignment: pnAlign,
      children: [
        new TextRun({
          children:
            pn.format === "page-n-of-m"
              ? ["Page ", PageNumber.CURRENT, " of ", PageNumber.TOTAL_PAGES]
              : pn.format === "page-n"
                ? ["Page ", PageNumber.CURRENT]
                : [PageNumber.CURRENT],
          size: 18,
          color: "64748B",
        }),
      ],
    });
    if (pn.location === "footer") footerParas.unshift(pnPara);
    else headerParas.push(pnPara);
  }

  const bodyParas = htmlBodyToParagraphs(bodyHtml);

  const doc = new Document({
    creator: "Letterhead Designer",
    title: template.name,
    numbering: {
      config: [
        {
          reference: "bul",
          levels: [0, 1, 2, 3].map((lvl) => ({
            level: lvl,
            format: LevelFormat.BULLET,
            text: ["•", "◦", "▪", "▫"][lvl] || "•",
            alignment: AlignmentType.LEFT,
            style: { paragraph: { indent: { left: 720 + lvl * 360, hanging: 360 } } },
          })),
        },
        {
          reference: "num",
          levels: [0, 1, 2, 3].map((lvl) => ({
            level: lvl,
            format: LevelFormat.DECIMAL,
            text: `%${lvl + 1}.`,
            alignment: AlignmentType.LEFT,
            style: { paragraph: { indent: { left: 720 + lvl * 360, hanging: 360 } } },
          })),
        },
      ],
    },
    sections: [
      {
        properties: {
          page: {
            size: { width: mm2twip(pageW), height: mm2twip(pageH), orientation: portrait ? undefined : undefined },
            margin: {
              top: mm2twip(m.top + template.pageSetup.headerHeight + 4),
              right: mm2twip(m.right),
              bottom: mm2twip(m.bottom + template.pageSetup.footerHeight + 4),
              left: mm2twip(m.left),
              header: mm2twip(m.top),
              footer: mm2twip(m.bottom),
            },
          },
        },
        headers: { default: new Header({ children: headerParas }) },
        footers: { default: new Footer({ children: footerParas }) },
        children: bodyParas,
      },
    ],
  });

  const blob = await Packer.toBlob(doc);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${template.name || "letterhead"}.docx`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// unused: silence tree-shakers
void Table;
void TableCell;
void TableRow;
void WidthType;
void HeightRule;
