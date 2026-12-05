/**
 * @fileoverview Government sources jinse machine-readable data sach mein milta hai
 * (2026-12-05 ko live check kiya). MCA aur ESIC jawab nahi dete, isliye yahan nahi hain.
 */

export interface PortalSource {
  id: "gst" | "incometax" | "rbi" | "sebi";
  label: string;
  host: string;
  origin: string;
  pattern: string;
  what: string;
}

function source(id: PortalSource["id"], label: string, host: string, what: string): PortalSource {
  const origin = `https://www.${host}`;
  return { id, label, host, origin, pattern: `${origin}/*`, what };
}

export const PORTAL_SOURCES: readonly PortalSource[] = [
  source("gst", "GST portal", "gst.gov.in", "Due date list and advisories"),
  source("incometax", "Income tax portal", "incometax.gov.in", "Tax calendar and latest news"),
  source("rbi", "Reserve Bank of India", "rbi.org.in", "Notifications feed"),
  source("sebi", "SEBI", "sebi.gov.in", "Circulars and press feed (rarely has due dates)"),
];
