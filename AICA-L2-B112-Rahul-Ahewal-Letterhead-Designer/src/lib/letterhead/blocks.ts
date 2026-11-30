import type { BoxElement, DecorationStyle, Region } from "./types";
import { makeDecorationBox, makeImageBox, makeTextBox } from "./defaults.helpers";

// Small inline SVG "QR-ish" placeholder — fully offline, no dependencies.
const QR_SVG =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40' shape-rendering='crispEdges'>
       <rect width='40' height='40' fill='#fff'/>
       <g fill='#0f172a'>
         <rect x='2' y='2' width='10' height='10'/>
         <rect x='4' y='4' width='6' height='6' fill='#fff'/>
         <rect x='6' y='6' width='2' height='2'/>
         <rect x='28' y='2' width='10' height='10'/>
         <rect x='30' y='4' width='6' height='6' fill='#fff'/>
         <rect x='32' y='6' width='2' height='2'/>
         <rect x='2' y='28' width='10' height='10'/>
         <rect x='4' y='30' width='6' height='6' fill='#fff'/>
         <rect x='6' y='32' width='2' height='2'/>
         <rect x='14' y='4' width='2' height='2'/><rect x='18' y='4' width='2' height='2'/>
         <rect x='22' y='6' width='2' height='2'/><rect x='16' y='10' width='2' height='2'/>
         <rect x='20' y='14' width='2' height='2'/><rect x='24' y='14' width='2' height='2'/>
         <rect x='14' y='18' width='2' height='2'/><rect x='28' y='18' width='2' height='2'/>
         <rect x='18' y='22' width='2' height='2'/><rect x='22' y='22' width='2' height='2'/>
         <rect x='26' y='22' width='2' height='2'/><rect x='32' y='22' width='2' height='2'/>
         <rect x='14' y='26' width='2' height='2'/><rect x='16' y='30' width='2' height='2'/>
         <rect x='20' y='32' width='2' height='2'/><rect x='24' y='34' width='2' height='2'/>
         <rect x='28' y='30' width='2' height='2'/><rect x='32' y='32' width='2' height='2'/>
       </g>
     </svg>`,
  );

const ICAI_SVG =
  "data:image/svg+xml;utf8," +
  encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 60'>
       <rect width='120' height='60' fill='#fff' stroke='#1e3a8a' stroke-width='2'/>
       <text x='60' y='28' text-anchor='middle' font-family='Georgia,serif'
             font-size='18' font-weight='700' fill='#1e3a8a'>ICAI</text>
       <text x='60' y='46' text-anchor='middle' font-family='sans-serif'
             font-size='7' fill='#334155'>Chartered Accountants of India</text>
     </svg>`,
  );

const svgUri = (svg: string) => "data:image/svg+xml;utf8," + encodeURIComponent(svg);

export const hLineSvg = (color = "#0f172a") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 2' preserveAspectRatio='none'><line x1='0' y1='1' x2='100' y2='1' stroke='${color}' stroke-width='2'/></svg>`,
  );

export const vLineSvg = (color = "#0f172a") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 2 100' preserveAspectRatio='none'><line x1='1' y1='0' x2='1' y2='100' stroke='${color}' stroke-width='2'/></svg>`,
  );

// ---------------- Decoration factories (SVG, full width) ----------------

export const decoSingleLineSvg = (color = "#0f172a") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 4' preserveAspectRatio='none'><line x1='0' y1='2' x2='100' y2='2' stroke='${color}' stroke-width='2'/></svg>`,
  );

export const decoDoubleLineSvg = (color = "#0f172a") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 6' preserveAspectRatio='none'><line x1='0' y1='1' x2='100' y2='1' stroke='${color}' stroke-width='1.4'/><line x1='0' y1='5' x2='100' y2='5' stroke='${color}' stroke-width='0.8'/></svg>`,
  );

export const decoCorporateStripSvg = (color = "#1d4ed8") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 10' preserveAspectRatio='none'><rect width='100' height='10' fill='${color}'/><rect y='8.5' width='100' height='1.5' fill='#0b2a7a'/></svg>`,
  );

export const decoGreenStripSvg = (color = "#047857") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 10' preserveAspectRatio='none'><rect width='100' height='10' fill='${color}'/><rect y='8.5' width='100' height='1.5' fill='#064e3b'/></svg>`,
  );

export const decoGoldLineSvg = (color = "#b8860b") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 6' preserveAspectRatio='none'><line x1='0' y1='2' x2='100' y2='2' stroke='${color}' stroke-width='1.6'/><line x1='0' y1='4.6' x2='100' y2='4.6' stroke='${color}' stroke-width='0.6' opacity='0.7'/></svg>`,
  );

export const decoMinimalDividerSvg = (color = "#94a3b8") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 2' preserveAspectRatio='none'><line x1='0' y1='1' x2='100' y2='1' stroke='${color}' stroke-width='0.5'/></svg>`,
  );

export const decoWaveSvg = (color = "#1d4ed8") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 6' preserveAspectRatio='none'><path d='M0 3 Q 5 0 10 3 T 20 3 T 30 3 T 40 3 T 50 3 T 60 3 T 70 3 T 80 3 T 90 3 T 100 3' fill='none' stroke='${color}' stroke-width='0.8'/></svg>`,
  );



export const circleSvg = (color = "#1d4ed8") =>
  svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40'><circle cx='20' cy='20' r='16' fill='${color}' opacity='0.15'/><circle cx='20' cy='20' r='16' fill='none' stroke='${color}' stroke-width='2'/></svg>`,
  );

export const iconSvg = (name: "phone" | "mail" | "globe" = "phone") => {
  const paths: Record<string, string> = {
    phone: "M22 16.92v3a2 2 0 0 1-2.18 2 19.86 19.86 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.86 19.86 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.37 1.9.72 2.79a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.29-1.29a2 2 0 0 1 2.11-.45c.89.35 1.83.59 2.79.72A2 2 0 0 1 22 16.92z",
    mail: "M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2zm0 2v.01L12 13l8-6.99V6H4zm16 12V8.24l-7.4 6.47a1 1 0 0 1-1.2 0L4 8.24V18h16z",
    globe: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm7 10a7.94 7.94 0 0 1-.55 2.9h-3.14c.1-.94.15-1.9.15-2.9 0-1-.05-1.96-.15-2.9h3.14A7.94 7.94 0 0 1 19 12zM12 4c.7 0 1.94 1.3 2.66 3.5H9.34C10.06 5.3 11.3 4 12 4zM4 12a7.94 7.94 0 0 1 .55-2.9h3.14c-.1.94-.15 1.9-.15 2.9s.05 1.96.15 2.9H4.55A7.94 7.94 0 0 1 4 12zm8 8c-.7 0-1.94-1.3-2.66-3.5h5.32C13.94 18.7 12.7 20 12 20z",
  };
  return svgUri(
    `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='#0f172a'><path d='${paths[name]}'/></svg>`,
  );
};

export type BlockDef = {
  id: string;
  name: string;
  build: () => BoxElement[]; // positions are relative; caller will offset
};

export const HEADER_BLOCKS: BlockDef[] = [
  {
    id: "hb-logo",
    name: "Logo",
    build: () => [makeImageBox(QR_SVG, { x: 0, y: 0, width: 25, height: 25 })],
  },
  {
    id: "hb-firm",
    name: "Firm Details",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 90, height: 8,
        html: "YOUR FIRM NAME", fontSize: 16, bold: true,
      }),
      makeTextBox({
        x: 0, y: 9, width: 90, height: 12,
        html: "Chartered Accountants<br/>Address line · +91 00000 00000",
        fontSize: 9, color: "#475569",
      }),
    ],
  },
  {
    id: "hb-partner",
    name: "Partner Details",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 70, height: 18,
        html:
          "<b>CA First Last</b><br/>Partner · M. No. 000000<br/>partner@firm.com",
        fontSize: 9, color: "#334155",
      }),
    ],
  },
  {
    id: "hb-qr",
    name: "QR Code",
    build: () => [makeImageBox(QR_SVG, { x: 0, y: 0, width: 20, height: 20 })],
  },
  {
    id: "hb-icai",
    name: "ICAI Logo",
    build: () => [makeImageBox(ICAI_SVG, { x: 0, y: 0, width: 30, height: 15 })],
  },
  {
    id: "hb-contact",
    name: "Contact Block",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 70, height: 20,
        html:
          "<b>Contact</b><br/>+91 00000 00000<br/>office@firm.com<br/>www.yourfirm.com",
        fontSize: 9, color: "#334155",
      }),
    ],
  },
  {
    id: "hb-gstpan",
    name: "GST / PAN Block",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 80, height: 12,
        html: "<b>GSTIN:</b> 00AAAAA0000A0Z0<br/><b>PAN:</b> AAAAA0000A",
        fontSize: 9, color: "#334155",
      }),
    ],
  },
  {
    id: "hb-hline",
    name: "Horizontal Line",
    build: () => [
      makeImageBox(hLineSvg("#1d4ed8"), { x: 0, y: 0, width: 170, height: 1.2 }),
    ],
  },
  {
    id: "hb-vline",
    name: "Vertical Line",
    build: () => [
      makeImageBox(vLineSvg("#1d4ed8"), { x: 0, y: 0, width: 1.5, height: 25 }),
    ],
  },
  {
    id: "hb-shape",
    name: "Decorative Shape",
    build: () => [
      makeImageBox(circleSvg("#1d4ed8"), { x: 0, y: 0, width: 20, height: 20 }),
    ],
  },
  {
    id: "hb-icon-phone",
    name: "Icon · Phone",
    build: () => [
      makeImageBox(iconSvg("phone"), { x: 0, y: 0, width: 8, height: 8 }),
    ],
  },
  {
    id: "hb-icon-mail",
    name: "Icon · Mail",
    build: () => [
      makeImageBox(iconSvg("mail"), { x: 0, y: 0, width: 8, height: 8 }),
    ],
  },
  {
    id: "hb-blank",
    name: "Blank Block",
    build: () => [
      makeTextBox({ x: 0, y: 0, width: 40, height: 10, html: "&nbsp;" }),
    ],
  },
];

export const FOOTER_BLOCKS: BlockDef[] = [
  {
    id: "fb-contact",
    name: "Contact Information",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 170, height: 6,
        html: "+91 00000 00000 · email@firm.com · www.yourfirm.com",
        fontSize: 9, align: "center", color: "#334155",
      }),
    ],
  },
  {
    id: "fb-address",
    name: "Address",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 170, height: 6,
        html: "123 Business Street, City, State — 000000",
        fontSize: 9, align: "center", color: "#475569",
      }),
    ],
  },
  {
    id: "fb-confidential",
    name: "Confidentiality Clause",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 170, height: 10,
        html:
          "Confidential — intended solely for the addressee. If received in error, notify the sender and delete this document.",
        fontSize: 7, italic: true, align: "center", color: "#94a3b8",
      }),
    ],
  },
  {
    id: "fb-disclaimer",
    name: "Disclaimer",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 170, height: 10,
        html:
          "Disclaimer: The information contained herein is of a general nature and not intended to address any particular individual or entity.",
        fontSize: 7, italic: true, align: "center", color: "#94a3b8",
      }),
    ],
  },
  {
    id: "fb-qr",
    name: "QR Code",
    build: () => [makeImageBox(QR_SVG, { x: 0, y: 0, width: 18, height: 18 })],
  },
  {
    id: "fb-blank",
    name: "Blank Block",
    build: () => [
      makeTextBox({ x: 0, y: 0, width: 40, height: 8, html: "&nbsp;" }),
    ],
  },
  {
    id: "fb-custom",
    name: "Custom Text",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 120, height: 8,
        html: "Custom footer text — click to edit.",
        fontSize: 9,
      }),
    ],
  },
  {
    id: "fb-copyright",
    name: "Copyright",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 170, height: 6,
        html: `© ${new Date().getFullYear()} Your Firm Name. All rights reserved.`,
        fontSize: 8, align: "center", color: "#64748b",
      }),
    ],
  },
  {
    id: "fb-branch",
    name: "Branch Offices",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 170, height: 8,
        html: "Branches: Mumbai · Delhi · Bengaluru · Chennai",
        fontSize: 8, align: "center", color: "#475569",
      }),
    ],
  },
  {
    id: "fb-registration",
    name: "Registration Details",
    build: () => [
      makeTextBox({
        x: 0, y: 0, width: 170, height: 6,
        html: "Firm Reg. No. 000000W · GSTIN 00AAAAA0000A0Z0",
        fontSize: 8, align: "center", color: "#64748b",
      }),
    ],
  },
];

export function blocksFor(region: Region): BlockDef[] {
  return region === "header" ? HEADER_BLOCKS : FOOTER_BLOCKS;
}

// ---------------- Header Decoration presets ----------------
// Reuse the existing ImageBox primitive. Each decoration is a full-width SVG
// pinned near the bottom of the header; height defines "thickness".

export type DecorationDef = {
  id: string;
  name: string;
  build: (contentWidthMm: number, headerHeightMm: number) => BoxElement[];
};

function decoration(
  style: DecorationStyle,
  contentWidthMm: number,
  headerHeightMm: number,
  opts: {
    thickness?: number;
    color?: string;
    heightMm?: number;
    gradientEnabled?: boolean;
    gradientTo?: string;
    offsetFromBottomMm?: number;
    opacity?: number;
  } = {},
): BoxElement[] {
  const thickness = opts.thickness ?? 0.6;
  const heightMm = opts.heightMm ?? Math.max(thickness * 2, 3);
  const offset = opts.offsetFromBottomMm ?? 2;
  const y = Math.max(0, headerHeightMm - offset - heightMm);
  return [
    makeDecorationBox(style, {
      x: 0,
      y,
      width: contentWidthMm,
      height: heightMm,
      thickness,
      color: opts.color ?? "#0f172a",
      gradientEnabled: opts.gradientEnabled ?? false,
      gradientTo: opts.gradientTo ?? "#1d4ed8",
      opacity: opts.opacity ?? 1,
    }),
  ];
}

export const HEADER_DECORATIONS: DecorationDef[] = [
  {
    id: "d-single",
    name: "Single Line",
    build: (w, h) => decoration("single", w, h, { color: "#0f172a", thickness: 0.6, heightMm: 3 }),
  },
  {
    id: "d-double",
    name: "Double Line",
    build: (w, h) => decoration("double", w, h, { color: "#0f172a", thickness: 0.8, heightMm: 4 }),
  },
  {
    id: "d-blue-strip",
    name: "Corporate Blue Strip",
    build: (w, h) =>
      decoration("strip", w, h, { color: "#1d4ed8", thickness: 3, heightMm: 3 }),
  },
  {
    id: "d-green-strip",
    name: "Green Strip",
    build: (w, h) =>
      decoration("strip", w, h, { color: "#047857", thickness: 3, heightMm: 3 }),
  },
  {
    id: "d-gold",
    name: "Gold Line",
    build: (w, h) => decoration("gold", w, h, { color: "#b8860b", thickness: 1, heightMm: 4 }),
  },
  {
    id: "d-minimal",
    name: "Minimal Divider",
    build: (w, h) => decoration("minimal", w, h, { color: "#94a3b8", thickness: 0.4, heightMm: 2 }),
  },
  {
    id: "d-wave",
    name: "Wave Divider",
    build: (w, h) => decoration("wave", w, h, { color: "#1d4ed8", thickness: 0.8, heightMm: 4 }),
  },
];


/**
 * Offset a freshly-built block so it stacks under existing boxes in the region.
 * Keeps everything inside the printable content width.
 */
export function positionBlockBelow(
  built: BoxElement[],
  existing: BoxElement[],
  contentWidthMm: number,
  regionHeightMm: number,
): BoxElement[] {
  const bottom = existing.reduce((m, b) => Math.max(m, b.y + b.height), 0);
  const dy = Math.min(bottom + 2, Math.max(0, regionHeightMm - 6));
  return built.map((b) => ({
    ...b,
    y: b.y + dy,
    x: Math.max(0, Math.min(b.x, Math.max(0, contentWidthMm - b.width))),
  }));
}
