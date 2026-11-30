import type { BoxElement } from "./types";
import { makeTextBox } from "./defaults.helpers";

// Region defaults assumed for A4 with 20mm margins:
//   content width ≈ 170mm; header height 35mm; footer height 25mm.

export type Preset = {
  id: string;
  name: string;
  description: string;
  build: () => BoxElement[];
};

// ---------------- Header presets (8) ----------------

export const HEADER_PRESETS: Preset[] = [
  {
    id: "h-blank",
    name: "Blank",
    description: "Empty header — build from scratch",
    build: () => [],
  },
  {
    id: "h-centered-name",
    name: "Centered Name",
    description: "Firm name centered, tagline below",
    build: () => [
      makeTextBox({
        x: 10, y: 4, width: 150, height: 12,
        html: "YOUR FIRM NAME",
        fontSize: 22, bold: true, align: "center", fontFamily: "serif",
      }),
      makeTextBox({
        x: 10, y: 18, width: 150, height: 8,
        html: "Chartered Accountants",
        fontSize: 11, italic: true, align: "center", color: "#64748b",
      }),
    ],
  },
  {
    id: "h-name-left-contact-right",
    name: "Name Left · Contact Right",
    description: "Firm name on the left, contact block on the right",
    build: () => [
      makeTextBox({
        x: 2, y: 6, width: 90, height: 12,
        html: "YOUR FIRM NAME", fontSize: 18, bold: true,
      }),
      makeTextBox({
        x: 2, y: 20, width: 90, height: 6,
        html: "Chartered Accountants",
        fontSize: 10, italic: true, color: "#64748b",
      }),
      makeTextBox({
        x: 100, y: 4, width: 68, height: 26,
        html:
          "123 Business Street<br/>City, State 000000<br/>Phone: +91 00000 00000<br/>email@firm.com",
        fontSize: 9, align: "right", color: "#334155",
      }),
    ],
  },
  {
    id: "h-logo-left-details-right",
    name: "Logo Left · Details Right",
    description: "Logo placeholder on the left, firm details on the right",
    build: () => [
      makeTextBox({
        x: 2, y: 5, width: 30, height: 25,
        html: "LOGO", fontSize: 12, bold: true, align: "center", color: "#94a3b8",
      }),
      makeTextBox({
        x: 38, y: 6, width: 130, height: 10,
        html: "YOUR FIRM NAME", fontSize: 18, bold: true,
      }),
      makeTextBox({
        x: 38, y: 18, width: 130, height: 12,
        html: "Address line 1, Address line 2 · +91 00000 00000 · email@firm.com",
        fontSize: 9, color: "#475569",
      }),
    ],
  },
  {
    id: "h-three-column",
    name: "Three Columns",
    description: "Logo · centered name · contact",
    build: () => [
      makeTextBox({
        x: 2, y: 8, width: 30, height: 20,
        html: "LOGO", fontSize: 12, bold: true, align: "center", color: "#94a3b8",
      }),
      makeTextBox({
        x: 40, y: 8, width: 90, height: 10,
        html: "YOUR FIRM NAME", fontSize: 16, bold: true, align: "center",
      }),
      makeTextBox({
        x: 40, y: 20, width: 90, height: 6,
        html: "Chartered Accountants",
        fontSize: 9, italic: true, align: "center", color: "#64748b",
      }),
      makeTextBox({
        x: 132, y: 8, width: 36, height: 20,
        html: "+91 00000 00000<br/>email@firm.com",
        fontSize: 9, align: "right", color: "#334155",
      }),
    ],
  },
  {
    id: "h-banner",
    name: "Full-width Banner",
    description: "Bold firm name across the full width",
    build: () => [
      makeTextBox({
        x: 0, y: 10, width: 170, height: 14,
        html: "YOUR FIRM NAME",
        fontSize: 28, bold: true, align: "center", color: "#0f172a",
        fontFamily: "serif",
      }),
    ],
  },
  {
    id: "h-modern-minimal",
    name: "Modern Minimal",
    description: "Small caps name on the left, thin tagline on the right",
    build: () => [
      makeTextBox({
        x: 2, y: 12, width: 80, height: 10,
        html: "YOUR&nbsp;FIRM&nbsp;NAME",
        fontSize: 13, bold: true, color: "#0f172a",
      }),
      makeTextBox({
        x: 100, y: 14, width: 68, height: 8,
        html: "chartered accountants",
        fontSize: 10, italic: true, align: "right", color: "#64748b",
      }),
    ],
  },
  {
    id: "h-monogram-address",
    name: "Monogram · Address",
    description: "Initials monogram left, address block right",
    build: () => [
      makeTextBox({
        x: 4, y: 6, width: 22, height: 22,
        html: "YF", fontSize: 24, bold: true, align: "center",
        color: "#1d4ed8", fontFamily: "serif",
      }),
      makeTextBox({
        x: 32, y: 6, width: 80, height: 10,
        html: "YOUR FIRM NAME",
        fontSize: 15, bold: true,
      }),
      makeTextBox({
        x: 32, y: 16, width: 80, height: 6,
        html: "Chartered Accountants",
        fontSize: 10, italic: true, color: "#64748b",
      }),
      makeTextBox({
        x: 116, y: 6, width: 52, height: 24,
        html: "Address line 1<br/>Address line 2<br/>Phone · Email",
        fontSize: 9, align: "right", color: "#334155",
      }),
    ],
  },

  {
    id: "h-two-row",
    name: "Two-row Header",
    description: "Name on top, contact strip below",
    build: () => [
      makeTextBox({
        x: 0, y: 3, width: 170, height: 10,
        html: "YOUR FIRM NAME",
        fontSize: 16, bold: true, align: "center",
      }),
      makeTextBox({
        x: 0, y: 13, width: 170, height: 6,
        html: "Chartered Accountants",
        fontSize: 10, italic: true, align: "center", color: "#64748b",
      }),
      makeTextBox({
        x: 0, y: 21, width: 170, height: 8,
        html: "123 Business St · City 000000 · +91 00000 00000 · email@firm.com",
        fontSize: 9, align: "center", color: "#475569",
      }),
    ],
  },

  {
    id: "h-classic-serif",
    name: "Classic Serif",
    description: "Traditional serif firm name with rule",
    build: () => [
      makeTextBox({
        x: 0, y: 4, width: 170, height: 12,
        html: "YOUR FIRM &amp; CO.",
        fontSize: 24, bold: true, align: "center", fontFamily: "garamond", color: "#0f172a",
      }),
      makeTextBox({
        x: 0, y: 17, width: 170, height: 6,
        html: "————— Chartered Accountants —————",
        fontSize: 10, italic: true, align: "center", color: "#64748b", fontFamily: "garamond",
      }),
      makeTextBox({
        x: 0, y: 25, width: 170, height: 6,
        html: "Established 1985 · Regd. Firm No. 000000W",
        fontSize: 9, align: "center", color: "#475569",
      }),
    ],
  },
  {
    id: "h-corporate-blue",
    name: "Corporate Blue",
    description: "Bold accent name with contact grid",
    build: () => [
      makeTextBox({
        x: 0, y: 2, width: 170, height: 10,
        html: "YOUR FIRM NAME",
        fontSize: 20, bold: true, color: "#1d4ed8", fontFamily: "montserrat",
      }),
      makeTextBox({
        x: 0, y: 13, width: 170, height: 6,
        html: "CHARTERED ACCOUNTANTS · TAX ADVISORS · CONSULTANTS",
        fontSize: 8, color: "#334155", fontFamily: "montserrat",
      }),
      makeTextBox({
        x: 0, y: 22, width: 100, height: 10,
        html: "123 Business Street, City — 000000",
        fontSize: 9, color: "#475569",
      }),
      makeTextBox({
        x: 105, y: 22, width: 65, height: 10,
        html: "+91 00000 00000 · email@firm.com",
        fontSize: 9, align: "right", color: "#475569",
      }),
    ],
  },
  {
    id: "h-icai-badge",
    name: "ICAI Badge · Firm",
    description: "ICAI-style badge left, firm details right",
    build: () => [
      makeTextBox({
        x: 2, y: 5, width: 25, height: 22,
        html: "ICAI",
        fontSize: 14, bold: true, align: "center", color: "#1e3a8a", fontFamily: "serif",
      }),
      makeTextBox({
        x: 32, y: 4, width: 136, height: 10,
        html: "YOUR FIRM NAME",
        fontSize: 18, bold: true, color: "#0f172a",
      }),
      makeTextBox({
        x: 32, y: 15, width: 136, height: 6,
        html: "Chartered Accountants",
        fontSize: 10, italic: true, color: "#64748b",
      }),
      makeTextBox({
        x: 32, y: 22, width: 136, height: 8,
        html: "Firm Reg. No. 000000W · GSTIN 00AAAAA0000A0Z0",
        fontSize: 9, color: "#475569",
      }),
    ],
  },
  {
    id: "h-partner-focus",
    name: "Partner Focus",
    description: "Partner name & credentials front and center",
    build: () => [
      makeTextBox({
        x: 0, y: 2, width: 170, height: 8,
        html: "CA FIRST LAST",
        fontSize: 18, bold: true, align: "center", color: "#0f172a",
      }),
      makeTextBox({
        x: 0, y: 12, width: 170, height: 6,
        html: "B.Com (Hons), FCA · Partner",
        fontSize: 10, italic: true, align: "center", color: "#64748b",
      }),
      makeTextBox({
        x: 0, y: 21, width: 170, height: 8,
        html: "M. No. 000000 · Firm: Your Firm Name · office@firm.com",
        fontSize: 9, align: "center", color: "#475569",
      }),
    ],
  },
  {
    id: "h-split-accent",
    name: "Split Accent Bar",
    description: "Coloured accent block with firm name",
    build: () => [
      makeTextBox({
        x: 0, y: 4, width: 6, height: 24,
        html: "&nbsp;",
        color: "#1d4ed8", fontSize: 6,
      }),
      makeTextBox({
        x: 10, y: 4, width: 158, height: 10,
        html: "YOUR FIRM NAME",
        fontSize: 20, bold: true, fontFamily: "poppins",
      }),
      makeTextBox({
        x: 10, y: 15, width: 158, height: 6,
        html: "Chartered Accountants · Tax Advisors",
        fontSize: 10, italic: true, color: "#64748b",
      }),
      makeTextBox({
        x: 10, y: 22, width: 158, height: 8,
        html: "+91 00000 00000 · office@firm.com · www.yourfirm.com",
        fontSize: 9, color: "#475569",
      }),
    ],
  },
  {
    id: "h-emblem-center",
    name: "Emblem Center",
    description: "Monogram centered above firm name",
    build: () => [
      makeTextBox({
        x: 75, y: 2, width: 20, height: 12,
        html: "YF", fontSize: 20, bold: true, align: "center",
        color: "#1d4ed8", fontFamily: "serif",
      }),
      makeTextBox({
        x: 0, y: 14, width: 170, height: 8,
        html: "YOUR FIRM NAME",
        fontSize: 16, bold: true, align: "center",
      }),
      makeTextBox({
        x: 0, y: 24, width: 170, height: 6,
        html: "Chartered Accountants · Since 1995",
        fontSize: 9, italic: true, align: "center", color: "#64748b",
      }),
    ],
  },
  {
    id: "h-address-stack",
    name: "Address Stack",
    description: "Multi-line address on the right",
    build: () => [
      makeTextBox({
        x: 2, y: 6, width: 90, height: 10,
        html: "YOUR FIRM NAME",
        fontSize: 18, bold: true,
      }),
      makeTextBox({
        x: 2, y: 18, width: 90, height: 10,
        html: "Chartered Accountants",
        fontSize: 11, italic: true, color: "#64748b",
      }),
      makeTextBox({
        x: 100, y: 4, width: 70, height: 26,
        html:
          "<b>Head Office</b><br/>123 Business Street<br/>City, State 000000<br/>+91 00000 00000",
        fontSize: 9, align: "right", color: "#334155",
      }),
    ],
  },
  {
    id: "h-two-column",
    name: "Two Column",
    description: "Firm details left, contact block right — balanced two-column layout",
    build: () => [
      makeTextBox({
        x: 0, y: 6, width: 82, height: 10,
        html: "YOUR FIRM NAME",
        fontSize: 18, bold: true, fontFamily: "montserrat", color: "#0f172a",
      }),
      makeTextBox({
        x: 0, y: 18, width: 82, height: 6,
        html: "Chartered Accountants",
        fontSize: 10, italic: true, color: "#64748b",
      }),
      makeTextBox({
        x: 0, y: 25, width: 82, height: 6,
        html: "Firm Reg. No. 000000W",
        fontSize: 8, color: "#475569",
      }),
      makeTextBox({
        x: 88, y: 6, width: 82, height: 24,
        html:
          "123 Business Street<br/>City, State — 000000<br/>+91 00000 00000 · office@firm.com",
        fontSize: 9, align: "right", color: "#334155",
      }),
    ],
  },
  {
    id: "h-minimal",
    name: "Minimal Header",
    description: "Clean single-line firm name — maximum whitespace",
    build: () => [
      makeTextBox({
        x: 0, y: 12, width: 170, height: 10,
        html: "YOUR&nbsp;FIRM&nbsp;NAME",
        fontSize: 15, bold: true, align: "center",
        fontFamily: "montserrat", color: "#0f172a",
      }),
      makeTextBox({
        x: 0, y: 22, width: 170, height: 6,
        html: "chartered accountants",
        fontSize: 9, align: "center", color: "#94a3b8",
      }),
    ],
  },
  {
    id: "h-society-rwa",
    name: "Society / RWA",
    description: "Society name with registration line — suited for RWAs and associations",
    build: () => [
      makeTextBox({
        x: 0, y: 3, width: 170, height: 10,
        html: "YOUR SOCIETY / RWA NAME",
        fontSize: 20, bold: true, align: "center",
        fontFamily: "serif", color: "#0f172a",
      }),
      makeTextBox({
        x: 0, y: 14, width: 170, height: 6,
        html: "Registered under the Societies Registration Act",
        fontSize: 9, italic: true, align: "center", color: "#64748b",
      }),
      makeTextBox({
        x: 0, y: 21, width: 170, height: 8,
        html: "Regn. No. 000/YYYY · Address · +91 00000 00000 · office@society.org",
        fontSize: 8, align: "center", color: "#475569",
      }),
    ],
  },
];


export const FOOTER_PRESETS: Preset[] = [
  {
    id: "f-blank",
    name: "Blank",
    description: "Empty footer",
    build: () => [],
  },
  {
    id: "f-centered-contact",
    name: "Centered Contact",
    description: "Single line of contact details, centered",
    build: () => [
      makeTextBox({
        x: 0, y: 10, width: 170, height: 6,
        html: "123 Business St · City 000000 · +91 00000 00000 · email@firm.com",
        fontSize: 9, align: "center", color: "#475569",
      }),
    ],
  },
  {
    id: "f-address-page",
    name: "Address · Web",
    description: "Address on the left, website on the right",
    build: () => [
      makeTextBox({
        x: 0, y: 10, width: 100, height: 8,
        html: "123 Business Street, City 000000",
        fontSize: 9, color: "#475569",
      }),
      makeTextBox({
        x: 110, y: 10, width: 60, height: 8,
        html: "www.yourfirm.com",
        fontSize: 9, align: "right", color: "#475569",
      }),
    ],
  },
  {
    id: "f-three-column",
    name: "Three-column Contact",
    description: "Phone · Email · Web across the width",
    build: () => [
      makeTextBox({
        x: 0, y: 10, width: 56, height: 8,
        html: "+91 00000 00000", fontSize: 9, align: "left", color: "#334155",
      }),
      makeTextBox({
        x: 57, y: 10, width: 56, height: 8,
        html: "email@firm.com", fontSize: 9, align: "center", color: "#334155",
      }),
      makeTextBox({
        x: 114, y: 10, width: 56, height: 8,
        html: "www.yourfirm.com", fontSize: 9, align: "right", color: "#334155",
      }),
    ],
  },
  {
    id: "f-tagline",
    name: "Tagline",
    description: "Firm tagline, italic and centered",
    build: () => [
      makeTextBox({
        x: 0, y: 8, width: 170, height: 8,
        html: "Trusted since 1995 · Chartered Accountants",
        fontSize: 10, italic: true, align: "center", color: "#64748b",
      }),
    ],
  },
  {
    id: "f-confidential",
    name: "Confidentiality Notice",
    description: "Small legal / confidentiality note",
    build: () => [
      makeTextBox({
        x: 0, y: 6, width: 170, height: 14,
        html:
          "This document is confidential and intended solely for the addressee. If you are not the intended recipient, please notify the sender and delete this document.",
        fontSize: 7, italic: true, align: "center", color: "#94a3b8",
      }),
    ],
  },
  {
    id: "f-registration",
    name: "Registration Info",
    description: "Firm registration and GSTIN line",
    build: () => [
      makeTextBox({
        x: 0, y: 4, width: 170, height: 6,
        html: "Firm Reg. No. 000000W · GSTIN 00AAAAA0000A0Z0 · PAN AAAAA0000A",
        fontSize: 8, align: "center", color: "#475569",
      }),
      makeTextBox({
        x: 0, y: 12, width: 170, height: 6,
        html: `© ${new Date().getFullYear()} Your Firm Name. All rights reserved.`,
        fontSize: 8, align: "center", color: "#94a3b8",
      }),
    ],
  },
  {
    id: "f-branches",
    name: "Branches",
    description: "Branch offices strip",
    build: () => [
      makeTextBox({
        x: 0, y: 4, width: 170, height: 6,
        html: "<b>Branches:</b> Mumbai · Delhi · Bengaluru · Chennai · Kolkata",
        fontSize: 9, align: "center", color: "#334155",
      }),
      makeTextBox({
        x: 0, y: 12, width: 170, height: 6,
        html: "office@firm.com · www.yourfirm.com",
        fontSize: 8, align: "center", color: "#64748b",
      }),
    ],
  },
  {
    id: "f-multi-row-balanced",
    name: "Balanced Multi-row",
    description: "Phone/Email/Web · Address/GST/PAN · Disclaimer — three balanced rows",
    build: () => [
      makeTextBox({
        x: 0, y: 2, width: 56, height: 5,
        html: "+91 00000 00000", fontSize: 9, align: "left", color: "#334155",
      }),
      makeTextBox({
        x: 57, y: 2, width: 56, height: 5,
        html: "office@firm.com", fontSize: 9, align: "center", color: "#334155",
      }),
      makeTextBox({
        x: 114, y: 2, width: 56, height: 5,
        html: "www.yourfirm.com", fontSize: 9, align: "right", color: "#334155",
      }),
      makeTextBox({
        x: 0, y: 9, width: 80, height: 5,
        html: "123 Business Street, City — 000000",
        fontSize: 8, color: "#475569",
      }),
      makeTextBox({
        x: 82, y: 9, width: 88, height: 5,
        html: "GSTIN 00AAAAA0000A0Z0 · PAN AAAAA0000A",
        fontSize: 8, align: "right", color: "#475569",
      }),
      makeTextBox({
        x: 0, y: 16, width: 170, height: 6,
        html: "Confidential — intended solely for the addressee. If received in error, please notify the sender.",
        fontSize: 7, italic: true, align: "center", color: "#94a3b8",
      }),
    ],
  },
];


export function findHeaderPreset(id: string | undefined) {
  return HEADER_PRESETS.find((p) => p.id === id);
}
export function findFooterPreset(id: string | undefined) {
  return FOOTER_PRESETS.find((p) => p.id === id);
}
