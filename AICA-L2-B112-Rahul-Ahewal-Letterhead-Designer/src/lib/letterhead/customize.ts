// Sprint 3.1a — Universal Customize catalog.
// Sprint 3.2  — Extended with Professional Blocks (Commercial, Compliance,
//              Legal, Closing, Signature). These are editable body blocks —
//              users insert with one click and continue writing.
//
// Data-only definitions. The sidebar's insert handler picks the target
// (header / footer / body) and dispatches to the correct existing insertion
// path — no new object primitives, no new rendering engine.

import type { BoxElement, DecorationBox } from "./types";
import { HEADER_DECORATIONS } from "./blocks";
import { buildDecorationSvg } from "./defaults.helpers";

export type CustomizeCategory =
  | "decorative"
  | "commercial"
  | "compliance"
  | "legal"
  | "closing"
  | "signature";

export type CustomizeTarget = "header" | "footer" | "body";

export type CustomizeItem = {
  id: string;
  name: string;
  category: CustomizeCategory;
  /**
   * Build BoxElement[] to append into a header/footer region.
   */
  buildBoxes?: (contentWidthMm: number, regionHeightMm: number) => BoxElement[];
  /**
   * Build a self-contained HTML snippet for insertion into the document body.
   * If `editable` is true (default for professional text blocks) the snippet
   * is inserted as normal editable HTML so the user can edit the contents.
   * Otherwise it is wrapped in a protected, non-editable container.
   */
  buildBodyHtml?: (contentWidthMm: number) => string;
  editable?: boolean;
};

export const CUSTOMIZE_CATEGORIES: { id: CustomizeCategory; label: string }[] = [
  { id: "decorative", label: "Decorative" },
  { id: "commercial", label: "Commercial" },
  { id: "compliance", label: "Compliance" },
  { id: "legal", label: "Legal" },
  { id: "closing", label: "Closing" },
  { id: "signature", label: "Signature" },
];

// ---------------------------------------------------------------------------
// Decorative — reuses the existing HEADER_DECORATIONS factory so header /
// footer inserts remain identical to today. Body inserts render the same
// SVG inline via buildDecorationSvg — no rasterization.
// ---------------------------------------------------------------------------

const DECORATIVE_ITEMS: CustomizeItem[] = HEADER_DECORATIONS.map((d) => ({
  id: d.id,
  name: d.name,
  category: "decorative" as const,
  buildBoxes: (w: number, h: number) => d.build(w, h),
  buildBodyHtml: (contentW: number) => {
    const boxes = d.build(contentW, 10);
    const deco = boxes.find((b) => b.kind === "decoration") as
      | DecorationBox
      | undefined;
    if (!deco) return "";
    const svg = buildDecorationSvg(deco);
    return `<div style="display:block;width:100%;height:${deco.height}mm;line-height:0;">${svg}</div>`;
  },
}));

// ---------------------------------------------------------------------------
// Professional block templates — editable rich HTML users can edit inline.
// Reuse the doc-body CSS: no new classes required for rendering. A
// consistent frame keeps every block visually balanced.
// ---------------------------------------------------------------------------

const frame = (title: string, inner: string) =>
  `<div class="pro-block" style="border:1px solid #cbd5e1;border-left:3px solid #1d4ed8;` +
  `padding:10px 14px;margin:10px 0;background:#f8fafc;">` +
  `<div style="font-weight:700;color:#1d4ed8;font-size:11pt;margin:0 0 6px;">${title}</div>` +
  inner +
  `</div><p><br/></p>`;

const table = (rows: [string, string][]) =>
  `<table style="width:100%;border-collapse:collapse;font-size:10pt;">` +
  rows
    .map(
      ([k, v]) =>
        `<tr><td style="padding:3px 8px 3px 0;color:#475569;width:40%;">${k}</td>` +
        `<td style="padding:3px 0;color:#0f172a;font-weight:500;">${v}</td></tr>`,
    )
    .join("") +
  `</table>`;

const COMMERCIAL_ITEMS: CustomizeItem[] = [
  {
    id: "pb-fees",
    name: "Professional Fees",
    category: "commercial",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Professional Fees",
        `<p style="margin:0 0 6pt;">Our professional fees for the aforementioned scope of work will be as follows:</p>` +
          table([
            ["Engagement", "Advisory &amp; Compliance"],
            ["Fees", "INR 00,000 / annum"],
            ["GST", "18% extra as applicable"],
            ["Out-of-pocket expenses", "At actuals"],
          ]),
      ),
  },
  {
    id: "pb-payment",
    name: "Payment Terms",
    category: "commercial",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Payment Terms",
        `<ul style="margin:0;padding-left:20pt;">` +
          `<li>50% advance on acceptance of this engagement.</li>` +
          `<li>Balance 50% on submission of deliverables.</li>` +
          `<li>Invoices are payable within 15 days from the date of invoice.</li>` +
          `<li>All payments to be made vide NEFT / RTGS in favour of "Your Firm Name".</li>` +
          `</ul>`,
      ),
  },
  {
    id: "pb-quotation",
    name: "Quotation Summary",
    category: "commercial",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Quotation Summary",
        table([
          ["Client", "Client Name"],
          ["Engagement", "Description of work"],
          ["Period", "FY 2025-26"],
          ["Total Fees (excl. GST)", "INR 00,000"],
          ["Validity", "30 days from date of quotation"],
        ]),
      ),
  },
  {
    id: "pb-scope",
    name: "Scope of Work",
    category: "commercial",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Scope of Work",
        `<ol style="margin:0;padding-left:20pt;">` +
          `<li>Review of books of accounts and supporting documents.</li>` +
          `<li>Preparation and filing of statutory returns.</li>` +
          `<li>Advisory on tax planning and compliance matters.</li>` +
          `<li>Representation before authorities, where required.</li>` +
          `</ol>`,
      ),
  },
];

const COMPLIANCE_ITEMS: CustomizeItem[] = [
  {
    id: "pb-gst",
    name: "GST Compliance",
    category: "compliance",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "GST Compliance",
        `<ul style="margin:0;padding-left:20pt;">` +
          `<li>Monthly / quarterly filing of GSTR-1 and GSTR-3B.</li>` +
          `<li>Annual return (GSTR-9) and reconciliation (GSTR-9C), where applicable.</li>` +
          `<li>Reconciliation of Input Tax Credit with GSTR-2B.</li>` +
          `<li>Advisory on notices, refunds and departmental correspondence.</li>` +
          `</ul>`,
      ),
  },
  {
    id: "pb-tds",
    name: "TDS Compliance",
    category: "compliance",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "TDS Compliance",
        `<ul style="margin:0;padding-left:20pt;">` +
          `<li>Computation and payment of monthly TDS liability.</li>` +
          `<li>Quarterly filing of Forms 24Q, 26Q and 27Q.</li>` +
          `<li>Issuance of TDS certificates in Form 16 / 16A.</li>` +
          `<li>Reconciliation with Form 26AS and correction statements.</li>` +
          `</ul>`,
      ),
  },
  {
    id: "pb-incometax",
    name: "Income Tax Compliance",
    category: "compliance",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Income Tax Compliance",
        `<ul style="margin:0;padding-left:20pt;">` +
          `<li>Computation of advance tax and self-assessment tax.</li>` +
          `<li>Preparation and filing of Income Tax Return.</li>` +
          `<li>Tax audit under section 44AB, where applicable.</li>` +
          `<li>Responding to notices and scrutiny proceedings.</li>` +
          `</ul>`,
      ),
  },
  {
    id: "pb-accounting",
    name: "Accounting Services",
    category: "compliance",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Accounting Services",
        `<ul style="margin:0;padding-left:20pt;">` +
          `<li>Maintenance of books of accounts in accounting software.</li>` +
          `<li>Bank and vendor reconciliations.</li>` +
          `<li>Monthly / quarterly management information reports.</li>` +
          `<li>Preparation of financial statements as per applicable framework.</li>` +
          `</ul>`,
      ),
  },
];

const LEGAL_ITEMS: CustomizeItem[] = [
  {
    id: "pb-confidential",
    name: "Confidentiality Clause",
    category: "legal",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Confidentiality",
        `<p style="margin:0;">All information exchanged in connection with this engagement shall be ` +
          `treated as strictly confidential and shall not be disclosed to any third party without ` +
          `prior written consent, except as required by applicable law or regulation.</p>`,
      ),
  },
  {
    id: "pb-disclaimer",
    name: "Disclaimer",
    category: "legal",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Disclaimer",
        `<p style="margin:0;">The contents of this document are of a general nature and do not ` +
          `constitute professional advice. No action should be taken solely on the basis of this ` +
          `document without independent professional consultation.</p>`,
      ),
  },
  {
    id: "pb-liability",
    name: "Limitation of Liability",
    category: "legal",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Limitation of Liability",
        `<p style="margin:0;">Our liability, whether in contract, tort or otherwise, arising out of ` +
          `or in connection with this engagement shall be limited to the aggregate professional fees ` +
          `paid to us in respect of the services giving rise to such liability.</p>`,
      ),
  },
];

const CLOSING_ITEMS: CustomizeItem[] = [
  {
    id: "pb-thanks",
    name: "Thank You",
    category: "closing",
    editable: true,
    buildBodyHtml: () =>
      `<p style="margin:12pt 0 6pt;">We thank you for the opportunity to be of service and look forward ` +
      `to a mutually rewarding professional association.</p><p><br/></p>`,
  },
  {
    id: "pb-contact-card",
    name: "Contact Card",
    category: "closing",
    editable: true,
    buildBodyHtml: () =>
      frame(
        "Contact",
        table([
          ["Phone", "+91 00000 00000"],
          ["Email", "office@firm.com"],
          ["Website", "www.yourfirm.com"],
          ["Address", "123 Business Street, City — 000000"],
        ]),
      ),
  },
];

const SIGNATURE_ITEMS: CustomizeItem[] = [
  {
    id: "sig-name-designation",
    name: "Name + Designation",
    category: "signature",
    editable: true,
    buildBodyHtml: () =>
      `<div class="sig-block" style="margin:24pt 0 8pt;">` +
      `<p style="margin:0 0 24pt;">Yours faithfully,</p>` +
      `<p style="margin:0;font-weight:700;">CA First Last</p>` +
      `<p style="margin:0;color:#475569;">Partner</p>` +
      `<p style="margin:0;color:#475569;">Your Firm Name</p>` +
      `</div><p><br/></p>`,
  },
  {
    id: "sig-membership",
    name: "Name + Membership No.",
    category: "signature",
    editable: true,
    buildBodyHtml: () =>
      `<div class="sig-block" style="margin:24pt 0 8pt;">` +
      `<p style="margin:0 0 24pt;">For Your Firm Name</p>` +
      `<p style="margin:0;font-weight:700;">CA First Last</p>` +
      `<p style="margin:0;color:#475569;">Partner &middot; M. No. 000000</p>` +
      `<p style="margin:0;color:#475569;">Firm Reg. No. 000000W</p>` +
      `</div><p><br/></p>`,
  },
  {
    id: "sig-digital",
    name: "Digital Signature",
    category: "signature",
    editable: true,
    buildBodyHtml: () =>
      `<div class="sig-block" style="margin:24pt 0 8pt;">` +
      `<div style="display:inline-block;border:1px dashed #94a3b8;padding:12px 18px;color:#64748b;` +
      `font-family:ui-monospace,Menlo,monospace;font-size:9pt;">Digitally signed by CA First Last<br/>` +
      `Date: ${new Date().toISOString().slice(0, 10)}<br/>Reason: Approval</div>` +
      `<p style="margin:6pt 0 0;font-weight:700;">CA First Last</p>` +
      `<p style="margin:0;color:#475569;">Partner &middot; M. No. 000000</p>` +
      `</div><p><br/></p>`,
  },
  {
    id: "sig-stamp",
    name: "Stamp Placeholder",
    category: "signature",
    editable: true,
    buildBodyHtml: () =>
      `<div class="sig-block" style="margin:24pt 0 8pt;">` +
      `<div style="display:inline-block;width:90px;height:90px;border:2px solid #1d4ed8;border-radius:50%;` +
      `color:#1d4ed8;text-align:center;line-height:90px;font-weight:700;font-size:10pt;">STAMP</div>` +
      `<p style="margin:8pt 0 0;font-weight:700;">CA First Last</p>` +
      `<p style="margin:0;color:#475569;">Partner &middot; Your Firm Name</p>` +
      `</div><p><br/></p>`,
  },
];

export const CUSTOMIZE_ITEMS: CustomizeItem[] = [
  ...DECORATIVE_ITEMS,
  ...COMMERCIAL_ITEMS,
  ...COMPLIANCE_ITEMS,
  ...LEGAL_ITEMS,
  ...CLOSING_ITEMS,
  ...SIGNATURE_ITEMS,
];

/**
 * Wrap a body-insert snippet in a protected, non-editable container so that
 * plain typing / backspace inside the document does not accidentally destroy
 * the inserted structure. Used only for non-editable inserts (e.g. decorative
 * SVGs). Editable professional blocks are inserted as-is.
 */
export function wrapBodyEmbed(html: string): string {
  return (
    `<div class="doc-embed" contenteditable="false" ` +
    `style="display:block;margin:6px 0;user-select:none;position:relative;">` +
    html +
    `</div><p><br/></p>`
  );
}

export const INSERT_BODY_HTML_EVENT = "letterhead:insert-body-html";
