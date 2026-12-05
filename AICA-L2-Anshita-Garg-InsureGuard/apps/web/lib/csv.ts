/**
 * CSV helpers shared by the export routes.
 * Values are quoted when needed, and text that starts like a spreadsheet
 * formula (=, +, -, @) is prefixed with ' so Excel shows it instead of running it.
 */

export type CsvValue = string | number | null | undefined;

export function csvCell(v: CsvValue): string {
  if (v === null || v === undefined) return "";
  const s = String(v);
  const safe = typeof v === "string" && /^[=+\-@\t\r]/.test(s) ? `'${s}` : s;
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

/** Header plus rows, CRLF line endings, trailing newline. */
export function toCsvText(header: string[], rows: CsvValue[][]): string {
  return [header, ...rows].map((r) => r.map(csvCell).join(",")).join("\r\n") + "\r\n";
}

/** Rupees to a crore string with 2 decimals, blank when missing. */
export function crore2(v: number | null | undefined): string | null {
  return v === null || v === undefined ? null : (v / 1e7).toFixed(2);
}

/** Byte-order mark so Excel reads the file as UTF-8. */
export const CSV_BOM = String.fromCharCode(0xfeff);
